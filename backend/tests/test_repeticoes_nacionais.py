"""Repetições nacionais (T26): calibração, poder e gabarito das fixtures."""

from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.stats.repeticoes_nacionais import (
    ParametrosRepeticoesNacionais,
    avaliar_histogramas,
    calcular_repeticoes_nacionais,
)


def _histograma(rng: np.random.Generator, n_secoes: int = 400_000) -> np.ndarray:
    votos = rng.negative_binomial(20, 20 / (20 + 120), size=n_secoes)
    return np.bincount(votos)


def test_sem_pico_nao_gera_alarme() -> None:
    rng = np.random.default_rng(1)
    hists = {(t, nr): _histograma(rng) for t in (1, 2) for nr in (10, 20, 30)}
    df = avaliar_histogramas(hists, ParametrosRepeticoesNacionais())
    assert df["testado"].sum() > 1000
    assert not df["anomalia"].any()
    p = df.loc[df["testado"], "p_value"]
    assert 0.002 < (p < 0.01).mean() < 0.03  # calibrado: ~1%


def test_pico_injetado_e_detectado() -> None:
    rng = np.random.default_rng(2)
    h = _histograma(rng)
    pico = 150
    h[pico] += int(0.15 * h[pico])
    df = avaliar_histogramas({(2, 10): h}, ParametrosRepeticoesNacionais())
    alarmes = df[df["anomalia"]]
    assert list(alarmes["qt_votos"]) == [pico]


@pytest.fixture(scope="module")
def con_nacional(db_modelado: Path, tmp_path_factory: pytest.TempPathFactory) -> Any:
    import shutil

    caminho = tmp_path_factory.mktemp("rn") / "rn.duckdb"
    shutil.copy(db_modelado, caminho)
    con = duckdb.connect(str(caminho))
    calcular_repeticoes_nacionais(con, ParametrosRepeticoesNacionais(), "teste")
    return con


def test_gabarito_a7_e_sem_falsos_positivos(
    con_nacional: duckdb.DuckDBPyConnection, manifesto: dict[str, Any]
) -> None:
    a7 = next(a for a in manifesto["anomalias"] if a["id"] == "A7")["detalhes"]
    alarmes = con_nacional.execute(
        "SELECT nr_turno, nr_votavel, qt_votos, n_zonas FROM res_repeticoes_nacionais "
        "WHERE anomalia"
    ).fetchall()
    assert len(alarmes) == 1
    t, nr, v, zonas = alarmes[0]
    assert (t, nr, v) == (2, a7["nr_votavel"], a7["qt_votos"])
    assert zonas >= 10


def test_api_repeticoes_nacionais(client: TestClient, manifesto: dict[str, Any]) -> None:
    a7 = next(a for a in manifesto["anomalias"] if a["id"] == "A7")["detalhes"]
    r = client.get("/repeticoes-nacionais", params={"apenas_anomalias": True}).json()
    assert r["total"] == 1 and r["itens"][0]["qt_votos"] == a7["qt_votos"]
    h = client.get(
        "/repeticoes-nacionais/histograma", params={"turno": 2, "candidato": a7["nr_votavel"]}
    ).json()
    assert [x["qt_votos"] for x in h] == list(range(len(h)))
    s = client.get(
        "/repeticoes-nacionais/secoes",
        params={"turno": 2, "candidato": a7["nr_votavel"], "valor": a7["qt_votos"], "limite": 500},
    ).json()
    assert s["total"] == r["itens"][0]["secoes"]
    rel = client.get("/relatorio").json()
    assert rel["repeticoes_nacionais"]["anomalias"] == 1
