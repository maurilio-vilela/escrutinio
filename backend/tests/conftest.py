"""Fixtures compartilhadas do pytest."""

from pathlib import Path

import pytest

from app.etl.fixtures import escrever_fixtures


@pytest.fixture(scope="session")
def dir_fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Dados sintéticos completos (com anomalias) gerados uma vez por sessão."""
    destino = tmp_path_factory.mktemp("fixtures")
    escrever_fixtures(destino, seed=2026, escala=1.0)
    return destino
