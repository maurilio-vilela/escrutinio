"""Testes do módulo de repetições exatas (T10) contra o gabarito das fixtures."""

from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pytest

from app.etl.carga_raw import carregar_raw
from app.etl.fixtures import escrever_fixtures
from app.etl.modelagem import construir_modelo
from app.stats.repeticoes import _esperado_vizinhanca, calcular_repeticoes


@pytest.fixture(scope="module")
def testes(db_modelado: Path) -> pd.DataFrame:
    con = duckdb.connect(str(db_modelado))
    df = calcular_repeticoes(con, execucao_id="teste")
    con.close()
    return df


def _alvo(manifesto: dict[str, Any], aid: str) -> dict[str, Any]:
    detalhes: dict[str, Any] = next(a for a in manifesto["anomalias"] if a["id"] == aid)["detalhes"]
    return detalhes


@pytest.mark.parametrize("aid", ["A1", "A2"])
def test_repeticoes_plantadas_detectadas(
    testes: pd.DataFrame, manifesto: dict[str, Any], aid: str
) -> None:
    d = _alvo(manifesto, aid)
    linha = testes[
        (testes["nr_turno"] == 1)
        & (testes["nr_votavel"] == d["nr_votavel"])
        & (testes["sg_uf"] == d["sg_uf"])
        & (testes["nr_zona"] == d["nr_zona"])
        & (testes["qt_votos"] == d["qt_votos"])
    ].iloc[0]
    assert linha["anomalia"]
    assert linha["obs"] >= 8
    assert linha["z_brasil"] > 3


def test_a1_no_topo_do_ranking(db_modelado: Path, manifesto: dict[str, Any]) -> None:
    d = _alvo(manifesto, "A1")
    con = duckdb.connect(str(db_modelado), read_only=True)
    topo = con.execute(
        "SELECT nr_votavel, sg_uf, nr_zona, qt_votos FROM res_repeticoes "
        "WHERE anomalia ORDER BY p_combinado LIMIT 1"
    ).fetchone()
    assert topo == (d["nr_votavel"], d["sg_uf"], d["nr_zona"], d["qt_votos"])


def test_alarmes_apenas_em_zonas_plantadas(testes: pd.DataFrame) -> None:
    """A1 (RR-6, cand. 20), A2 (AC-9, cand. 30) e A6 (votos arredondados em Cantá,
    zona RR-4, cand. 10) são as únicas fontes legítimas de repetição."""
    plantadas = {("RR", 6, 20), ("AC", 9, 30), ("RR", 4, 10)}
    alarmes = testes[testes["anomalia"]]
    origem = set(zip(alarmes["sg_uf"], alarmes["nr_zona"], alarmes["nr_votavel"], strict=True))
    assert origem <= plantadas
    assert (alarmes["nr_turno"] == 1).all()


def test_dados_sem_anomalia_nao_geram_alarme(tmp_path: Path) -> None:
    escrever_fixtures(tmp_path, seed=99, escala=0.4)  # escala < 0,5: nada é plantado
    con = duckdb.connect()
    carregar_raw(con, tmp_path, 2026, "sintetico")
    construir_modelo(con)
    t = calcular_repeticoes(con)
    assert len(t) > 500
    assert int(t["anomalia"].sum()) == 0


def test_vizinhanca_com_pseudocontagem() -> None:
    x = np.array([10] * 5 + [11, 12, 9])
    e = _esperado_vizinhanca(x, np.array([10]))
    # vizinhos 5..15 sem o 10: 3 ocorrências + 1 pseudocontagem em 10 posições
    assert e[0] == pytest.approx(0.4)
    vazio = _esperado_vizinhanca(np.array([50, 50, 50]), np.array([50]))
    assert vazio[0] == pytest.approx(0.1)


def test_tabela_gravada(db_modelado: Path) -> None:
    con = duckdb.connect(str(db_modelado), read_only=True)
    cols = {r[0] for r in con.execute("DESCRIBE res_repeticoes").fetchall()}
    assert {
        "id",
        "z_local",
        "q_local",
        "z_vizinhanca",
        "q_vizinhanca",
        "z_brasil",
        "densidade",
        "nm_municipio_principal",
    } <= cols
    assert con.execute("SELECT count(*) FROM res_repeticoes WHERE anomalia").fetchone() != (0,)
