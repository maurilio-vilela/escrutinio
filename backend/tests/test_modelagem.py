"""Testes das camadas core/mart e da reconciliação (T07)."""

from typing import Any

import duckdb

CHAVE = ("sg_uf", "cd_municipio", "nr_zona", "nr_secao")


def _k(d: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(d[c] for c in CHAVE)


def test_chave_composta_unica(con_modelo: duckdb.DuckDBPyConnection) -> None:
    for tabela, extra in (
        ("dim_secao", ""),
        ("fact_secao_turno", ", nr_turno"),
        ("mart_secao_cruzada", ""),
        ("fact_votos", ", nr_turno, nr_votavel"),
        ("mart_finalistas_secao", ", nr_votavel"),
    ):
        dup = con_modelo.execute(
            f"SELECT count(*) FROM (SELECT {', '.join(CHAVE)}{extra}, count(*) c "
            f"FROM {tabela} GROUP BY ALL HAVING c > 1)"
        ).fetchone()
        assert dup == (0,), tabela


def test_zeros_recompostos(con_modelo: duckdb.DuckDBPyConnection) -> None:
    n_sec, n_vot, n_fv, n_zero = con_modelo.execute(
        """SELECT (SELECT count(*) FROM fact_secao_turno WHERE nr_turno = 1),
                  (SELECT count(*) FROM dim_votavel WHERE nr_turno = 1),
                  (SELECT count(*) FROM fact_votos WHERE nr_turno = 1),
                  (SELECT count(*) FROM fact_votos WHERE nr_turno = 1 AND qt_votos = 0)"""
    ).fetchone() or (0, 0, 0, 0)
    assert n_fv == n_sec * n_vot
    assert n_zero > 0


def test_somas_preservadas(con_modelo: duckdb.DuckDBPyConnection) -> None:
    dif = con_modelo.execute(
        """SELECT (SELECT sum(qt_votos) FROM raw_votacao_secao)
                - (SELECT sum(qt_votos) FROM fact_votos)"""
    ).fetchone()
    assert dif == (0,)


def test_finalistas(con_modelo: duckdb.DuckDBPyConnection) -> None:
    rows = con_modelo.execute(
        "SELECT DISTINCT nr_votavel FROM dim_votavel WHERE finalista ORDER BY 1"
    ).fetchall()
    assert rows == [(10,), (20,)]


def test_agregacao_plantada_classificada(
    con_modelo: duckdb.DuckDBPyConnection, manifesto: dict[str, Any]
) -> None:
    a5 = next(a for a in manifesto["anomalias"] if a["id"] == "A5")
    sit = {
        tuple(r[:4]): r[4]
        for r in con_modelo.execute(
            "SELECT sg_uf, cd_municipio, nr_zona, nr_secao, situacao_reconciliacao FROM dim_secao"
        ).fetchall()
    }
    for par in a5["detalhes"]["pares"]:
        assert sit[_k(par["agregada"])] == "ausente_t2"
        assert sit[_k(par["hospede"])] == "hospedeira_agregacao"


def test_salto_zero_visivel_no_mart(
    con_modelo: duckdb.DuckDBPyConnection, manifesto: dict[str, Any]
) -> None:
    a4 = next(a for a in manifesto["anomalias"] if a["id"] == "A4")
    for k in a4["secoes"]:
        r = con_modelo.execute(
            "SELECT qt_comparecimento_t1, qt_comparecimento_t2, situacao_reconciliacao "
            "FROM mart_secao_cruzada WHERE sg_uf=? AND cd_municipio=? AND nr_zona=? "
            "AND nr_secao=?",
            list(_k(k)),
        ).fetchone()
        assert r is not None
        assert r[0] == 0 and r[1] > 0
        assert r[2] == "normal"  # mesmo número de aptos: não é agregação


def test_reconciliacao_gravada(con_modelo: duckdb.DuckDBPyConnection) -> None:
    m = dict(con_modelo.execute("SELECT metrica, valor FROM rel_reconciliacao").fetchall())
    assert m["secoes_soma_votos_diferente_comparecimento"] == 0
    assert m["secoes_detalhe_duplicado"] == 0
    assert m["secoes_t1"] - m["secoes_t2"] == 4  # 4 seções agregadas no 2º turno (A5)
    assert m["finalistas"] == 2


def test_wide_tem_coluna_por_votavel(con_modelo: duckdb.DuckDBPyConnection) -> None:
    cols = {r[0] for r in con_modelo.execute("DESCRIBE mart_votos_wide").fetchall()}
    assert {"v_10", "v_20", "v_95", "v_96"} <= cols
