#!/usr/bin/env python
# coding: utf-8

import pandas as pd
import prov.model as prov
import json
from datetime import datetime, timezone

# Configuração PROV
d = prov.ProvDocument()
d.add_namespace('ex', 'http://example.org/')
a_script = d.agent('ex:script_executor')
_step = 0
ent_map = {}

def _attr(v):
    try:
        if isinstance(v, pd.DataFrame):
            return json.dumps({'ex:shape': str(v.shape), 'ex:columns': str(list(v.columns))})
        if isinstance(v, (list, dict, tuple, set)):
            return json.dumps(v, default=str)
        return str(v)
    except Exception:
        return '<' + type(v).__name__ + '>'

def extrair_dados(caminho_arquivo):
    global _step, d, a_script, ent_map
    e_caminho = ent_map.get('arg_caminho_arquivo')
    
    print(f"Iniciando a leitura do arquivo: {caminho_arquivo}")
    try:
        _step += 1
        t_start = datetime.now(timezone.utc)
        df = pd.read_csv(caminho_arquivo, encoding="utf-8", delimiter=";")
        t_end = datetime.now(timezone.utc)
        
        act_read = d.activity(f'ex:pd_read_csv_{_step}', startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_read, a_script)
        if e_caminho:
            d.used(act_read, e_caminho)
            
        e_df = d.entity(f'ex:df_local_v{_step}', {'prov:value': _attr(df)})
        d.wasGeneratedBy(e_df, act_read)
        if e_caminho:
            d.wasDerivedFrom(e_df, e_caminho)
            
        ent_map['ret_extrair_dados'] = e_df
        print(f"Número de tuplas/atributos inicial: {df.shape}")
        return df
        
    except FileNotFoundError as e:
        _step += 1
        t_start = datetime.now(timezone.utc)
        t_end = datetime.now(timezone.utc)
        act_err = d.activity(f'ex:except_filenotfound_{_step}', startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_err, a_script)
        
        print(f"Erro: O arquivo '{caminho_arquivo}' não foi encontrado.")
        print("Por favor, coloque o arquivo no mesmo diretório do script.")
        ent_map['ret_extrair_dados'] = None
        return None
        
    except Exception as e:
        _step += 1
        t_start = datetime.now(timezone.utc)
        t_end = datetime.now(timezone.utc)
        act_err = d.activity(f'ex:except_generic_{_step}', startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_err, a_script)
        
        print(f"Ocorreu um erro inesperado ao ler o arquivo: {e}")
        ent_map['ret_extrair_dados'] = None
        return None

def transformar_dados(df):
    global _step, d, a_script, ent_map
    e_df = ent_map.get('arg_df_transformar')

    if df is None:
        _step += 1
        t_start = datetime.now(timezone.utc)
        t_end = datetime.now(timezone.utc)
        act_if = d.activity(f'ex:if_df_none_{_step}', startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_if, a_script)
        if e_df:
            d.used(act_if, e_df)
        ent_map['ret_transformar_dados'] = None
        return None

    print("Iniciando transformações...")

    # 1. Corrigir coluna 'UF' com base no 'Município'
    print("Corrigindo 'UF' com base no 'Município'...")
    _step += 1
    t_start = datetime.now(timezone.utc)
    correcoes_estado = {
        "Rio de Janeiro": "RJ",
        "Fortaleza": "CE",
    }
    t_end = datetime.now(timezone.utc)
    
    act_dict = d.activity(f'ex:assign_correcoes_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_dict, a_script)
    e_correcoes = d.entity(f'ex:correcoes_v{_step}', {'prov:value': _attr(correcoes_estado)})
    d.wasGeneratedBy(e_correcoes, act_dict)
    
    _step += 1
    t_start = datetime.now(timezone.utc)
    df['UF'] = df['Município'].map(correcoes_estado).fillna(df['UF'])
    t_end = datetime.now(timezone.utc)
    
    act_map = d.activity(f'ex:map_fillna_uf_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_map, a_script)
    if e_df:
        d.used(act_map, e_df)
    d.used(act_map, e_correcoes)
    
    e_df_v2 = d.entity(f'ex:df_local_v{_step}', {'prov:value': _attr(df)})
    d.wasGeneratedBy(e_df_v2, act_map)
    if e_df:
        d.wasDerivedFrom(e_df_v2, e_df)
    d.wasDerivedFrom(e_df_v2, e_correcoes)
    e_df = e_df_v2

    # 2. Recalcular 'Valor total pago'
    print("Recalculando 'Valor total pago'...")
    _step += 1
    t_start = datetime.now(timezone.utc)
    df['Valor total pago'] = (df['Preço unitário'] * df['Quantidade comprada']) + df['Taxa de entrega']
    t_end = datetime.now(timezone.utc)
    
    act_recalc = d.activity(f'ex:recalc_valor_total_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_recalc, a_script)
    d.used(act_recalc, e_df)
    
    e_df_v3 = d.entity(f'ex:df_local_v{_step}', {'prov:value': _attr(df)})
    d.wasGeneratedBy(e_df_v3, act_recalc)
    d.wasDerivedFrom(e_df_v3, e_df)
    e_df = e_df_v3

    # 3. Remover linhas com 'CPF do cliente' nulo ou vazio
    print("Removendo registros com 'CPF do cliente' nulo ou vazio...")
    _step += 1
    t_start = datetime.now(timezone.utc)
    df = df[df["CPF do cliente"].notna() & (df["CPF do cliente"] != "")]
    t_end = datetime.now(timezone.utc)
    
    act_filter_cpf = d.activity(f'ex:filter_cpf_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_filter_cpf, a_script)
    d.used(act_filter_cpf, e_df)
    
    e_df_v4 = d.entity(f'ex:df_local_v{_step}', {'prov:value': _attr(df)})
    d.wasGeneratedBy(e_df_v4, act_filter_cpf)
    d.wasDerivedFrom(e_df_v4, e_df)
    e_df = e_df_v4
    
    print(f"Número de tuplas/atributos após filtro de CPF: {df.shape}")

    # 4. Remover linhas com 'Nome do cliente' nulo ou vazio
    print("Removendo registros com 'Nome do cliente' nulo ou vazio...")
    _step += 1
    t_start = datetime.now(timezone.utc)
    df = df[df["Nome do cliente"].notna() & (df["Nome do cliente"] != "")]
    t_end = datetime.now(timezone.utc)
    
    act_filter_nome = d.activity(f'ex:filter_nome_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_filter_nome, a_script)
    d.used(act_filter_nome, e_df)
    
    e_df_v5 = d.entity(f'ex:df_local_v{_step}', {'prov:value': _attr(df)})
    d.wasGeneratedBy(e_df_v5, act_filter_nome)
    d.wasDerivedFrom(e_df_v5, e_df)
    e_df = e_df_v5
    
    print(f"Número final de tuplas/atributos: {df.shape}")
    print("Transformações concluídas.")
    
    ent_map['ret_transformar_dados'] = e_df
    return df

def carregar_dados(df, caminho_saida):
    global _step, d, a_script, ent_map
    e_df = ent_map.get('arg_df_carregar')
    e_saida = ent_map.get('arg_caminho_saida')

    if df is None:
        _step += 1
        t_start = datetime.now(timezone.utc)
        t_end = datetime.now(timezone.utc)
        act_if = d.activity(f'ex:if_df_none_carregar_{_step}', startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_if, a_script)
        if e_df:
            d.used(act_if, e_df)
        print("Nenhum dado para salvar.")
        return

    print(f"Salvando arquivo tratado em: {caminho_saida}")
    try:
        _step += 1
        t_start = datetime.now(timezone.utc)
        df.to_csv(caminho_saida, index=False, encoding="utf-8")
        t_end = datetime.now(timezone.utc)
        
        act_to_csv = d.activity(f'ex:to_csv_{_step}', startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_to_csv, a_script)
        if e_df:
            d.used(act_to_csv, e_df)
        if e_saida:
            d.used(act_to_csv, e_saida)
            
        e_file_out = d.entity(f'ex:csv_salvo_{_step}', {'prov:value': _attr(caminho_saida)})
        d.wasGeneratedBy(e_file_out, act_to_csv)
        if e_df:
            d.wasDerivedFrom(e_file_out, e_df)
            
        print(f"✅ Novo arquivo salvo com sucesso como {caminho_saida}")
        
    except Exception as e:
        _step += 1
        t_start = datetime.now(timezone.utc)
        t_end = datetime.now(timezone.utc)
        act_err = d.activity(f'ex:except_to_csv_{_step}', startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_err, a_script)
        if e_df:
            d.used(act_err, e_df)
        print(f"Ocorreu um erro ao salvar o arquivo: {e}")

def main():
    global _step, d, a_script, ent_map
    
    _step += 1
    t_start = datetime.now(timezone.utc)
    arquivo_entrada = 'clientes_compras_grupo_1.csv'
    t_end = datetime.now(timezone.utc)
    
    act_assign1 = d.activity(f'ex:assign_arq_entrada_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_assign1, a_script)
    e_arq_entrada = d.entity(f'ex:arq_entrada_v{_step}', {'prov:value': _attr(arquivo_entrada)})
    d.wasGeneratedBy(e_arq_entrada, act_assign1)
    
    _step += 1
    t_start = datetime.now(timezone.utc)
    arquivo_saida = 'cliente_compras_grupo_1_tratado.csv'
    t_end = datetime.now(timezone.utc)
    
    act_assign2 = d.activity(f'ex:assign_arq_saida_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_assign2, a_script)
    e_arq_saida = d.entity(f'ex:arq_saida_v{_step}', {'prov:value': _attr(arquivo_saida)})
    d.wasGeneratedBy(e_arq_saida, act_assign2)

    # Extração
    _step += 1
    t_start = datetime.now(timezone.utc)
    ent_map['arg_caminho_arquivo'] = e_arq_entrada
    df = extrair_dados(arquivo_entrada)
    t_end = datetime.now(timezone.utc)
    
    act_call_extrair = d.activity(f'ex:call_extrair_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_call_extrair, a_script)
    d.used(act_call_extrair, e_arq_entrada)
    
    e_df_main = d.entity(f'ex:df_main_v{_step}', {'prov:value': _attr(df)})
    d.wasGeneratedBy(e_df_main, act_call_extrair)
    if ent_map.get('ret_extrair_dados'):
        d.wasDerivedFrom(e_df_main, ent_map['ret_extrair_dados'])
        d.used(act_call_extrair, ent_map['ret_extrair_dados'])
    
    # Transformação
    _step += 1
    t_start = datetime.now(timezone.utc)
    ent_map['arg_df_transformar'] = e_df_main
    df_tratado = transformar_dados(df)
    t_end = datetime.now(timezone.utc)
    
    act_call_transformar = d.activity(f'ex:call_transformar_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_call_transformar, a_script)
    d.used(act_call_transformar, e_df_main)
    
    e_df_tratado_main = d.entity(f'ex:df_tratado_main_v{_step}', {'prov:value': _attr(df_tratado)})
    d.wasGeneratedBy(e_df_tratado_main, act_call_transformar)
    if ent_map.get('ret_transformar_dados'):
        d.wasDerivedFrom(e_df_tratado_main, ent_map['ret_transformar_dados'])
        d.used(act_call_transformar, ent_map['ret_transformar_dados'])
    
    # Carga
    _step += 1
    t_start = datetime.now(timezone.utc)
    ent_map['arg_df_carregar'] = e_df_tratado_main
    ent_map['arg_caminho_saida'] = e_arq_saida
    carregar_dados(df_tratado, arquivo_saida)
    t_end = datetime.now(timezone.utc)
    
    act_call_carregar = d.activity(f'ex:call_carregar_{_step}', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_call_carregar, a_script)
    d.used(act_call_carregar, e_df_tratado_main)
    d.used(act_call_carregar, e_arq_saida)
    
    d.serialize('provenance_w3c.json', format='json')

if __name__ == "__main__":
    main()