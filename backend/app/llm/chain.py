"""Cadeia LangChain que redige o laudo a partir do RelatorioAnomalias (T16).

O modelo recebe apenas o contrato pronto. A saída passa pelo validador de
grounding; se reprovar, o laudo é regenerado uma vez com a lista de problemas.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.core.config import Settings
from app.llm.grounding import ResultadoGrounding, validar
from app.llm.prompts import CORRECAO_TEMPLATE, HUMAN_TEMPLATE, SYSTEM_PROMPT
from app.schemas.relatorio import RelatorioAnomalias

log = logging.getLogger(__name__)

# Modelos que aceitam o fallback automático de recusa no lado do servidor.
MODELOS_COM_FALLBACK = frozenset(
    {"claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
)
MAX_TENTATIVAS = 2


class LLMIndisponivel(RuntimeError):
    """Não há credencial ou o provedor não respondeu."""


class LaudoRecusado(RuntimeError):
    """O modelo recusou a tarefa (stop_reason = refusal)."""


class LaudoTruncado(RuntimeError):
    """A resposta parou no limite de tokens (stop_reason = max_tokens): o texto
    acabaria no meio de uma frase e não pode ser publicado."""


@dataclass
class LaudoGerado:
    texto: str
    modelo: str
    tentativas: int
    grounding: ResultadoGrounding
    tokens_entrada: int = 0
    tokens_saida: int = 0
    historico_grounding: list[ResultadoGrounding] = field(default_factory=list)


def criar_modelo(s: Settings) -> BaseChatModel:
    """ChatAnthropic configurado conforme a API atual (sem parâmetros de amostragem)."""
    if not s.anthropic_api_key:
        raise LLMIndisponivel(
            "ANTHROPIC_API_KEY não configurada. Defina a variável no arquivo .env para gerar "
            "laudos."
        )
    from langchain_anthropic import ChatAnthropic

    extras: dict[str, Any] = {}
    if s.llm_model in MODELOS_COM_FALLBACK:
        extras = {
            "betas": ["server-side-fallback-2026-07-01"],
            "model_kwargs": {"fallbacks": "default"},
        }
    return ChatAnthropic(
        model=s.llm_model,
        api_key=s.anthropic_api_key,
        max_tokens=s.llm_max_tokens,
        # Com max_tokens alto o SDK exige streaming (resposta longa demais para
        # uma requisição única); o invoke junta os pedaços numa só mensagem.
        streaming=True,
        output_config={"effort": s.llm_effort},
        max_retries=2,
        default_request_timeout=600,
        **extras,
    )


def _texto(msg: BaseMessage) -> str:
    if isinstance(msg.content, str):
        return msg.content
    # Com streaming e raciocínio, o texto chega como string solta na lista, ao
    # lado do bloco de thinking; sem streaming, como bloco {"type": "text"}.
    partes = [
        b if isinstance(b, str) else b.get("text", "")
        for b in msg.content
        if isinstance(b, str) or (isinstance(b, dict) and b.get("type") == "text")
    ]
    return "".join(partes)


def _uso(msg: BaseMessage) -> tuple[int, int]:
    uso = getattr(msg, "usage_metadata", None) or {}
    return int(uso.get("input_tokens", 0)), int(uso.get("output_tokens", 0))


def gerar_laudo(
    relatorio: RelatorioAnomalias, modelo: BaseChatModel, nome_modelo: str
) -> LaudoGerado:
    entrada = relatorio.model_dump(mode="json")
    mensagens: list[BaseMessage] = [
        SystemMessage(SYSTEM_PROMPT),
        HumanMessage(HUMAN_TEMPLATE.format(relatorio_json=relatorio.model_dump_json(indent=1))),
    ]
    historico: list[ResultadoGrounding] = []
    tok_in = tok_out = 0
    texto = ""
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        resposta = modelo.invoke(mensagens)
        meta = getattr(resposta, "response_metadata", {}) or {}
        if meta.get("stop_reason") == "refusal":
            raise LaudoRecusado(f"O modelo recusou a geração do laudo: {meta.get('stop_details')}")
        if meta.get("stop_reason") == "max_tokens":
            raise LaudoTruncado(
                f"O laudo atingiu o limite de {getattr(modelo, 'max_tokens', '?')} tokens de saída."
            )
        a, b = _uso(resposta)
        tok_in, tok_out = tok_in + a, tok_out + b
        texto = _texto(resposta).strip()
        resultado = validar(texto, entrada)
        historico.append(resultado)
        log.info(
            "Laudo tentativa %d: grounding %s (%d números, %d sem lastro)",
            tentativa,
            "aprovado" if resultado.aprovado else "reprovado",
            resultado.numeros_verificados,
            len(resultado.numeros_sem_lastro),
        )
        if resultado.aprovado:
            break
        mensagens += [
            AIMessage(texto),
            HumanMessage(CORRECAO_TEMPLATE.format(problemas=resultado.problemas())),
        ]
    return LaudoGerado(
        texto=texto,
        modelo=nome_modelo,
        tentativas=len(historico),
        grounding=historico[-1],
        tokens_entrada=tok_in,
        tokens_saida=tok_out,
        historico_grounding=historico,
    )
