"""Testes dos jobs de processamento (T15): pipeline real em subprocesso."""

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.jobs import etapas
from app.main import create_app


@pytest.fixture()
def client_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """API servindo a base de fixtures, como `make api-fixtures`."""
    monkeypatch.setenv("ELEICOES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(
        "ELEICOES_DUCKDB_PATH", str(tmp_path / "fixtures" / "2026" / "eleicoes2026_fixtures.duckdb")
    )
    get_settings.cache_clear()
    yield TestClient(create_app())
    get_settings.cache_clear()


def test_job_de_fixtures_nao_toca_a_base_servida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Servindo dados reais, um job de fixtures grava só na base de fixtures."""
    import duckdb

    servida = tmp_path / "real.duckdb"
    con = duckdb.connect(str(servida))
    con.execute("CREATE TABLE marcador AS SELECT 'tse' AS fonte")
    con.close()
    monkeypatch.setenv("ELEICOES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ELEICOES_DUCKDB_PATH", str(servida))
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())
        r = client.post("/jobs", json={"tipo": "pipeline", "origem": "fixtures"})
        assert _esperar(client, r.json()["id"])["status"] == "concluido"
        con = duckdb.connect(str(servida), read_only=True)
        assert con.execute("SELECT fonte FROM marcador").fetchone() == ("tse",)
        con.close()
        assert get_settings().fixtures_duckdb_path.exists()
    finally:
        get_settings.cache_clear()


def test_jobs_exigem_token_quando_configurado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ELEICOES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ELEICOES_ADMIN_TOKEN", "token-de-teste")
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())
        corpo = {"tipo": "etl", "origem": "fixtures"}
        assert client.post("/jobs", json=corpo).status_code == 403
        assert client.post("/jobs", json=corpo, headers={"x-admin-token": "x"}).status_code == 403
        r = client.post("/jobs", json=corpo, headers={"x-admin-token": "token-de-teste"})
        assert r.status_code == 202
        _esperar(client, r.json()["id"])
    finally:
        get_settings.cache_clear()


def test_host_desconhecido_recusado(client_tmp: TestClient) -> None:
    """DNS rebinding: um host de fora da lista não chega a nenhuma rota."""
    r = client_tmp.post(
        "/jobs", json={"tipo": "etl", "origem": "fixtures"}, headers={"host": "evil.example:8000"}
    )
    assert r.status_code == 400


def _esperar(client: TestClient, job_id: str, limite_s: float = 120) -> dict[str, object]:
    fim = time.monotonic() + limite_s
    while time.monotonic() < fim:
        j: dict[str, object] = client.get(f"/jobs/{job_id}").json()
        if j["status"] in ("concluido", "erro"):
            return j
        time.sleep(0.5)
    raise AssertionError("job não terminou a tempo")


def test_pipeline_fixtures_ponta_a_ponta(client_tmp: TestClient) -> None:
    assert client_tmp.get("/repeticoes").status_code == 503  # ainda sem banco
    r = client_tmp.post("/jobs", json={"tipo": "pipeline", "origem": "fixtures"})
    assert r.status_code == 202
    job_id = r.json()["id"]
    # um segundo job enquanto o primeiro roda é recusado
    segundo = client_tmp.post("/jobs", json={"tipo": "stats", "origem": "fixtures"})
    assert segundo.status_code == 409
    job = _esperar(client_tmp, job_id)
    assert job["status"] == "concluido", job["log"]
    assert any("Execução sintetico-" in str(linha) for linha in job["log"])  # type: ignore[attr-defined]
    rep = client_tmp.get("/repeticoes").json()
    assert rep["itens"][0]["qt_votos"] == 114
    assert client_tmp.get("/meta").json()["fonte_dados"] == "sintetico"
    assert client_tmp.get("/jobs").json()[0]["id"] == job_id


def test_job_com_erro_e_registrado(client_tmp: TestClient) -> None:
    # ETL de fixtures sem fixtures geradas: a etapa falha
    r = client_tmp.post("/jobs", json={"tipo": "etl", "origem": "fixtures"})
    job = _esperar(client_tmp, r.json()["id"])
    assert job["status"] == "erro"
    assert "etl" in str(job["erro"])
    assert any("FileNotFoundError" in str(linha) for linha in job["log"])  # type: ignore[attr-defined]


def test_validacoes(client_tmp: TestClient, tmp_path: Path) -> None:
    assert (
        client_tmp.post("/jobs", json={"tipo": "download", "origem": "fixtures"}).status_code == 422
    )
    assert client_tmp.post("/jobs", json={"tipo": "apagar"}).status_code == 422
    assert client_tmp.get("/jobs/nao-existe").status_code == 404
    cmds = etapas("pipeline", "tse", tmp_path / "x.duckdb")
    assert [n for n, _ in cmds] == ["download", "etl", "stats"]
    assert all(str(tmp_path / "x.duckdb") in c for n, c in cmds if n != "download")
