"""Rotas de saúde e metadados."""

from fastapi import APIRouter

from app import __version__
from app.core.config import get_settings
from app.schemas.meta import Health, Meta

RESSALVA = (
    "Anomalias estatísticas indicam onde olhar, não o que concluir. "
    "Elas não constituem, por si só, evidência de fraude."
)

router = APIRouter(tags=["meta"])


@router.get("/health", response_model=Health)
def health() -> Health:
    return Health(status="ok", versao=__version__)


@router.get("/meta", response_model=Meta)
def meta() -> Meta:
    settings = get_settings()
    return Meta(
        versao=__version__,
        ambiente=settings.ambiente,
        banco_disponivel=settings.duckdb_path.exists(),
        ressalva=RESSALVA,
    )
