from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import __version__
from app.core.config import get_settings
from app.main import create_app


@pytest.fixture()
def client_sem_banco(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("ELEICOES_DUCKDB_PATH", str(tmp_path / "nao_existe.duckdb"))
    get_settings.cache_clear()
    yield TestClient(create_app())
    get_settings.cache_clear()


def test_health(client_sem_banco: TestClient) -> None:
    resp = client_sem_banco.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "versao": __version__}


def test_meta_sem_banco(client_sem_banco: TestClient) -> None:
    body = client_sem_banco.get("/meta").json()
    assert body["banco_disponivel"] is False
    assert "não constituem" in body["ressalva"]
    assert body["ultima_execucao"] is None


def test_meta_com_banco_completo(client: TestClient) -> None:
    body = client.get("/meta").json()
    assert body["banco_disponivel"] is True
    assert body["fonte_dados"] == "sintetico"
    assert body["secoes"] == 6270
    assert body["ultima_execucao"]["anomalias"]["repeticoes"] > 0
    assert body["reconciliacao"]["finalistas"] == 2


def test_banco_ocupado_responde_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Um processo escritor (job de ETL) bloqueia o arquivo: a API responde 503."""
    import subprocess
    import sys

    import duckdb
    from fastapi import HTTPException

    from app.api.deps import get_con

    db = tmp_path / "ocupado.duckdb"
    duckdb.connect(str(db)).close()
    escritor = subprocess.Popen(
        [
            sys.executable,
            "-c",
            f"import duckdb, time; c = duckdb.connect({str(db)!r}); print('ok', flush=True); "
            "time.sleep(30)",
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert escritor.stdout is not None and escritor.stdout.readline().strip() == "ok"
        monkeypatch.setenv("ELEICOES_DUCKDB_PATH", str(db))
        get_settings.cache_clear()
        with pytest.raises(HTTPException) as exc:
            next(get_con())
        assert exc.value.status_code == 503
        assert "em uso" in str(exc.value.detail)
    finally:
        escritor.kill()
        get_settings.cache_clear()
