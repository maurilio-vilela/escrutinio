"""Rotas de geração e consulta de laudos (T17)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any, Literal

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse, Response
from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel, Field

from app.api.deps import exigir_tabela, get_con
from app.core.config import Settings, get_settings
from app.llm.chain import LaudoRecusado, criar_modelo, gerar_laudo
from app.llm.pdf_abnt import Identificacao, gerar_pdf
from app.llm.repositorio import RepositorioLaudos
from app.schemas.relatorio import Escopo, RelatorioAnomalias
from app.stats.runner import montar_relatorio

log = logging.getLogger(__name__)
router = APIRouter(prefix="/laudos", tags=["laudos"])

FabricaModelo = Callable[[Settings], BaseChatModel]


def obter_fabrica_modelo() -> FabricaModelo:
    """Dependência substituível nos testes por um modelo falso."""
    return criar_modelo


def obter_repositorio() -> RepositorioLaudos:
    return RepositorioLaudos(get_settings().laudos_path)


class PedidoLaudo(BaseModel):
    nivel: Literal["brasil", "uf", "municipio", "zona"] = "brasil"
    uf: str | None = Field(None, pattern="^[A-Z]{2}$")
    municipio: int | None = None
    zona: int | None = None
    top: int | None = Field(None, ge=1, le=50, description="anomalias por módulo")


class GroundingOut(BaseModel):
    aprovado: bool
    numeros_verificados: int
    numeros_sem_lastro: list[str]
    frases_conclusivas: list[str]


class LaudoResumo(BaseModel):
    id: str
    status: Literal["gerando", "concluido", "erro"]
    criado_em: datetime
    concluido_em: datetime | None
    escopo: dict[str, Any]
    escopo_descricao: str
    execucao_id: str
    fonte: str
    modelo: str
    esforco: str
    grounding: GroundingOut | None
    tentativas: int | None
    tokens_entrada: int | None
    tokens_saida: int | None
    erro: str | None


class Laudo(LaudoResumo):
    texto: str | None
    json_entrada: RelatorioAnomalias


Con = Annotated[duckdb.DuckDBPyConnection, Depends(get_con)]
Repo = Annotated[RepositorioLaudos, Depends(obter_repositorio)]
Fabrica = Annotated[FabricaModelo, Depends(obter_fabrica_modelo)]


def _executar(
    repo: RepositorioLaudos,
    laudo_id: str,
    relatorio: RelatorioAnomalias,
    fabrica: FabricaModelo,
    s: Settings,
) -> None:
    try:
        modelo = fabrica(s)
        laudo = gerar_laudo(relatorio, modelo, s.llm_model)
        repo.concluir(
            laudo_id,
            laudo.texto,
            asdict(laudo.grounding),
            laudo.tentativas,
            laudo.tokens_entrada,
            laudo.tokens_saida,
        )
    except LaudoRecusado as e:
        repo.falhar(laudo_id, str(e))
    except Exception as e:  # qualquer falha do provedor fica registrada no laudo
        log.exception("Falha ao gerar laudo %s", laudo_id)
        repo.falhar(laudo_id, f"{type(e).__name__}: {e}")


@router.post("", response_model=LaudoResumo, status_code=status.HTTP_202_ACCEPTED)
def criar_laudo(pedido: PedidoLaudo, con: Con, repo: Repo, fabrica: Fabrica) -> dict[str, Any]:
    """Gera um laudo para o escopo pedido, em segundo plano.

    O modelo recebe apenas o `RelatorioAnomalias` do escopo (os números já
    calculados). Acompanhe por `GET /laudos/{id}` até `status = concluido`.
    """
    s = get_settings()
    if not s.anthropic_api_key and fabrica is criar_modelo:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ANTHROPIC_API_KEY não configurada. Defina-a no .env e reinicie a API.",
        )
    for t in ("res_benford", "res_repeticoes", "res_deltas"):
        exigir_tabela(con, t)
    if pedido.nivel != "brasil" and not pedido.uf:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a UF.")
    if pedido.nivel == "municipio" and pedido.municipio is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe o município.")
    if pedido.nivel == "zona" and pedido.zona is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a zona.")
    escopo = Escopo(
        nivel=pedido.nivel, sg_uf=pedido.uf, cd_municipio=pedido.municipio, nr_zona=pedido.zona
    )
    relatorio = montar_relatorio(con, escopo, top_n=pedido.top or s.llm_top_n)
    laudo_id = repo.criar(
        escopo=escopo.model_dump(),
        escopo_descricao=relatorio.escopo.descricao,
        execucao_id=relatorio.execucao.id,
        fonte=relatorio.execucao.fonte,
        modelo=s.llm_model,
        esforco=s.llm_effort,
        json_entrada=relatorio.model_dump_json(),
    )
    threading.Thread(
        target=_executar, args=(repo, laudo_id, relatorio, fabrica, s), daemon=True
    ).start()
    registro = repo.obter(laudo_id)
    assert registro is not None
    return registro


@router.get("", response_model=list[LaudoResumo])
def listar_laudos(repo: Repo, limite: int = Query(50, ge=1, le=200)) -> list[dict[str, Any]]:
    return repo.listar(limite)


@router.get("/{laudo_id}", response_model=Laudo)
def obter_laudo(laudo_id: str, repo: Repo) -> dict[str, Any]:
    r = repo.obter(laudo_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Laudo não encontrado.")
    return r


@router.get("/{laudo_id}/pdf", response_class=Response)
def exportar_pdf(laudo_id: str, repo: Repo) -> Response:
    """Laudo em PDF no formato de relatório técnico-científico da ABNT
    (NBR 10719 e 14724): capa, folha de rosto, resumo, sumário, seções
    numeradas, tabelas com título e fonte e referências."""
    r = repo.obter(laudo_id)
    if r is None or r["status"] != "concluido" or not r.get("texto"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Laudo não encontrado ou pendente.")
    s = get_settings()
    criado = datetime.fromisoformat(str(r["criado_em"]))
    escopo = str(r["escopo_descricao"])
    ident = Identificacao(
        responsavel=s.relatorio_responsavel,
        titulo="Laudo técnico de auditoria estatística",
        subtitulo=f"Eleições presidenciais de {s.ano}: {escopo}",
        local=s.relatorio_local,
        ano=criado.year,
        natureza=(
            "Relatório técnico-científico de auditoria estatística dos dados de votação "
            "por seção eleitoral do cargo de Presidente da República, 1º e 2º turnos, "
            f"publicados pelo Tribunal Superior Eleitoral. Recorte: {escopo}. "
            f"Execução estatística {r['execucao_id']}."
        ),
    )
    pdf = gerar_pdf(str(r["texto"]), ident, criado)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"content-disposition": f'attachment; filename="laudo_{laudo_id}.pdf"'},
    )


@router.get("/{laudo_id}/markdown", response_class=PlainTextResponse)
def exportar_markdown(laudo_id: str, repo: Repo) -> PlainTextResponse:
    """Laudo em Markdown com cabeçalho de procedência, pronto para salvar ou compartilhar."""
    r = repo.obter(laudo_id)
    if r is None or r["status"] != "concluido":
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Laudo não encontrado ou pendente.")
    g = r["grounding"] or {}
    cabecalho = (
        f"<!-- laudo {r['id']} | escopo: {r['escopo_descricao']} | execução: "
        f"{r['execucao_id']} | fonte: {r['fonte']} | "
        f"números: {'conferidos' if g.get('aprovado') else 'NÃO CONFERIDOS'} -->\n\n"
    )
    aviso = (
        ""
        if g.get("aprovado")
        else "> **Atenção:** este laudo não passou na verificação automática de números. "
        "Confira cada valor no relatório de origem.\n\n"
    )
    return PlainTextResponse(
        cabecalho + aviso + (r["texto"] or ""), media_type="text/markdown; charset=utf-8"
    )
