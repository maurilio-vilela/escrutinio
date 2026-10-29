"""Rotas de geração e consulta de laudos (T17)."""

from __future__ import annotations

import hmac
import logging
import threading
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

import duckdb
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi import Path as PathParam
from fastapi.responses import PlainTextResponse, Response
from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel, Field

from app.api.deps import exigir_tabela, get_con, limitar_concorrencia, recorte_existe
from app.core.config import Settings, get_settings
from app.llm.chain import LaudoRecusado, criar_modelo, gerar_laudo
from app.llm.pdf_abnt import Identificacao, gerar_pdf
from app.llm.repositorio import RepositorioLaudos
from app.schemas.relatorio import Escopo, RelatorioAnomalias
from app.stats.runner import montar_relatorio, ultima_execucao

log = logging.getLogger(__name__)
router = APIRouter(prefix="/laudos", tags=["laudos"])

# Um laudo por vez: cada um é uma chamada paga e longa ao provedor.
_GERANDO = threading.BoundedSemaphore(1)
# Um PDF gerado por vez; depois o arquivo fica em disco.
_PDF_LOCK = threading.Lock()


def _comentario(texto: object) -> str:
    """Texto seguro dentro de um comentário HTML (sem '--' nem '>')."""
    return str(texto).replace("--", "-").replace(">", "")


def token_confere(enviado: str | None, configurado: str | None) -> bool:
    """Comparação em tempo constante; bytes para aceitar qualquer cabeçalho."""
    if not configurado or not enviado:
        return False
    return hmac.compare_digest(enviado.encode(), configurado.encode())


def autorizar_geracao(
    x_admin_token: Annotated[str | None, Header()] = None,
) -> None:
    """Em produção, gerar laudo exige o token de administrador, a não ser que
    a geração tenha sido aberta ao público (`laudo_publico`)."""
    s = get_settings()
    if not s.producao or s.laudo_publico:
        return
    if token_confere(x_admin_token, s.admin_token):
        return
    raise HTTPException(
        status.HTTP_403_FORBIDDEN, detail="A geração de laudos não está aberta ao público."
    )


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
    except Exception:  # o detalhe do provedor vai só para o log, não para o público
        log.exception("Falha ao gerar laudo %s", laudo_id)
        repo.falhar(laudo_id, "Falha ao gerar o laudo. Tente novamente mais tarde.")
    finally:
        _GERANDO.release()


@router.post(
    "",
    response_model=LaudoResumo,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(autorizar_geracao), Depends(limitar_concorrencia("laudo", 2))],
)
def criar_laudo(pedido: PedidoLaudo, con: Con, repo: Repo, fabrica: Fabrica) -> dict[str, Any]:
    """Gera um laudo para o escopo pedido, em segundo plano.

    O modelo recebe apenas o `RelatorioAnomalias` do escopo (os números já
    calculados). Acompanhe por `GET /laudos/{id}` até `status = concluido`.
    """
    s = get_settings()
    if not s.anthropic_api_key and fabrica is criar_modelo:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A geração de laudos está indisponível no momento.",
        )
    for t in ("res_benford", "res_repeticoes", "res_deltas"):
        exigir_tabela(con, t)
    if pedido.nivel != "brasil" and not pedido.uf:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a UF.")
    if pedido.nivel == "municipio" and pedido.municipio is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe o município.")
    if pedido.nivel == "zona" and pedido.zona is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a zona.")
    # Só os campos que o nível usa: um zona=99 num laudo de UF não muda o recorte.
    escopo = Escopo(
        nivel=pedido.nivel,
        sg_uf=pedido.uf if pedido.nivel != "brasil" else None,
        cd_municipio=pedido.municipio if pedido.nivel == "municipio" else None,
        nr_zona=pedido.zona if pedido.nivel == "zona" else None,
    )
    # Recorte sem seção nenhuma (UF, município ou zona inexistente) não vira
    # laudo pago: senão pedidos inventados gastam a cota diária.
    if not recorte_existe(con, escopo.sg_uf, escopo.cd_municipio, escopo.nr_zona):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Nenhuma seção nesse recorte.")
    exe = ultima_execucao(con)
    if exe is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Análise ainda não concluída.")
    # Checagens baratas antes do relatório, que é a parte cara: laudo já
    # existente, limite diário e um laudo por vez.
    existente = repo.existente(escopo.model_dump(), exe.id)
    if existente is not None:
        return existente
    if repo.criados_desde(datetime.now(UTC) - timedelta(days=1)) >= s.laudos_por_dia:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Limite diário de laudos atingido. Tente novamente amanhã.",
        )
    if not _GERANDO.acquire(blocking=False):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Já há um laudo em geração. Tente novamente em alguns minutos.",
        )
    try:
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
    except BaseException:
        _GERANDO.release()
        raise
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
def exportar_pdf(
    laudo_id: Annotated[str, PathParam(pattern="^[0-9a-f]{12}$")], repo: Repo
) -> Response:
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
    # O laudo concluído não muda: o PDF é gerado uma vez e servido do disco.
    arquivo = s.data_dir / "pdf" / f"laudo_{laudo_id}.pdf"
    if arquivo.exists():
        pdf = arquivo.read_bytes()
    else:
        if not _PDF_LOCK.acquire(blocking=False):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                detail="O PDF está sendo preparado. Tente novamente em instantes.",
            )
        try:
            pdf = gerar_pdf(str(r["texto"]), ident, criado)
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = arquivo.with_suffix(".tmp")
            tmp.write_bytes(pdf)
            tmp.replace(arquivo)
        finally:
            _PDF_LOCK.release()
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
        f"<!-- laudo {r['id']} | escopo: {_comentario(r['escopo_descricao'])} | execução: "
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
