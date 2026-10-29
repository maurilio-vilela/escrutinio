"""Fixtures compartilhadas do pytest."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest
from fastapi.testclient import TestClient

from app.etl.carga_raw import carregar_raw
from app.etl.fixtures import escrever_fixtures
from app.etl.modelagem import construir_modelo


@pytest.fixture(scope="session")
def dir_fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Dados sintéticos completos (com anomalias) gerados uma vez por sessão."""
    destino = tmp_path_factory.mktemp("fixtures")
    escrever_fixtures(destino, seed=2026, escala=1.0)
    return destino


@pytest.fixture(scope="session")
def manifesto(dir_fixtures: Path) -> dict[str, Any]:
    dados: dict[str, Any] = json.loads(
        (dir_fixtures / "manifesto_fixtures.json").read_text(encoding="utf-8")
    )
    return dados


@pytest.fixture(scope="session")
def db_modelado(dir_fixtures: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Arquivo DuckDB com raw + core + mart das fixtures."""
    caminho = tmp_path_factory.mktemp("db") / "fixtures.duckdb"
    con = duckdb.connect(str(caminho))
    carregar_raw(con, dir_fixtures, 2026, "sintetico")
    construir_modelo(con)
    con.close()
    return caminho


@pytest.fixture()
def con_modelo(db_modelado: Path) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_modelado), read_only=True)


@pytest.fixture(scope="session")
def db_completo(db_modelado: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Cópia do banco modelado com o motor estatístico já executado."""
    import shutil

    from app.core.config import Settings
    from app.stats.runner import executar

    caminho = tmp_path_factory.mktemp("db_api") / "completo.duckdb"
    shutil.copy(db_modelado, caminho)
    con = duckdb.connect(str(caminho))
    executar(con, Settings())
    con.close()
    return caminho


@pytest.fixture()
def client(db_completo: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Cliente da API servindo o banco completo das fixtures."""
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("ELEICOES_DUCKDB_PATH", str(db_completo))
    monkeypatch.setenv("ELEICOES_DATA_DIR", str(db_completo.parent / "data"))
    # vazio (e não ausente): a variável de ambiente vence o .env local com a chave real
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    yield TestClient(create_app())
    get_settings.cache_clear()
