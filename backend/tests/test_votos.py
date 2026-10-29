"""Partidos, votos por região e comparativo por seção (T26)."""

from pathlib import Path

import duckdb
from fastapi.testclient import TestClient

from app.etl.carga_raw import carregar_raw
from app.etl.fixtures import PARTIDOS, escrever_fixtures
from app.etl.layout import nome_zip_candidatos
from app.etl.modelagem import construir_modelo


def test_dim_votavel_tem_partido(con_modelo: duckdb.DuckDBPyConnection) -> None:
    rows = con_modelo.execute(
        "SELECT nr_votavel, sg_partido, nm_partido FROM dim_votavel WHERE tipo = 'candidato'"
    ).fetchall()
    assert rows
    for nr, sg, nm in rows:
        assert (sg, nm) == PARTIDOS[nr]
    (sem,) = con_modelo.execute(
        "SELECT count(*) FROM dim_votavel WHERE tipo <> 'candidato' AND sg_partido IS NOT NULL"
    ).fetchone() or (0,)
    assert sem == 0


def test_candidaturas_sao_opcionais(tmp_path: Path) -> None:
    origem = tmp_path / "f"
    escrever_fixtures(origem, seed=7, escala=0.2)
    (origem / nome_zip_candidatos(2026)).unlink()
    con = duckdb.connect(str(tmp_path / "db.duckdb"))
    carregar_raw(con, origem, 2026, "sintetico")
    construir_modelo(con)
    (n,) = con.execute("SELECT count(*) FROM dim_votavel WHERE sg_partido IS NULL").fetchone() or (
        0,
    )
    (total,) = con.execute("SELECT count(*) FROM dim_votavel").fetchone() or (0,)
    assert n == total > 0


def test_comparativo_bate_com_fact_votos(con_modelo: duckdb.DuckDBPyConnection) -> None:
    for nr in (10, 20):
        esperado = con_modelo.execute(
            f"""SELECT sum(qt_votos) FILTER (WHERE nr_turno = 1),
                       sum(qt_votos) FILTER (WHERE nr_turno = 2)
                FROM fact_votos WHERE nr_votavel = {nr}"""
        ).fetchone()
        obtido = con_modelo.execute(
            f"SELECT sum(votos_{nr}_t1), sum(votos_{nr}_t2) FROM mart_comparativo_secao"
        ).fetchone()
        assert obtido == esperado
    (errado,) = con_modelo.execute(
        "SELECT count(*) FROM mart_comparativo_secao "
        "WHERE delta_10 <> votos_10_t2 - votos_10_t1 "
        "OR delta_comparecimento <> qt_comparecimento_t2 - qt_comparecimento_t1"
    ).fetchone() or (1,)
    assert errado == 0


def test_votos_por_regiao(client: TestClient) -> None:
    ufs = client.get("/votos/regioes").json()
    assert {u["sg_uf"] for u in ufs}
    for u in ufs:
        soma_t1 = sum(c["votos_t1"] or 0 for c in u["candidatos"])
        assert soma_t1 == u["validos_t1"]
        assert {c["nr_votavel"] for c in u["candidatos"] if c["votos_t2"] is not None} == {10, 20}
        ordem = sorted(u["candidatos"], key=lambda c: -(c["votos_t1"] or 0))
        assert u["vencedor_t1"] == ordem[0]["nr_votavel"]
        assert abs(u["margem_t1"] - (ordem[0]["share_t1"] - ordem[1]["share_t1"])) < 1e-9
    uf = ufs[0]["sg_uf"]
    muns = client.get("/votos/regioes", params={"uf": uf}).json()
    assert muns and all(m["sg_uf"] == uf and m["cd_municipio"] for m in muns)
    assert sum(m["validos_t1"] for m in muns) == ufs[0]["validos_t1"]


def test_comparativo_secoes_ordenacao_e_resumo(client: TestClient) -> None:
    r = client.get("/comparativo/secoes", params={"ordenar": "10", "limite": 20}).json()
    deltas = [
        abs(next(f for f in i["candidatos"] if f["nr_votavel"] == 10)["delta"] or 0)
        for i in r["itens"]
    ]
    assert deltas == sorted(deltas, reverse=True)
    r = client.get(
        "/comparativo/secoes", params={"ordenar": "comparecimento", "direcao": "asc"}
    ).json()
    valores = [
        i["delta_comparecimento"] for i in r["itens"] if i["delta_comparecimento"] is not None
    ]
    assert valores == sorted(valores)
    assert client.get("/comparativo/secoes", params={"ordenar": "99"}).status_code == 422

    resumo = client.get("/comparativo/resumo").json()
    assert resumo["n_secoes"] == r["total"]
    assert resumo["n_secoes_comparaveis"] <= resumo["n_secoes"]
    assert {f["nr_votavel"] for f in resumo["candidatos"] if f["finalista"]} == {10, 20}
    assert len(resumo["candidatos"]) == 6


def test_comparativo_csv(client: TestClient) -> None:
    uf = client.get("/votos/regioes").json()[0]["sg_uf"]
    r = client.get("/comparativo/secoes.csv", params={"uf": uf})
    assert r.status_code == 200
    assert r.content.startswith(b"\xef\xbb\xbf")
    linhas = r.content.decode("utf-8-sig").strip().splitlines()
    assert linhas[0].startswith("UF;")
    assert "PFA" in linhas[0] and "diferença" in linhas[0]
    total = client.get("/comparativo/secoes", params={"uf": uf, "limite": 1}).json()["total"]
    assert len(linhas) - 1 == total


def test_comparativo_todos_os_candidatos(con_modelo: duckdb.DuckDBPyConnection) -> None:
    # não finalista: 0 no 2º turno e delta = -votos do 1º nas seções dos dois turnos
    (errado,) = con_modelo.execute(
        "SELECT count(*) FROM mart_comparativo_secao WHERE qt_comparecimento_t2 IS NOT NULL "
        "AND qt_comparecimento_t1 IS NOT NULL AND (votos_30_t2 <> 0 OR delta_30 <> -votos_30_t1)"
    ).fetchone() or (1,)
    assert errado == 0


def test_balanco_das_fontes_fecha(con_modelo: duckdb.DuckDBPyConnection) -> None:
    (n, residuo) = con_modelo.execute(
        "SELECT count(*), sum(abs(residuo_balanco)) FROM mart_comparativo_secao "
        "WHERE qt_comparecimento_t1 IS NOT NULL AND qt_comparecimento_t2 IS NOT NULL"
    ).fetchone() or (0, 1)
    assert n > 0 and residuo == 0


def test_origem_dos_votos(client: TestClient) -> None:
    r = client.get("/comparativo/origem-votos").json()
    soma_fontes = sum(f["votos"] for f in r["fontes"])
    assert soma_fontes == r["ganho_conjunto_finalistas"]
    assert r["estimativa_disponivel"]
    por_fonte: dict[str, float] = {}
    for f in r["finalistas"]:
        for t in f["transferencias"]:
            por_fonte[t["fonte"]] = por_fonte.get(t["fonte"], 0) + t["pct_para_candidato"]
    # as taxas dos finalistas somam 100% por fonte (identidade do balanço)
    assert all(abs(v - 100) < 0.2 for v in por_fonte.values())
    limitadas: dict[str, float] = {}
    for f in r["finalistas"]:
        for t in f["transferencias"]:
            assert 0 <= t["pct_limitada_0_100"] <= 100
            limitadas[t["fonte"]] = limitadas.get(t["fonte"], 0) + t["pct_limitada_0_100"]
    assert all(abs(v - 100) < 0.2 for v in limitadas.values())
    pequeno = client.get(
        "/comparativo/origem-votos", params={"uf": "AC", "municipio": 999999}
    ).json()
    assert not pequeno["estimativa_disponivel"]


def test_relatorio_traz_comparativo(client: TestClient) -> None:
    r = client.get("/relatorio").json()
    assert r["versao_contrato"] == "1.5"
    assert r["comparativo_turnos"]["finalistas"]


def test_relatorio_bate_com_totais_oficiais(
    client: TestClient, con_modelo: duckdb.DuckDBPyConnection
) -> None:
    """Todas as seções entram: as somas batem exatamente com os totais por votável."""
    oficiais = {
        (t, nr): v
        for t, nr, v in con_modelo.execute(
            "SELECT nr_turno, nr_votavel, qt_votos_total FROM dim_votavel"
        ).fetchall()
    }
    resumo = client.get("/comparativo/resumo").json()
    (n_secoes,) = con_modelo.execute("SELECT count(*) FROM dim_secao").fetchone() or (0,)
    assert resumo["n_secoes"] == n_secoes
    for c in resumo["candidatos"]:
        assert c["votos_t1"] == oficiais[(1, c["nr_votavel"])]
        assert (c["votos_t2"] or 0) == oficiais.get((2, c["nr_votavel"]), 0)
        assert c["delta"] == (c["votos_t2"] or 0) - c["votos_t1"]
    assert resumo["brancos"]["t1"] == oficiais[(1, 95)]
    assert resumo["nulos"]["t2"] == oficiais[(2, 96)]
    origem = client.get("/comparativo/origem-votos").json()
    assert origem["secoes_no_escopo"] == n_secoes
    ganho = sum(oficiais[(2, nr)] - oficiais[(1, nr)] for nr in (10, 20))
    assert origem["ganho_conjunto_finalistas"] == ganho
    assert sum(f["votos"] for f in origem["fontes"]) == ganho


def test_variacao_finalistas(client: TestClient) -> None:
    v = client.get("/votos/variacao-finalistas").json()
    assert v["nivel"] == "uf" and v["n_regioes"] == len(v["regioes"])
    regioes = client.get("/votos/regioes").json()
    for f in v["finalistas"]:
        nr = f["nr_votavel"]
        deltas = [
            next(c for c in r["candidatos"] if c["nr_votavel"] == nr)["delta_votos"]
            for r in regioes
        ]
        assert f["regioes_cresceu_votos"] == sum(d > 0 for d in deltas)
        assert f["regioes_caiu_votos"] == len(f["caiu_votos_em"]) == sum(d < 0 for d in deltas)
        assert f["delta_votos"] == f["votos_t2"] - f["votos_t1"]
    assert sum(f["regioes_maior_ganho_votos"] for f in v["finalistas"]) <= v["n_regioes"]
    uf = regioes[0]["sg_uf"]
    m = client.get("/votos/variacao-finalistas", params={"uf": uf}).json()
    assert m["nivel"] == "municipio" and all(r["cd_municipio"] for r in m["regioes"])


def test_comparativo_ordem_das_secoes_nos_dois_sentidos(client: TestClient) -> None:
    def chaves(direcao: str) -> list[tuple[str, int, int, int]]:
        r = client.get(
            "/comparativo/secoes", params={"ordenar": "secao", "direcao": direcao, "limite": 5}
        ).json()
        return [(i["sg_uf"], i["cd_municipio"], i["nr_zona"], i["nr_secao"]) for i in r["itens"]]

    asc, desc = chaves("asc"), chaves("desc")
    assert asc == sorted(asc) and desc == sorted(desc, reverse=True) and asc[0] != desc[0]
