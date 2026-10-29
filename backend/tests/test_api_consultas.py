"""Testes das rotas de consulta (T14) sobre o banco das fixtures."""

import time
from typing import Any

from fastapi.testclient import TestClient


def _get(client: TestClient, url: str, **params: Any) -> Any:
    r = client.get(url, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_filtros(client: TestClient) -> None:
    cands = _get(client, "/filtros/candidatos", turno=2)
    assert {c["nr_votavel"] for c in cands if c["tipo"] == "candidato"} == {10, 20}
    ufs = _get(client, "/filtros/ufs")
    assert [u["sg_uf"] for u in ufs] == ["AC", "RR"]
    assert sum(u["n_secoes"] for u in ufs) == 6270
    muns = _get(client, "/filtros/municipios", uf="RR")
    assert len(muns) == 15
    zonas = _get(client, "/filtros/zonas", uf="RR")
    assert any(z["nr_zona"] == 6 and z["municipio_principal"] == "MUCAJAÍ" for z in zonas)


def test_benford_filtros_e_curva(client: TestClient) -> None:
    pag = _get(client, "/benford", apenas_anomalias=True)
    assert pag["total"] == 2
    assert {i["nm_municipio"] for i in pag["itens"]} == {"CANTÁ", "MUCAJAÍ"}
    curva = _get(client, "/benford", teste="2bl", nivel="uf", uf="AC", turno=1, candidato=10)
    item = curva["itens"][0]
    assert item["digitos"] == list(range(10))
    assert len(item["freq_obs"]) == len(item["freq_esp"]) == 10
    d1 = _get(client, "/benford", teste="1bl", limite=1)["itens"][0]
    assert d1["digitos"] == list(range(1, 10))


def test_repeticoes_e_detalhe(client: TestClient) -> None:
    pag = _get(client, "/repeticoes")
    assert pag["total"] == 6
    topo = pag["itens"][0]
    assert (topo["sg_uf"], topo["nr_zona"], topo["qt_votos"]) == ("RR", 6, 114)
    det = _get(client, f"/repeticoes/{topo['id']}")
    assert len(det["secoes"]) == topo["obs"]
    assert all(s["qt_votos"] == 114 for s in det["secoes"])
    assert client.get("/repeticoes/1-20-RR-6-999").status_code == 404
    assert client.get("/repeticoes/xyz").status_code == 422


def test_deltas_e_metricas(client: TestClient) -> None:
    pag = _get(client, "/deltas")
    assert pag["total"] == 8
    assert pag["itens"][0]["tipo"] == "salto_zero"
    abst = _get(client, "/deltas", metrica="taxa_abstencao")
    assert abst["total"] == 6
    assert all(i["nm_municipio"] == "FEIJÓ" for i in abst["itens"])
    metricas = {m["metrica"]: m for m in _get(client, "/deltas/metricas")}
    assert metricas["taxa_abstencao"]["unidade"] == "%"
    assert metricas["share_10"]["descricao"].startswith("Percentual dos votos válidos")
    assert _get(client, "/agregacoes")["total"] == 8


def test_paginacao_por_cursor(client: TestClient) -> None:
    p1 = _get(client, "/deltas", apenas_anomalias=False, limite=10)
    assert p1["total"] > 10 and p1["proximo_cursor"]
    p2 = _get(client, "/deltas", apenas_anomalias=False, limite=10, cursor=p1["proximo_cursor"])
    chaves = lambda p: {(i["nr_secao"], i["metrica"], i["cd_municipio"]) for i in p["itens"]}  # noqa: E731
    assert not chaves(p1) & chaves(p2)
    assert client.get("/deltas", params={"cursor": "%%%"}).status_code == 400


def test_validacao_de_parametros(client: TestClient) -> None:
    assert client.get("/deltas", params={"uf": "sp"}).status_code == 422
    assert client.get("/deltas", params={"limite": 1000}).status_code == 422
    assert client.get("/benford", params={"teste": "3bl"}).status_code == 422
    assert client.get("/deltas", params={"metrica": "x; DROP"}).status_code == 422


def test_ficha_secao(client: TestClient) -> None:
    pag = _get(client, "/repeticoes", limite=1)
    det = _get(client, f"/repeticoes/{pag['itens'][0]['id']}")
    s = det["secoes"][0]
    ficha = _get(client, f"/secoes/{s['sg_uf']}/{s['cd_municipio']}/{s['nr_zona']}/{s['nr_secao']}")
    assert len(ficha["turnos"]) == 2
    assert any(r["qt_votos"] == 114 and r["anomalia"] for r in ficha["repeticoes"])
    assert any(v["nr_votavel"] == 20 and v["qt_votos"] == 114 for v in ficha["votos"])
    assert client.get("/secoes/RR/1/1/99999").status_code == 404


def test_mapa(client: TestClient) -> None:
    ufs = {u["sg_uf"]: u for u in _get(client, "/mapa/ufs")}
    assert ufs["RR"]["anomalias_repeticoes"] == 5
    assert ufs["AC"]["anomalias_deltas"] == 6
    muns = _get(client, "/mapa/municipios", apenas_com_anomalia=True)
    nomes = {m["nm_municipio"] for m in muns}
    assert {"FEIJÓ", "MUCAJAÍ", "CANTÁ", "RORAINÓPOLIS"} <= nomes


def test_relatorio(client: TestClient) -> None:
    rel = _get(client, "/relatorio", nivel="uf", uf="RR", top=5)
    assert rel["escopo"]["descricao"] == "UF RR"
    assert "SINTÉTICOS" in rel["ressalvas"][0]
    assert client.get("/relatorio", params={"nivel": "uf"}).status_code == 422


def test_desempenho(client: TestClient) -> None:
    for url in ("/repeticoes", "/deltas", "/benford", "/mapa/municipios", "/relatorio"):
        t = time.perf_counter()
        assert client.get(url).status_code == 200
        assert time.perf_counter() - t < 0.5, url
