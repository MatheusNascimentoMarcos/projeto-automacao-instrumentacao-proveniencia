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

# Configuração Global de Proveniência (W3C-PROV)
d = prov.ProvDocument()
d.add_namespace('ex', 'http://example.org/')
a_script = d.agent('ex:script_executor')
_prov_state = {}

def _attr(v):
    """Helper para sanitizar atributos da proveniência (CRÍTICO)"""
    try:
        if isinstance(v, (list, dict, tuple, set)):
            return json.dumps(v, default=str)
        return str(v)
    except Exception:
        return '<' + type(v).__name__ + '>'

def extrair_dados(caminho_arquivo):
    """
    Carrega os dados do arquivo CSV inicial.
    """
    global _prov_state
    print(f"Iniciando a leitura do arquivo: {caminho_arquivo}")
    
    t_start = datetime.now(timezone.utc)
    df = None
    try:
        df = pd.read_csv(caminho_arquivo, encoding="utf-8", delimiter=";")
        print(f"Número de tuplas/atributos inicial: {df.shape}")
    except FileNotFoundError:
        print(f"Erro: O arquivo '{caminho_arquivo}' não foi encontrado.")
        print("Por favor, coloque o arquivo no mesmo diretório do script.")
    except Exception as e:
        print(f"Ocorreu um erro inesperado ao ler o arquivo: {e}")
        
    t_end = datetime.now(timezone.utc)
    
    # Registro de Proveniência - Extração
    act_extrair = d.activity('ex:extrair_dados', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_extrair, a_script)
    
    e_arquivo = d.entity('ex:arquivo_entrada', {'prov:value': _attr(caminho_arquivo)})
    d.used(act_extrair, e_arquivo)
    
    if df is not None:
        e_df = d.entity('ex:df_v1', {
            'ex:shape': _attr(str(df.shape)), 
            'ex:columns': _attr(str(list(df.columns)))
        })
        d.wasGeneratedBy(e_df, act_extrair)
        d.wasDerivedFrom(e_df, e_arquivo)
        _prov_state['df_atual'] = e_df

    return df

def transformar_dados(df):
    """
    Aplica as regras de limpeza e transformação no DataFrame.
    """
    global _prov_state
    if df is None:
        return None

    print("Iniciando transformações...")
    e_df_atual = _prov_state.get('df_atual')

    # 1. Corrigir coluna 'UF' com base no 'Município'
    print("Corrigindo 'UF' com base no 'Município'...")
    t_start_uf = datetime.now(timezone.utc)
    correcoes_estado = {
        "Rio de Janeiro": "RJ",
        "Fortaleza": "CE",
    }
    df['UF'] = df['Município'].map(correcoes_estado).fillna(df['UF'])
    t_end_uf = datetime.now(timezone.utc)
    
    # Proveniência - Correção de UF
    act_corrigir = d.activity('ex:corrigir_uf', startTime=t_start_uf, endTime=t_end_uf)
    d.wasAssociatedWith(act_corrigir, a_script)
    e_correcoes = d.entity('ex:correcoes_estado', {'prov:value': _attr(correcoes_estado)})
    d.used(act_corrigir, e_correcoes)
    
    if e_df_atual:
        d.used(act_corrigir, e_df_atual)
        
    e_df_v2 = d.entity('ex:df_v2', {
        'ex:shape': _attr(str(df.shape)), 
        'ex:columns': _attr(str(list(df.columns)))
    })
    d.wasGeneratedBy(e_df_v2, act_corrigir)
    if e_df_atual:
        d.wasDerivedFrom(e_df_v2, e_df_atual)
    e_df_atual = e_df_v2

    # 2. Recalcular 'Valor total pago'
    print("Recalculando 'Valor total pago'...")
    t_start_valor = datetime.now(timezone.utc)
    df['Valor total pago'] = (df['Preço unitário'] * df['Quantidade comprada']) + df['Taxa de entrega']
    t_end_valor = datetime.now(timezone.utc)
    
    # Proveniência - Recálculo
    act_recalcular = d.activity('ex:recalcular_valor_total', startTime=t_start_valor, endTime=t_end_valor)
    d.wasAssociatedWith(act_recalcular, a_script)
    d.used(act_recalcular, e_df_atual)
    
    e_df_v3 = d.entity('ex:df_v3', {
        'ex:shape': _attr(str(df.shape)), 
        'ex:columns': _attr(str(list(df.columns)))
    })
    d.wasGeneratedBy(e_df_v3, act_recalcular)
    d.wasDerivedFrom(e_df_v3, e_df_atual)
    e_df_atual = e_df_v3

    # 3. Remover linhas com 'CPF do cliente' nulo ou vazio
    print("Removendo registros com 'CPF do cliente' nulo ou vazio...")
    t_start_cpf = datetime.now(timezone.utc)
    df = df[df["CPF do cliente"].notna() & (df["CPF do cliente"] != "")]
    t_end_cpf = datetime.now(timezone.utc)
    print(f"Número de tuplas/atributos após filtro de CPF: {df.shape}")
    
    # Proveniência - Filtro CPF
    act_filtro_cpf = d.activity('ex:filtrar_cpf', startTime=t_start_cpf, endTime=t_end_cpf)
    d.wasAssociatedWith(act_filtro_cpf, a_script)
    d.used(act_filtro_cpf, e_df_atual)
    
    e_df_v4 = d.entity('ex:df_v4', {
        'ex:shape': _attr(str(df.shape)), 
        'ex:columns': _attr(str(list(df.columns)))
    })
    d.wasGeneratedBy(e_df_v4, act_filtro_cpf)
    d.wasDerivedFrom(e_df_v4, e_df_atual)
    e_df_atual = e_df_v4

    # 4. Remover linhas com 'Nome do cliente' nulo ou vazio
    print("Removendo registros com 'Nome do cliente' nulo ou vazio...")
    t_start_nome = datetime.now(timezone.utc)
    df = df[df["Nome do cliente"].notna() & (df["Nome do cliente"] != "")]
    t_end_nome = datetime.now(timezone.utc)
    print(f"Número final de tuplas/atributos: {df.shape}")
    
    # Proveniência - Filtro Nome
    act_filtro_nome = d.activity('ex:filtrar_nome', startTime=t_start_nome, endTime=t_end_nome)
    d.wasAssociatedWith(act_filtro_nome, a_script)
    d.used(act_filtro_nome, e_df_atual)
    
    e_df_v5 = d.entity('ex:df_v5', {
        'ex:shape': _attr(str(df.shape)), 
        'ex:columns': _attr(str(list(df.columns)))
    })
    d.wasGeneratedBy(e_df_v5, act_filtro_nome)
    d.wasDerivedFrom(e_df_v5, e_df_atual)
    e_df_atual = e_df_v5
    
    print("Transformações concluídas.")
    _prov_state['df_atual'] = e_df_atual
    
    return df

def carregar_dados(df, caminho_saida):
    """
    Salva o DataFrame tratado em um novo arquivo CSV.
    """
    global _prov_state
    if df is None:
        print("Nenhum dado para salvar.")
        return

    print(f"Salvando arquivo tratado em: {caminho_saida}")
    e_df_atual = _prov_state.get('df_atual')
    t_start = datetime.now(timezone.utc)
    sucesso = False
    
    try:
        df.to_csv(caminho_saida, index=False, encoding="utf-8")
        print(f"✅ Novo arquivo salvo com sucesso como {caminho_saida}")
        sucesso = True
    except Exception as e:
        print(f"Ocorreu um erro ao salvar o arquivo: {e}")
        
    t_end = datetime.now(timezone.utc)
    
    # Proveniência - Carga de Dados
    act_carregar = d.activity('ex:carregar_dados', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_carregar, a_script)
    if e_df_atual:
        d.used(act_carregar, e_df_atual)
        
    if sucesso:
        e_arquivo_saida = d.entity('ex:arquivo_saida', {'prov:value': _attr(caminho_saida)})
        d.wasGeneratedBy(e_arquivo_saida, act_carregar)
        if e_df_atual:
            d.wasDerivedFrom(e_arquivo_saida, e_df_atual)

def main():
    """
    Orquestra o processo de ETL.
    """
    t_start = datetime.now(timezone.utc)
    
    arquivo_entrada = 'clientes_compras_grupo_1.csv'
    arquivo_saida = 'cliente_compras_grupo_1_tratado.csv'

    # Extração
    df = extrair_dados(arquivo_entrada)
    
    # Transformação
    df_tratado = transformar_dados(df)
    
    # Carga
    carregar_dados(df_tratado, arquivo_saida)
    
    t_end = datetime.now(timezone.utc)
    
    # Proveniência - Orquestração Main
    act_main = d.activity('ex:main_execution', startTime=t_start, endTime=t_end)
    d.wasAssociatedWith(act_main, a_script)
    
    # Salvar documento de proveniência ao fim da execução
    try:
        d.serialize('provenance_w3c.json', format='json')
    except Exception:
        pass

if __name__ == "__main__":
    main()