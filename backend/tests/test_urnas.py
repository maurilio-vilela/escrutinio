"""Boletim de Urna: horário, biometria, extremos e agregação (T33)."""

import shutil
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.stats.urnas import ParametrosUrnas, _efeito_local, calcular_urnas


@pytest.fixture(scope="module")
def con_urnas(db_modelado: Path, tmp_path_factory: pytest.TempPathFactory) -> Any:
    from app.core.config import Settings
    from app.stats.runner import executar

    caminho = tmp_path_factory.mktemp("urnas") / "u.duckdb"
    shutil.copy(db_modelado, caminho)
    con = duckdb.connect(str(caminho))
    executar(con, Settings())
    return con


def test_fuso_deduzido_da_abertura(con_urnas: duckdb.DuckDBPyConnection) -> None:
    fusos = dict(
        con_urnas.execute("SELECT sg_uf, max(fuso_h) FROM dim_fuso_municipio GROUP BY 1").fetchall()
    )
    assert fusos == {"RR": 1, "AC": 2}
    # todo encerramento convertido fica perto das 17h oficiais
    (antes,) = con_urnas.execute(
        "SELECT count(*) FROM fact_bu_secao WHERE min_apos_17 < -5"
    ).fetchall()[0]
    assert antes == 0


def test_bu_confere_com_a_base(con_urnas: duckdb.DuckDBPyConnection) -> None:
    n, fora, diverge = con_urnas.execute(
        "SELECT count(*), count(*) FILTER (WHERE NOT na_base), "
        "count(*) FILTER (WHERE NOT comparecimento_confere) FROM fact_bu_secao"
    ).fetchall()[0]
    assert n > 0 and fora == 0 and diverge == 0


def test_gabarito_a8_biometria(
    con_urnas: duckdb.DuckDBPyConnection, manifesto: dict[str, Any]
) -> None:
    a8 = next(a for a in manifesto["anomalias"] if a["id"] == "A8")
    esperadas = {(s["sg_uf"], s["nr_zona"], s["nr_secao"]) for s in a8["secoes"]}
    achadas = set(
        con_urnas.execute("SELECT sg_uf, nr_zona, nr_secao FROM res_biometria_secoes").fetchall()
    )
    assert achadas == esperadas


def test_encerramento_sem_efeito_plantado(con_urnas: duckdb.DuckDBPyConnection) -> None:
    """As fixtures atrasam seções sem mexer no voto: a mudança do 1º para o 2º
    turno na zona não pode ser detectável."""
    rows = con_urnas.execute(
        "SELECT metrica, ic_inf, ic_sup FROM res_urnas_efeito "
        "WHERE componente = 'mudanca_1t_2t' AND metrica LIKE 'share_%'"
    ).fetchall()
    assert rows and all(lo <= 0 <= hi for _, lo, hi in rows)


def test_efeito_local_detecta_efeito_injetado() -> None:
    rng = np.random.default_rng(3)
    n = 4000
    df = pd.DataFrame(
        {
            "sg_uf": "XX",
            "nr_zona": rng.integers(1, 40, n),
            "cd_municipio": 1,
            "v": rng.normal(0, 0.02, n),
        }
    )
    tardia = pd.Series(rng.random(n) < 0.1)
    df.loc[tardia.to_numpy(), "v"] += 0.01  # +1 ponto nas tardias
    r = _efeito_local(df, "v", tardia, controles_min=10)
    assert r["ic_inf"] is not None and r["ic_inf"] > 0.004
    assert abs(float(r["estimativa"] or 0) - 0.01) < 0.004


def test_agregacao_oficial_bate_com_a5(con_urnas: duckdb.DuckDBPyConnection) -> None:
    ag = con_urnas.execute("SELECT * FROM res_agregacao_oficial").df().iloc[0]
    assert ag["agregadas_2t"] == 4 and ag["agregadas_com_situacao_especial"] == 4


def test_sem_bu_nao_quebra(tmp_path: Path) -> None:
    con = duckdb.connect(str(tmp_path / "v.duckdb"))
    assert calcular_urnas(con, ParametrosUrnas(), "x") == {}


def test_api_e_relatorio(client: TestClient) -> None:
    r = client.get("/urnas/resumo").json()
    assert r["disponivel"] and r["biometria_n_anomalias"] == 5
    assert client.get("/urnas/biometria/secoes").json()["total"] == 5
    rel = client.get("/relatorio").json()
    assert rel["versao_contrato"] == "1.4"
    assert rel["urnas"]["biometria_secoes_fora_do_padrao"] == 5
