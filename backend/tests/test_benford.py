"""Testes do módulo de dígitos (T09) contra o gabarito das fixtures."""

from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import pytest

from app.stats.benford import calcular_benford


@pytest.fixture(scope="module")
def res(db_modelado: Path) -> pd.DataFrame:
    con = duckdb.connect(str(db_modelado))
    df = calcular_benford(con, n_min=100, execucao_id="teste")
    con.close()
    return df


def _a6(manifesto: dict[str, Any]) -> dict[str, Any]:
    detalhes: dict[str, Any] = next(a for a in manifesto["anomalias"] if a["id"] == "A6")[
        "detalhes"
    ]
    return detalhes


def test_anomalia_plantada_a6_detectada_no_ultimo_digito(
    res: pd.DataFrame, manifesto: dict[str, Any]
) -> None:
    a6 = _a6(manifesto)
    linha = res[
        (res["nivel"] == "municipio")
        & (res["cd_municipio"] == a6["cd_municipio"])
        & (res["nr_votavel"] == a6["nr_votavel"])
        & (res["teste"] == "ultimo_digito")
        & (res["nr_turno"] == 1)
    ].iloc[0]
    assert linha["anomalia"]
    assert linha["digito_maior_desvio"] in (0, 5)
    assert linha["mad"] > 5 * linha["mad_acaso"]


def _plantados(res: pd.DataFrame, manifesto: dict[str, Any]) -> pd.Series:
    """Grupos afetados por anomalias plantadas (A1 e A6), inclusive a UF."""
    marca = pd.Series(False, index=res.index)
    for a in manifesto["anomalias"]:
        if a["id"] not in ("A1", "A6"):
            continue
        nr = a["detalhes"]["nr_votavel"]
        uf = "RR"
        cods = {s["cd_municipio"] for s in a["secoes"]} or {a["detalhes"].get("cd_municipio")}
        base = (res["nr_votavel"] == nr) & (res["nr_turno"] == 1)
        marca |= base & res["cd_municipio"].isin(cods)
        marca |= base & (res["nivel"] == "uf") & (res["sg_uf"] == uf)
    return marca


def test_sem_falsos_positivos_fora_do_plantado(
    res: pd.DataFrame, manifesto: dict[str, Any]
) -> None:
    falsos = res[res["anomalia"] & ~_plantados(res, manifesto)]
    testados = res[(res["teste"] == "ultimo_digito") & (res["aplicabilidade"] == "adequada")]
    assert len(testados) > 50
    assert len(falsos) <= max(1, 0.01 * len(testados)), falsos[["nm_municipio", "nr_votavel"]]


def test_a1_repeticao_tambem_distorce_ultimo_digito(
    res: pd.DataFrame, manifesto: dict[str, Any]
) -> None:
    a1 = next(a for a in manifesto["anomalias"] if a["id"] == "A1")
    cod = a1["secoes"][0]["cd_municipio"]
    linha = res[
        (res["cd_municipio"] == cod)
        & (res["nr_votavel"] == 20)
        & (res["teste"] == "ultimo_digito")
        & (res["nr_turno"] == 1)
    ].iloc[0]
    assert linha["anomalia"]
    assert linha["digito_maior_desvio"] == 4  # 114 votos


def test_curva_benford_teorica_continua_calculada(res: pd.DataFrame) -> None:
    d2 = res[(res["teste"] == "2bl") & res["amostra_suficiente"]]
    assert d2["p_value"].notna().all()
    assert d2["mad"].notna().all()
    assert len(d2.iloc[0]["freq_esp"]) == 10


def test_amostra_insuficiente_sem_p_value(res: pd.DataFrame) -> None:
    peq = res[res["n_obs"] < 100]
    assert len(peq) > 0
    assert (peq["aplicabilidade"] == "amostra_insuficiente").all()
    assert peq["p_value"].isna().all()
    assert not peq["anomalia"].any()


def test_primeiro_e_segundo_digito_sao_informativos(res: pd.DataFrame) -> None:
    assert not res[res["teste"].isin(["1bl", "2bl"])]["anomalia"].any()
    d2 = res[(res["teste"] == "2bl") & res["amostra_suficiente"]]
    assert (d2["aplicabilidade"] == "informativa").all()
    d1 = res[res["teste"] == "1bl"]
    assert (d1.loc[d1["amostra_suficiente"], "aplicabilidade"] == "limitada").mean() > 0.5


def test_tabela_gravada(db_modelado: Path) -> None:
    con = duckdb.connect(str(db_modelado), read_only=True)
    r = con.execute(
        "SELECT count(DISTINCT teste), count(*) FILTER (WHERE nivel = 'uf' AND cd_municipio "
        "IS NULL), max(len(freq_obs)) FROM res_benford"
    ).fetchone()
    assert r == (3, r[1], 10) and r is not None and r[1] > 0
