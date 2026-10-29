"""Configuração central lida de variáveis de ambiente (prefixo ELEICOES_)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ELEICOES_",
        env_file=(PROJECT_DIR / ".env", BACKEND_DIR / ".env"),
        extra="ignore",
    )

    ambiente: str = "dev"
    data_dir: Path = PROJECT_DIR / "data"
    duckdb_path: Path = PROJECT_DIR / "data" / "eleicoes2026.duckdb"
    ano: int = 2026
    tse_url_base: str = "https://cdn.tse.jus.br/estatistica/sead/odsele"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Parâmetros do motor estatístico (ver docs/BACKLOG.md)
    benford_n_min: int = 100
    benford_alfa: float = 0.05
    repeticoes_v_min: int = 5
    repeticoes_z_min: float = 3.0
    repeticoes_alfa: float = 0.05
    repeticoes_obs_min: int = 3
    deltas_z_min: float = 3.0
    deltas_alfa: float = 0.05
    deltas_salto_min: int = 100
    deltas_grupo_n_min: int = 30

    # LLM (Época 4)
    llm_model: str = "claude-sonnet-5-5"
    llm_temperature: float = 0.0

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw" / str(self.ano)

    @property
    def fixtures_dir(self) -> Path:
        return self.data_dir / "fixtures" / str(self.ano)

    @property
    def fixtures_duckdb_path(self) -> Path:
        return self.fixtures_dir / "eleicoes2026_fixtures.duckdb"


@lru_cache
def get_settings() -> Settings:
    return Settings()
