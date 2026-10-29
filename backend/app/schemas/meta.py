"""Schemas de metadados e saúde da API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class Health(BaseModel):
    status: str
    versao: str


class CargaInfo(BaseModel):
    tabela: str
    fonte: str
    arquivo_zip: str
    sha256_zip: str
    linhas_carregadas: int
    carregado_em: datetime


class ExecucaoInfo(BaseModel):
    id: str
    fonte: str
    concluida_em: datetime
    parametros: dict[str, Any]
    anomalias: dict[str, int]
    tempos_s: dict[str, float]


class Meta(BaseModel):
    versao: str
    ambiente: str
    banco_disponivel: bool
    fonte_dados: str | None = None
    ano: int
    secoes: int | None = None
    cargas: list[CargaInfo] = []
    ultima_execucao: ExecucaoInfo | None = None
    reconciliacao: dict[str, int] = {}
    ressalva: str
    geracao_laudo_aberta: bool = True
