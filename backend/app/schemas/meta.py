"""Schemas de metadados e saúde da API."""

from pydantic import BaseModel


class Health(BaseModel):
    status: str
    versao: str


class Meta(BaseModel):
    versao: str
    ambiente: str
    banco_disponivel: bool
    ressalva: str
