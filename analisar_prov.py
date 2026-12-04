#!/usr/bin/env python3
# coding: utf-8
"""
analisar_prov.py - Conta nós/arestas de grafos W3C-PROV (JSON), checa as 4 invariantes,
sinaliza grafos suspeitos de truncamento e compara execuções entre si.
Opcional: faz uma checagem estática do script instrumentado (--script).

Uso:
  python analisar_prov.py pasta_ou_arquivos...  [--baseline ARQ] [--csv saida.csv]
                          [--saida-regex "saida|output|tratado"] [--script script_instrumentado.py]
Exemplos:
  python analisar_prov.py execucoes/
  python analisar_prov.py ETL_provenance_*.json --baseline ETL_provenance_coarse.json
  python analisar_prov.py execucoes/ --script script_instrumentado_medium.py
Dependência opcional: networkx (para comparar isomorfismo entre grafos).
"""
import argparse, ast, bisect, csv, glob, json, os, re, sys
from collections import Counter, defaultdict
from datetime import datetime

try:
    import networkx as nx
except ImportError:
    nx = None

# relação -> (chave origem, chave destino, tipo origem, tipo destino)  [direção do documento]
REL = {
    'used':              ('prov:activity', 'prov:entity', 'activity', 'entity'),
    'wasGeneratedBy':    ('prov:entity', 'prov:activity', 'entity', 'activity'),
    'wasDerivedFrom':    ('prov:generatedEntity', 'prov:usedEntity', 'entity', 'entity'),
    'wasAssociatedWith': ('prov:activity', 'prov:agent', 'activity', 'agent'),
    'wasInformedBy':     ('prov:informed', 'prov:informant', 'activity', 'activity'),
}
NIVEIS = ('coarse', 'medium', 'fine', 'metamorphic')


# ----------------------------------------------------------------------------- leitura
def carregar(caminho):
    with open(caminho, encoding='utf-8') as f:
        doc = json.load(f)
    g = {'entity': set(doc.get('entity', {})), 'activity': set(doc.get('activity', {})),
         'agent': set(doc.get('agent', {})), 'edges': [], 'times': {}, 'rtimes': {}}
    for a, attrs in doc.get('activity', {}).items():
        g['times'][a] = (_t((attrs or {}).get('prov:startTime')), _t((attrs or {}).get('prov:endTime')))
    for rel, (ks, kd, _, _) in REL.items():
        for rid, r in doc.get(rel, {}).items():
            g['edges'].append((rel, r.get(ks), r.get(kd)))
            if r.get('prov:time') is not None:
                g['rtimes'][(rel, r.get(ks), r.get(kd))] = _t(r.get('prov:time'))
    return g


def involucros(g):
    """Atividades cujo intervalo contém o de outra atividade (ex.: chamada de função que envolve suas etapas)."""
    itens = sorted((ini, fim, a) for a, (ini, fim) in g['times'].items() if ini and fim)
    inis = [i[0] for i in itens]
    res = set()
    for ini, fim, a in itens:
        for j in range(bisect.bisect_left(inis, ini), bisect.bisect_right(inis, fim)):
            i2, f2, b = itens[j]
            if b != a and f2 <= fim and (i2, f2) != (ini, fim):
                res.add(a); break
    return res


def _t(s):
    if isinstance(s, dict):  # formato {"$": "...", "type": "xsd:dateTime"}
        s = s.get('$')
    try:
        return datetime.fromisoformat(s) if s else None
    except (ValueError, TypeError):
        return None


def tipo_do_no(g, n):
    for t in ('entity', 'activity', 'agent'):
        if n in g[t]:
            return t
    return None


# ----------------------------------------------------------------------------- análise
def analisar(g, saida_regex):
    r = {'E': len(g['entity']), 'A': len(g['activity']), 'Ag': len(g['agent'])}
    r['nos'] = r['E'] + r['A'] + r['Ag']
    cont = Counter(e[0] for e in g['edges'])
    for rel in REL:
        r[rel] = cont.get(rel, 0)
    r['arestas'] = len(g['edges'])

    viol = defaultdict(list)
    # 3.1 tipagem / referências
    for rel, s, d in g['edges']:
        _, _, ts, td = REL[rel]
        if tipo_do_no(g, s) != ts or tipo_do_no(g, d) != td:
            viol['tipagem'].append(f'{rel}({s} -> {d})')
    # 3.2 aciclicidade (Kahn)
    adj, indeg = defaultdict(list), Counter()
    nos = g['entity'] | g['activity'] | g['agent']
    for _, s, d in g['edges']:
        if s in nos and d in nos:
            adj[s].append(d); indeg[d] += 1
    fila = [n for n in nos if indeg[n] == 0]; vistos = 0
    while fila:
        n = fila.pop(); vistos += 1
        for m in adj[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                fila.append(m)
    if vistos != len(nos):
        viol['aciclicidade'].append(f'{len(nos) - vistos} nó(s) em ciclo')
    # 3.4 unicidade de origem
    geradores = defaultdict(list)
    for rel, s, d in g['edges']:
        if rel == 'wasGeneratedBy':
            geradores[s].append(d)
    for e, acts in geradores.items():
        if len(acts) > 1:
            viol['unicidade'].append(f'{e} gerada por {len(acts)} atividades')
    # 3.3 precedência temporal. Com 'time' nas relações: tempo(gera E) <= tempo(usa E).
    # Sem 'time': só há violação certa se quem usa termina antes de quem gera começar.
    avisos = []
    sobrepostos = []
    for rel, a2, e in g['edges']:
        if rel != 'used':
            continue
        tu = g['rtimes'].get(('used', a2, e))
        for a1 in geradores.get(e, []):
            tg = g['rtimes'].get(('wasGeneratedBy', e, a1))
            if tg and tu:
                if tg > tu:
                    viol['precedencia'].append(f'{e} gerada ({tg.isoformat()}) depois de usada por {a2} ({tu.isoformat()})')
                continue
            ini1, fim1 = g['times'].get(a1, (None, None))
            ini2, fim2 = g['times'].get(a2, (None, None))
            if fim2 and ini1 and fim2 < ini1:
                viol['precedencia'].append(f'{a2} termina antes de {a1} começar (e usa {e})')
            elif ini2 and fim1 and ini2 < fim1 and a1 != a2:
                sobrepostos.append(f'{_c(a1)}/{_c(a2)}')
    if sobrepostos:
        avisos.append(f'{len(sobrepostos)} par(es) produtor/consumidor com intervalos sobrepostos '
                      f'(ex.: {", ".join(sobrepostos[:3])}); a ordem exata não é verificável sem `time` nas relações')
    for a, (ini, fim) in g['times'].items():
        if ini and fim and fim < ini:
            viol['precedencia'].append(f'{a}: fim < início')
    r['violacoes'] = dict(viol)

    # sinais de truncamento (heurísticos)
    gerou = {a for acts in geradores.values() for a in acts}
    sinais = []
    envolve = involucros(g)
    if envolve:
        avisos.append(f'{len(envolve)} atividade(s) invólucro (contêm outras): ' + ', '.join(_c(x) for x in sorted(envolve)[:6]))
    sem_geracao = sorted((g['activity'] - gerou) - envolve)
    if sem_geracao:
        sinais.append('atividade(s) sem entidade gerada: ' + ', '.join(_c(x) for x in sem_geracao))
    saidas = [e for e in g['entity'] if re.search(saida_regex, e, re.I) and e in geradores]
    if not saidas:
        sinais.append(f'nenhuma entidade de saída gerada (regex "{saida_regex}")')
    r['sinais'] = sinais
    r['avisos'] = avisos
    r['arestas_dados'] = r['arestas'] - r['wasAssociatedWith']
    r['sem_origem'] = sorted(g['entity'] - set(geradores))
    return r


def _c(n):  # nome curto, sem prefixo
    return n.split(':', 1)[-1]


def grafo_nx(g):
    G = nx.DiGraph()
    for t in ('entity', 'activity', 'agent'):
        for n in g[t]:
            G.add_node(n, tipo=t)
    for rel, s, d in g['edges']:
        if s in G and d in G:
            G.add_edge(s, d, rel=rel)
    return G


def isomorfos(g1, g2):
    if nx is None:
        return None
    return nx.is_isomorphic(grafo_nx(g1), grafo_nx(g2),
                            node_match=lambda a, b: a['tipo'] == b['tipo'],
                            edge_match=lambda a, b: a['rel'] == b['rel'])


def nivel_de(nome):
    n = os.path.basename(nome).lower()
    return next((x for x in NIVEIS if x in n), 'outro')


# ----------------------------------------------------------------------------- saída
def tabela(linhas, cab):
    larg = [max(len(str(x)) for x in col) for col in zip(cab, *linhas)]
    f = lambda l: '  '.join(str(x).ljust(w) for x, w in zip(l, larg))
    return '\n'.join([f(cab), '  '.join('-' * w for w in larg)] + [f(l) for l in linhas])


def estado(r):
    return 'OK' if not r['violacoes'] else 'FALHA(' + ','.join(r['violacoes']) + ')'


def listar(titulo, itens, lim=8):
    if not itens:
        return
    mostra = ', '.join(_c(i) for i in itens[:lim]) + (f' (+{len(itens) - lim})' if len(itens) > lim else '')
    print(f'    {titulo}: {mostra}')


def lint_script(caminho):
    print(f'\n=== CHECAGEM ESTÁTICA DO SCRIPT INSTRUMENTADO: {os.path.basename(caminho)} ===')
    try:
        arvore = ast.parse(open(caminho, encoding='utf-8').read())
    except SyntaxError as e:
        print(f'  [FALHA] sintaxe inválida: {e}'); return 1
    metodos = {'entity', 'activity', 'agent', 'used', 'wasGeneratedBy', 'wasDerivedFrom',
               'wasAssociatedWith', 'wasInformedBy'}
    funcs = {n.name for n in ast.walk(arvore) if isinstance(n, ast.FunctionDef)}
    problemas = 0
    print('  helper _attr definido:', 'sim' if '_attr' in funcs else 'NÃO')
    print('  helper _df_meta definido:', 'sim' if '_df_meta' in funcs else 'não (só necessário se o script usa DataFrame)')
    problemas += '_attr' not in funcs
    for n in ast.walk(arvore):  # json.dumps sem default=str
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'dumps'
                and isinstance(n.func.value, ast.Name) and n.func.value.id == 'json'
                and not any(k.arg == 'default' for k in n.keywords)):
            print(f'  [ALERTA] linha {n.lineno}: json.dumps sem default=str (falha com DataFrame/objetos)')
            problemas += 1
    for n in ast.walk(arvore):  # atributos de d.entity(...) fora de _attr(...)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'entity':
            attrs = n.args[1] if len(n.args) > 1 else next((k.value for k in n.keywords), None)
            if isinstance(attrs, ast.Dict):
                for v in attrs.values:
                    ok = isinstance(v, ast.Constant) or (isinstance(v, ast.Call) and isinstance(v.func, ast.Name)
                                                         and v.func.id == '_attr')
                    if not ok:
                        print(f'  [ALERTA] linha {v.lineno}: atributo de Entity fora de _attr(...)')
                        problemas += 1
            elif isinstance(attrs, ast.Call) and isinstance(attrs.func, ast.Name) and attrs.func.id == '_df_meta':
                pass  # metadados de DataFrame via helper
            elif attrs is not None:
                print(f'  [ALERTA] linha {n.lineno}: atributos de Entity não literais (não verificável)')
    for fn in [n for n in ast.walk(arvore) if isinstance(n, ast.FunctionDef)]:  # try/except que engole
        for t in [n for n in ast.walk(fn) if isinstance(n, ast.Try)]:
            engole = any((h.type is None or (isinstance(h.type, ast.Name) and h.type.id in ('Exception', 'BaseException')))
                         and not any(isinstance(x, ast.Raise) for x in ast.walk(h)) for h in t.handlers)
            qtd = sum(1 for b in t.body for x in ast.walk(b) if isinstance(x, ast.Call)
                      and isinstance(x.func, ast.Attribute) and x.func.attr in metodos)
            if engole and qtd:
                print(f'  [INFO] {fn.name}() linha {t.lineno}: {qtd} chamada(s) prov dentro de try/except Exception '
                      f'(exceção da instrumentação seria engolida -> grafo truncado sem aviso)')
    ser = [n for n in ast.walk(arvore) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
           and n.func.attr == 'serialize']
    print('  serialize encontrado:', 'sim' if ser else 'NÃO')
    problemas += not ser
    print('  resultado:', 'sem alertas' if not problemas else f'{problemas} alerta(s)')
    return problemas


# ----------------------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('entradas', nargs='+', help='arquivos .json, pastas ou padrões (glob)')
    p.add_argument('--baseline', help='arquivo de referência para as diferenças (padrão: o primeiro)')
    p.add_argument('--saida-regex', default='saida|output|tratado|final',
                   help='regex do nome da entidade de saída esperada (padrão: %(default)s)')
    p.add_argument('--csv', help='grava o resumo em CSV')
    p.add_argument('--script', help='script instrumentado a verificar estaticamente')
    a = p.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    arquivos = []
    for e in a.entradas:
        if os.path.isdir(e):
            arquivos += sorted(glob.glob(os.path.join(e, '*.json')))
        else:
            arquivos += sorted(glob.glob(e)) or [e]
    arquivos = list(dict.fromkeys(arquivos))
    if not arquivos:
        sys.exit('Nenhum JSON encontrado.')

    dados = {}
    for f in arquivos:
        try:
            g = carregar(f); dados[f] = (g, analisar(g, a.saida_regex))
        except Exception as ex:
            print(f'[ERRO] {f}: {ex}')
    if not dados:
        sys.exit(1)
    base = a.baseline if a.baseline in dados else next(iter(dados))
    if a.baseline and a.baseline not in dados:
        print(f'[AVISO] baseline "{a.baseline}" não está entre os arquivos; usando {os.path.basename(base)}')

    print('=== RESUMO ===')
    cab = ['arquivo', 'nível', 'E', 'A', 'Ag', 'nós', 'used', 'wGB', 'wDF', 'wAW', 'wIB', 'arestas', 'arest. s/ wAW', 'invariantes', 'truncado?']
    linhas = [[os.path.basename(f), nivel_de(f), r['E'], r['A'], r['Ag'], r['nos'], r['used'], r['wasGeneratedBy'],
               r['wasDerivedFrom'], r['wasAssociatedWith'], r['wasInformedBy'], r['arestas'], r['arestas_dados'], estado(r),
               'SUSPEITO' if r['sinais'] else 'não'] for f, (g, r) in dados.items()]
    print(tabela(linhas, cab))
    if a.csv:
        with open(a.csv, 'w', newline='', encoding='utf-8-sig') as fh:
            w = csv.writer(fh, delimiter=';'); w.writerow(cab); w.writerows(linhas)
        print(f'\nCSV gravado em {a.csv}')

    gb, rb = dados[base]
    print(f'\n=== DIFERENÇAS EM RELAÇÃO A {os.path.basename(base)} ===')
    if nx is None:
        print('(networkx não instalado: isomorfismo não verificado; pip install networkx)')
    for f, (g, r) in dados.items():
        if f == base:
            continue
        d = lambda k: f'{r[k] - rb[k]:+d}'
        print(f'- {os.path.basename(f)}: nós {d("nos")} (E {d("E")}, A {d("A")}), arestas {d("arestas")} '
              f'(used {d("used")}, wGB {d("wasGeneratedBy")}, wDF {d("wasDerivedFrom")}, wAW {d("wasAssociatedWith")})')
        iso = isomorfos(g, gb)
        if iso is not None:
            print(f'    isomorfo ao baseline: {"SIM" if iso else "NÃO"}')
        listar('atividades só aqui', sorted(g['activity'] - gb['activity']))
        listar('atividades só no baseline', sorted(gb['activity'] - g['activity']))
        listar('entidades só aqui', sorted(g['entity'] - gb['entity']))
        listar('entidades só no baseline', sorted(gb['entity'] - g['entity']))

    print('\n=== ALERTAS E AVISOS ===')
    houve = False
    for f, (g, r) in dados.items():
        msgs = [f'violação de {k}: {"; ".join(v[:3])}' + (f' (+{len(v) - 3})' if len(v) > 3 else '')
                for k, v in r['violacoes'].items()] + [f'suspeita de truncamento: {s}' for s in r['sinais']] + [f'aviso: {a}' for a in r['avisos']]
        if msgs:
            houve = True
            print(f'- {os.path.basename(f)}')
            for m in msgs:
                print('    ' + m)
    if not houve:
        print('nenhum alerta ou aviso.')

    por_nivel = defaultdict(list)
    for f, (g, r) in dados.items():
        por_nivel[nivel_de(f)].append((f, g, r))
    print('\n=== POR NÍVEL (variabilidade entre execuções) ===')
    cab2 = ['nível', 'execuções', 'nós (mín/méd/máx)', 'arestas (mín/méd/máx)', 'arest. s/ wAW (mín/méd/máx)', 'com violação', 'suspeitas', 'classes estruturais']
    ln = []
    for niv, runs in por_nivel.items():
        ns = [r['nos'] for _, _, r in runs]; ar = [r['arestas'] for _, _, r in runs]; ad = [r['arestas_dados'] for _, _, r in runs]
        classes = '-'
        if nx is not None:
            reps = []
            for _, g, _ in runs:
                if not any(isomorfos(g, h) for h in reps):
                    reps.append(g)
            classes = len(reps)
        ln.append([niv, len(runs), f'{min(ns)}/{sum(ns) / len(ns):.1f}/{max(ns)}',
                   f'{min(ar)}/{sum(ar) / len(ar):.1f}/{max(ar)}', f'{min(ad)}/{sum(ad) / len(ad):.1f}/{max(ad)}',
                   sum(1 for _, _, r in runs if r['violacoes']), sum(1 for _, _, r in runs if r['sinais']), classes])
    print(tabela(ln, cab2))
    print('(classes estruturais = grupos de grafos isomorfos; >1 em um mesmo nível indica variação entre execuções)')

    ret = 1 if any(r['violacoes'] for _, r in dados.values()) else 0
    if a.script:
        lint_script(a.script)
    sys.exit(ret)


if __name__ == '__main__':
    main()
