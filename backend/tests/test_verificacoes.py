"""Verificações automáticas dos alarmes (T34)."""

from typing import Any

import duckdb
import pytest
from fastapi.testclient import TestClient

from app.stats.verificacoes import checagens_secao, resumo

BASE: dict[str, Any] = {
    "bu_t1": True,
    "bu_t2": True,
    "bu_dif_t1": 0,
    "bu_dif_t2": 0,
    "comp_t1": 150,
    "comp_t2": 140,
    "tipo_urna_t1": "Apurada",
    "tipo_urna_t2": "Apurada",
    "local_t1": 10,
    "local_t2": 10,
    "nm_local_t1": "ESCOLA A",
    "nm_local_t2": "ESCOLA A",
    "local_especial": None,
    "aptos_t1": 200,
    "aptos_t2": 200,
    "aptos_local_t1": 800,
    "aptos_local_t2": 800,
    "recebeu_agregadas_t1": 0,
    "recebeu_agregadas_t2": 0,
    "agregada_em_t1": None,
    "agregada_em_t2": None,
    "min_apos_17_t1": 3.0,
    "min_apos_17_t2": 4.0,
}


def _status(r: dict[str, Any]) -> dict[str, str]:
    return {c["codigo"]: c["status"] for c in checagens_secao(r, True)}


def test_secao_sem_nada_a_explicar() -> None:
    ch = checagens_secao(BASE, True)
    assert resumo(ch) == "sem_explicacao_nos_dados"
    assert _status(BASE) == {
        "boletim": "confere",
        "local": "confere",
        "aptos": "confere",
        "manual": "manual",
    }


@pytest.mark.parametrize(
    ("mudanca", "codigo", "status"),
    [
        ({"aptos_t2": 120, "aptos_local_t2": 800}, "aptos", "explica"),  # remanejamento
        ({"aptos_t2": 120, "aptos_local_t2": 720}, "aptos", "atencao"),
        ({"aptos_t2": 199, "aptos_local_t2": 799}, "aptos", "confere"),  # dentro da tolerância
        ({"local_t2": 11, "nm_local_t2": "ESCOLA B"}, "local", "explica"),
        ({"agregada_em_t2": 7}, "agregacao", "explica"),
        ({"bu_dif_t2": 12}, "boletim", "atencao"),
        ({"bu_t2": False, "comp_t2": 0}, "boletim_vazio", "explica"),
        ({"bu_t2": False}, "boletim", "atencao"),
        ({"local_especial": "prisional"}, "especial", "explica"),
        ({"min_apos_17_t2": -45.0}, "horario", "atencao"),
        ({"tipo_urna_t2": "Votação por cédula"}, "urna", "atencao"),
    ],
)
def test_regras(mudanca: dict[str, Any], codigo: str, status: str) -> None:
    assert _status({**BASE, **mudanca})[codigo] == status


def test_sem_boletim_carregado_nao_cobra_boletim() -> None:
    codigos = {c["codigo"] for c in checagens_secao(BASE, False)}
    assert "boletim" not in codigos and "horario" not in codigos


def test_fixtures(client: TestClient, db_completo: Any) -> None:
    con = duckdb.connect(str(db_completo), read_only=True)
    por = dict(
        con.execute(
            "SELECT modulo || ':' || resumo, count(*) FROM res_verificacoes GROUP BY 1"
        ).fetchall()
    )
    # A4: seções sem votante no 1º turno não têm boletim; a ausência é explicada
    assert por.get("salto_zero:possivel_explicacao") == 2
    assert "salto_zero:atencao" not in por
    # A8: biometria plantada sem outra explicação nos dados
    assert por.get("biometria:sem_explicacao_nos_dados") == 5
    # boletins sintéticos batem com o arquivo publicado
    (dif,) = con.execute(
        "SELECT count(*) FROM mart_verif_secao "
        "WHERE coalesce(bu_dif_t1, 0) + coalesce(bu_dif_t2, 0) > 0"
    ).fetchall()[0]
    assert dif == 0
    # A5: a hospedeira da agregação recebe a explicação
    r = client.get("/verificacoes/secao/RR/90010/1/21").json()
    assert {c["codigo"] for c in r["checagens"]} >= {"agregacao", "aptos"}
    assert r["resumo"] == "possivel_explicacao"


def test_api_e_laudo(client: TestClient) -> None:
    assert client.get("/verificacoes/resumo").json()
    lista = client.get("/verificacoes", params={"modulo": "repeticao"}).json()
    assert lista["total"] == 6 and lista["itens"][0]["checagens"]
    # chaves inteiras mesmo com alarmes de dígitos (sem seção) na tabela
    for i in client.get("/verificacoes", params={"limite": 500}).json()["itens"]:
        for c in ("cd_municipio", "nr_zona", "nr_secao"):
            assert i[c] is None or type(i[c]) is int, (c, i[c])
    rel = client.get("/relatorio").json()
    assert rel["versao_contrato"] == "1.5"
    assert rel["verificacoes"] and "SHA-512" in rel["integridade"]
