"""Ponto de entrada da API FastAPI."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.routers import (
    consultas,
    geo,
    jobs,
    laudos,
    meta,
    populacao,
    urnas,
    verificacoes,
    votos,
    zonas,
)
from app.core.config import get_settings
from app.llm.repositorio import RepositorioLaudos

log = logging.getLogger("app")


@asynccontextmanager
async def _ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
    # Na subida do servidor (não na importação do módulo): gerações interrompidas
    # por um reinício não bloqueiam o recorte para sempre.
    RepositorioLaudos(get_settings().laudos_path).reconciliar_orfaos()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        lifespan=_ciclo_de_vida,
        title="Escrutínio — Auditoria das Eleições Presidenciais 2026",
        version=__version__,
        description=(
            "API de análise estatística dos dados de votação por seção (TSE), cargo "
            "Presidente. Toda a matemática é feita no back-end. Anomalias estatísticas "
            "indicam onde olhar, não o que concluir."
        ),
        # Em produção a API fica na rede interna; mesmo assim, sem documentação.
        docs_url=None if settings.producao else "/docs",
        redoc_url=None if settings.producao else "/redoc",
        openapi_url=None if settings.producao else "/openapi.json",
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.hosts_permitidos)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def erro_inesperado(_: Request, exc: Exception) -> JSONResponse:
        log.exception("Erro não tratado", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "Erro interno. Consulte o log da API para detalhes."},
        )

    app.include_router(meta.router)
    app.include_router(consultas.router)
    if not settings.producao:  # disparar ETL e estatística só fora de produção
        app.include_router(jobs.router)
    app.include_router(laudos.router)
    app.include_router(geo.router)
    app.include_router(votos.router)
    app.include_router(urnas.router)
    app.include_router(verificacoes.router)
    app.include_router(zonas.router)
    app.include_router(populacao.router)
    return app


app = create_app()
