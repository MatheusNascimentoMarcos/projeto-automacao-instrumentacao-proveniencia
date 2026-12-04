#!/usr/bin/env python
# coding: utf-8

# # Script ETL - Tratamento de Dados de Clientes e Compras
# 
# Este script converte o notebook 'ETL.ipynb' para um arquivo Python executável.
# Ele lê um arquivo CSV, aplica várias transformações de limpeza de dados
# e salva o resultado em um novo arquivo CSV.

import pandas as pd
import prov.model as prov
import json
from datetime import datetime, timezone

# --- Configuração PROV (W3C) ---
d = prov.ProvDocument()
d.add_namespace('ex', 'http://example.org/')
a_script = d.agent('ex:script_executor')
_step = 0

def _attr(v):
    """Helper para serialização segura de atributos PROV."""
    try:
        if isinstance(v, (list, dict, tuple, set)):
            return json.dumps(v, default=str)
        return str(v)
    except Exception:
        return '<' + type(v).__name__ + '>'

def _df_meta(df):
    """Helper para extração segura de metadados de DataFrame."""
    if df is None:
        return {'prov:value': _attr(None)}
    try:
        return {
            'ex:shape': _attr(str(df.shape)),
            'ex:columns': _attr(str(list(df.columns)))
        }
    except Exception:
        return {'prov:value': _attr(df)}
# -------------------------------

def extrair_dados(caminho_arquivo, e_caminho_arquivo=None):
    """
    Carrega os dados do arquivo CSV inicial.
    """
    global _step, d, a_script
    print(f"Iniciando a leitura do arquivo: {caminho_arquivo}")
    try:
        _step += 1
        t_start = datetime.now(timezone.utc)
        df = pd.read_csv(caminho_arquivo, encoding="utf-8", delimiter=";")
        t_end = datetime.now(timezone.utc)
        
        act = d.activity(f"ex:read_csv_{_step}", startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act, a_script)
        if e_caminho_arquivo:
            d.used(act, e_caminho_arquivo)
            
        e_df = d.entity(f"ex:df_v{_step}", _df_meta(df))
        d.wasGeneratedBy(e_df, act)
        if e_caminho_arquivo:
            d.wasDerivedFrom(e_df, e_caminho_arquivo)
            
        print(f"Número de tuplas/atributos inicial: {df.shape}")
        return df, e_df
    except FileNotFoundError as e_exc:
        print(f"Erro: O arquivo '{caminho_arquivo}' não foi encontrado.")
        print("Por favor, coloque o arquivo no mesmo diretório do script.")
        
        _step += 1
        t_start = datetime.now(timezone.utc)
        df = None
        t_end = datetime.now(timezone.utc)
        
        act_err = d.activity(f"ex:file_not_found_err_{_step}", startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_err, a_script)
        if e_caminho_arquivo:
            d.used(act_err, e_caminho_arquivo)
            
        e_df_err = d.entity(f"ex:df_v{_step}", _df_meta(df))
        d.wasGeneratedBy(e_df_err, act_err)
        return df, e_df_err
    except Exception as e_exc:
        print(f"Ocorreu um erro inesperado ao ler o arquivo: {e_exc}")
        
        _step += 1
        t_start = datetime.now(timezone.utc)
        df = None
        t_end = datetime.now(timezone.utc)
        
        act_err = d.activity(f"ex:read_err_{_step}", startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_err, a_script)
        if e_caminho_arquivo:
            d.used(act_err, e_caminho_arquivo)
            
        e_df_err = d.entity(f"ex:df_v{_step}", _df_meta(df))
        d.wasGeneratedBy(e_df_err, act_err)
        return df, e_df_err

def transformar_dados(df, e_df=None):
    """
    Aplica as regras de limpeza e transformação no DataFrame.
    """
    global _step, d, a_script
    
    if df is None:
        _step += 1
        t_start = datetime.now(timezone.utc)
        res = None
        t_end = datetime.now(timezone.utc)
        
        act_none = d.activity(f"ex:transform_none_{_step}", startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_none, a_script)
        e_res = d.entity(f"ex:df_v{_step}", {'prov:value': _attr(res)})
        d.wasGeneratedBy(e_res, act_none)
        if e_df:
            d.wasDerivedFrom(e_res, e_df)
        return res, e_res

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
    
    act_init_corr = d.activity(f"ex:init_correcoes_{_step}", startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_init_corr, a_script)
    e_corr = d.entity(f"ex:correcoes_v{_step}", {'prov:value': _attr(correcoes_estado)})
    d.wasGeneratedBy(e_corr, act_init_corr)

    _step += 1
    t_start = datetime.now(timezone.utc)
    df['UF'] = df['Município'].map(correcoes_estado).fillna(df['UF'])
    t_end = datetime.now(timezone.utc)
    
    act_map_uf = d.activity(f"ex:transform_uf_{_step}", startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_map_uf, a_script)
    if e_df:
        d.used(act_map_uf, e_df)
    d.used(act_map_uf, e_corr)
    
    e_df_1 = d.entity(f"ex:df_v{_step}", _df_meta(df))
    d.wasGeneratedBy(e_df_1, act_map_uf)
    if e_df:
        d.wasDerivedFrom(e_df_1, e_df)
    d.wasDerivedFrom(e_df_1, e_corr)

    # 2. Recalcular 'Valor total pago'
    print("Recalculando 'Valor total pago'...")
    _step += 1
    t_start = datetime.now(timezone.utc)
    df['Valor total pago'] = (df['Preço unitário'] * df['Quantidade comprada']) + df['Taxa de entrega']
    t_end = datetime.now(timezone.utc)
    
    act_calc_valor = d.activity(f"ex:calc_valor_total_{_step}", startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_calc_valor, a_script)
    d.used(act_calc_valor, e_df_1)
    
    e_df_2 = d.entity(f"ex:df_v{_step}", _df_meta(df))
    d.wasGeneratedBy(e_df_2, act_calc_valor)
    d.wasDerivedFrom(e_df_2, e_df_1)

    # 3. Remover linhas com 'CPF do cliente' nulo ou vazio
    print("Removendo registros com 'CPF do cliente' nulo ou vazio...")
    _step += 1
    t_start = datetime.now(timezone.utc)
    df = df[df["CPF do cliente"].notna() & (df["CPF do cliente"] != "")]
    t_end = datetime.now(timezone.utc)
    
    act_filter_cpf = d.activity(f"ex:filter_cpf_{_step}", startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_filter_cpf, a_script)
    d.used(act_filter_cpf, e_df_2)
    
    e_df_3 = d.entity(f"ex:df_v{_step}", _df_meta(df))
    d.wasGeneratedBy(e_df_3, act_filter_cpf)
    d.wasDerivedFrom(e_df_3, e_df_2)
    print(f"Número de tuplas/atributos após filtro de CPF: {df.shape}")

    # 4. Remover linhas com 'Nome do cliente' nulo ou vazio
    print("Removendo registros com 'Nome do cliente' nulo ou vazio...")
    _step += 1
    t_start = datetime.now(timezone.utc)
    df = df[df["Nome do cliente"].notna() & (df["Nome do cliente"] != "")]
    t_end = datetime.now(timezone.utc)
    
    act_filter_nome = d.activity(f"ex:filter_nome_{_step}", startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_filter_nome, a_script)
    d.used(act_filter_nome, e_df_3)
    
    e_df_4 = d.entity(f"ex:df_v{_step}", _df_meta(df))
    d.wasGeneratedBy(e_df_4, act_filter_nome)
    d.wasDerivedFrom(e_df_4, e_df_3)
    print(f"Número final de tuplas/atributos: {df.shape}")
    
    print("Transformações concluídas.")
    return df, e_df_4

def carregar_dados(df, caminho_saida, e_df=None, e_caminho_saida=None):
    """
    Salva o DataFrame tratado em um novo arquivo CSV.
    """
    global _step, d, a_script
    if df is None:
        print("Nenhum dado para salvar.")
        _step += 1
        t_start = datetime.now(timezone.utc)
        t_end = datetime.now(timezone.utc)
        act_save_none = d.activity(f"ex:save_none_{_step}", startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_save_none, a_script)
        if e_df:
            d.used(act_save_none, e_df)
        return

    print(f"Salvando arquivo tratado em: {caminho_saida}")
    try:
        _step += 1
        t_start = datetime.now(timezone.utc)
        df.to_csv(caminho_saida, index=False, encoding="utf-8")
        t_end = datetime.now(timezone.utc)
        
        act_save = d.activity(f"ex:to_csv_{_step}", startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_save, a_script)
        if e_df:
            d.used(act_save, e_df)
        if e_caminho_saida:
            d.used(act_save, e_caminho_saida)
            
        e_file_out = d.entity(f"ex:file_out_v{_step}", {'prov:value': _attr(caminho_saida)})
        d.wasGeneratedBy(e_file_out, act_save)
        if e_df:
            d.wasDerivedFrom(e_file_out, e_df)
            
        print(f"✅ Novo arquivo salvo com sucesso como {caminho_saida}")
        
    except Exception as e:
        print(f"Ocorreu um erro ao salvar o arquivo: {e}")
        _step += 1
        t_start = datetime.now(timezone.utc)
        t_end = datetime.now(timezone.utc)
        act_save_err = d.activity(f"ex:save_err_{_step}", startTime=t_start, endTime=t_end)
        d.wasAssociatedWith(act_save_err, a_script)
        if e_df:
            d.used(act_save_err, e_df)

def main():
    """
    Orquestra o processo de ETL.
    """
    global _step, d, a_script

    _step += 1
    t_start = datetime.now(timezone.utc)
    arquivo_entrada = 'clientes_compras_grupo_1.csv'
    t_end = datetime.now(timezone.utc)
    
    act_init_arq_in = d.activity(f"ex:init_arquivo_entrada_{_step}", startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_init_arq_in, a_script)
    e_arq_in = d.entity(f"ex:arquivo_entrada_v{_step}", {'prov:value': _attr(arquivo_entrada)})
    d.wasGeneratedBy(e_arq_in, act_init_arq_in)

    _step += 1
    t_start = datetime.now(timezone.utc)
    arquivo_saida = 'cliente_compras_grupo_1_tratado.csv'
    t_end = datetime.now(timezone.utc)
    
    act_init_arq_out = d.activity(f"ex:init_arquivo_saida_{_step}", startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_init_arq_out, a_script)
    e_arq_out = d.entity(f"ex:arquivo_saida_v{_step}", {'prov:value': _attr(arquivo_saida)})
    d.wasGeneratedBy(e_arq_out, act_init_arq_out)

    # Extração
    df, e_df = extrair_dados(arquivo_entrada, e_arq_in)
    
    # Transformação
    df_tratado, e_df_tratado = transformar_dados(df, e_df)
    
    # Carga
    carregar_dados(df_tratado, arquivo_saida, e_df_tratado, e_arq_out)
    
    # Serialização da Proveniência
    try:
        d.serialize('provenance_w3c.json', format='json')
    except Exception:
        pass

if __name__ == "__main__":
    main()