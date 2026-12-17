"""Matriz de uma raiz de CNPJ, para quem consulta uma filial.

A matriz costuma ser o estabelecimento 0001, mas nao sempre: quando a sede
original e baixada, outro estabelecimento da mesma raiz pode virar a matriz.
"""
from contextlib import contextmanager

from fastapi.testclient import TestClient

from app import api
from app.api import app, montar_consulta_matriz


def test_procura_so_na_faixa_da_raiz_que_a_chave_primaria_atende():
    sql, parametros = montar_consulta_matriz("17194077000657")

    assert "cnpj BETWEEN %(de)s AND %(ate)s" in sql
    assert "matriz_filial = 'Matriz'" in sql
    assert parametros == {"de": "17194077000000", "ate": "17194077999999"}


def test_prefere_a_matriz_ativa_a_baixada():
    sql, _ = montar_consulta_matriz("17194077000657")

    assert "ORDER BY (situacao_cadastral = 'Ativa') DESC" in sql
    assert sql.rstrip().endswith("LIMIT 1")


def test_cnpj_invalido_nao_monta_consulta():
    assert montar_consulta_matriz("1719407700065") is None
    assert montar_consulta_matriz("") is None


LINHA = {
    "cnpj": "17194077000823",
    "razao_social": "CMT ENGENHARIA LTDA",
    "nome_fantasia": "CMT",
    "cnae_principal": "4211101",
    "situacao_cadastral": "Ativa",
    "data_inicio_atividade": None,
    "porte_empresa": "Demais",
    "matriz_filial": "Matriz",
    "uf": "DF",
    "municipio": "Brasilia",
    "codigo_municipio": "9701",
    "capital_social": None,
}


class _Resultado:
    def __init__(self, linha):
        self.linha = linha

    def fetchone(self):
        return self.linha


class _Conexao:
    def __init__(self, linha):
        self.linha = linha
        self.comandos = []

    def execute(self, sql, parametros=None):
        self.comandos.append((sql, parametros))
        return _Resultado(self.linha)


class _Pool:
    def __init__(self, conexao):
        self.conexao = conexao

    @contextmanager
    def connection(self):
        yield self.conexao


def _pedir(monkeypatch, linha, cnpj):
    conexao = _Conexao(linha)
    monkeypatch.setattr(api, "pool", _Pool(conexao))
    monkeypatch.setattr(api, "dominios", lambda: {})
    return TestClient(app).get(f"/matriz/{cnpj}"), conexao


def test_devolve_a_matriz_encontrada(monkeypatch):
    resposta, conexao = _pedir(monkeypatch, LINHA, "17194077000657")

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["cnpj"] == "17194077000823"
    assert corpo["situacao_cadastral"] == "Ativa"
    assert corpo["matriz_filial"] == "Matriz"
    assert conexao.comandos[0][1] == {"de": "17194077000000", "ate": "17194077999999"}


def test_raiz_sem_matriz_na_base_e_404(monkeypatch):
    resposta, _ = _pedir(monkeypatch, None, "17194077000657")

    assert resposta.status_code == 404


def test_cnpj_invalido_e_400_sem_ir_ao_banco(monkeypatch):
    resposta, conexao = _pedir(monkeypatch, LINHA, "123")

    assert resposta.status_code == 400
    assert conexao.comandos == []
