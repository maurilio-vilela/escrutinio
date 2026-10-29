"""Testes do módulo de deltas entre turnos (T11) contra o gabarito das fixtures."""

from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pytest

from app.stats.deltas import ajustar_nulo, calcular_deltas, p_nulo

CHAVE = ["sg_uf", "cd_municipio", "nr_zona", "nr_secao"]


@pytest.fixture(scope="module")
def res(db_modelado: Path) -> pd.DataFrame:
    con = duckdb.connect(str(db_modelado))
    df = calcular_deltas(con, execucao_id="teste")
    con.close()
    return df


def _chaves(manifesto: dict[str, Any], aid: str) -> set[tuple[Any, ...]]:
    a = next(a for a in manifesto["anomalias"] if a["id"] == aid)
    return {tuple(k[c] for c in CHAVE) for k in a["secoes"]}


def _anomalas(res: pd.DataFrame, tipo: str) -> set[tuple[Any, ...]]:
    sel = res[res["anomalia"] & (res["tipo"] == tipo)]
    return set(sel[CHAVE].itertuples(index=False, name=None))


def test_a3_abstencao_detectada(res: pd.DataFrame, manifesto: dict[str, Any]) -> None:
    assert _chaves(manifesto, "A3") <= _anomalas(res, "delta_extremo")


def test_a4_salto_zero_detectado(res: pd.DataFrame, manifesto: dict[str, Any]) -> None:
    assert _chaves(manifesto, "A4") == _anomalas(res, "salto_zero")


def test_sem_falsos_positivos(res: pd.DataFrame, manifesto: dict[str, Any]) -> None:
    esperadas = _chaves(manifesto, "A3") | _chaves(manifesto, "A4")
    todas = set(res[res["anomalia"]][CHAVE].itertuples(index=False, name=None))
    assert todas == esperadas


def test_agregacoes_fora_dos_deltas(
    res: pd.DataFrame, manifesto: dict[str, Any], db_modelado: Path
) -> None:
    a5 = _chaves(manifesto, "A5")
    assert not (set(res[CHAVE].itertuples(index=False, name=None)) & a5)
    con = duckdb.connect(str(db_modelado), read_only=True)
    agreg = set(con.execute(f"SELECT {', '.join(CHAVE)} FROM res_agregacoes").fetchall())
    assert agreg == a5


def test_grupo_de_referencia_local(res: pd.DataFrame) -> None:
    ext = res[res["tipo"] == "delta_extremo"]
    assert set(ext["grupo_referencia"]) <= {"zona", "municipio", "uf"}
    assert (ext["n_grupo"] >= 30).all()


def test_nulo_empirico_recupera_t() -> None:
    rng = np.random.default_rng(3)
    z = rng.standard_t(8, size=50_000)
    nulo = ajustar_nulo("m", z)
    assert nulo.gl == pytest.approx(8, rel=0.25)
    # sob o nulo, p-values aproximadamente uniformes
    p = p_nulo(z, nulo)
    assert np.mean(p < 0.01) == pytest.approx(0.01, abs=0.003)


def test_tabela_do_nulo_gravada(db_modelado: Path) -> None:
    con = duckdb.connect(str(db_modelado), read_only=True)
    metricas = {r[0] for r in con.execute("SELECT metrica FROM res_deltas_nulo").fetchall()}
    assert {"taxa_abstencao", "taxa_brancos_nulos", "share_10", "share_20"} == metricas


def test_nulo_independe_da_ordem_das_linhas() -> None:
    """Regressão: a mesma base em outra ordem deve gerar o mesmo nulo (e os mesmos alarmes)."""
    rng = np.random.default_rng(5)
    z = rng.standard_t(10, size=150_000)  # acima do tamanho da amostra
    a = ajustar_nulo("m", z)
    b = ajustar_nulo("m", rng.permutation(z))
    assert (a.gl, a.loc, a.escala) == (b.gl, b.loc, b.escala)


def test_amostra_sistematica_aproxima_ajuste_completo() -> None:
    from scipy import stats

    z = np.random.default_rng(9).standard_t(9, size=400_000)
    completo = stats.t.fit(z)
    nulo = ajustar_nulo("m", z)
    assert nulo.gl == pytest.approx(completo[0], rel=0.05)
    assert nulo.escala == pytest.approx(completo[2], rel=0.01)
