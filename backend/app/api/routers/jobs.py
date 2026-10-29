"""Rotas de disparo e acompanhamento de processamentos (T15)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel

from app.api.routers.laudos import token_confere
from app.core.config import get_settings
from app.jobs import Job, JobEmAndamento, OrigemJob, StatusJob, TipoJob, gerenciador

router = APIRouter(prefix="/jobs", tags=["processamento"])


class NovoJob(BaseModel):
    tipo: TipoJob
    origem: OrigemJob = "tse"


class JobOut(BaseModel):
    id: str
    tipo: TipoJob
    origem: OrigemJob
    status: StatusJob
    etapa: str | None
    criado_em: datetime
    iniciado_em: datetime | None
    concluido_em: datetime | None
    codigo_saida: int | None
    erro: str | None
    log: list[str]


def _saida(job: Job, linhas: int = 40) -> JobOut:
    return JobOut(
        id=job.id,
        tipo=job.tipo,
        origem=job.origem,
        status=job.status,
        etapa=job.etapa,
        criado_em=job.criado_em,
        iniciado_em=job.iniciado_em,
        concluido_em=job.concluido_em,
        codigo_saida=job.codigo_saida,
        erro=job.erro,
        log=job.ultimas_linhas(linhas),
    )


def autorizar_job(x_admin_token: Annotated[str | None, Header()] = None) -> None:
    """Com ELEICOES_ADMIN_TOKEN configurado, só quem o envia dispara jobs.
    Em produção a rota nem existe (main.py)."""
    s = get_settings()
    if s.admin_token and not token_confere(x_admin_token, s.admin_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Operação restrita.")


@router.post(
    "",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(autorizar_job)],
)
def criar_job(pedido: NovoJob) -> JobOut:
    """Dispara um processamento: `download`, `etl`, `stats` ou `pipeline` (todos).

    Escreve no banco servido pela API; durante a execução as rotas de dados
    respondem 503. Só um job por vez (409 se já houver um em andamento).
    """
    try:
        job = gerenciador.iniciar(pedido.tipo, pedido.origem)
    except JobEmAndamento as e:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"Já existe um job em andamento: {e}."
        ) from e
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return _saida(job)


@router.get("", response_model=list[JobOut])
def listar_jobs() -> list[JobOut]:
    return [_saida(j, linhas=5) for j in gerenciador.listar()]


@router.get("/{job_id}", response_model=JobOut)
def obter_job(job_id: str) -> JobOut:
    job = gerenciador.obter(job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job não encontrado.")
    return _saida(job)
