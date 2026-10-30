"""Testes do módulo de laudo (T16): prompt, grounding e cadeia com modelo falso."""

from pathlib import Path

import duckdb
import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage

from app.core.config import Settings
from app.llm.chain import LaudoTruncado, LLMIndisponivel, criar_modelo, gerar_laudo
from app.llm.grounding import extrair_numeros, validar
from app.llm.prompts import SYSTEM_PROMPT
from app.schemas.relatorio import RelatorioAnomalias
from app.stats.runner import montar_relatorio


@pytest.fixture(scope="module")
def relatorio(db_completo: Path) -> RelatorioAnomalias:
    con = duckdb.connect(str(db_completo), read_only=True)
    rel = montar_relatorio(con, top_n=5)
    con.close()
    return rel


# ------------------------------------------------------------------ extração
@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("abstenção de 20,8%", [20.8]),
        ("6.270 seções", [6270.0, 6.27]),
        ("p-value de 1,2 × 10^-8", [1.2e-8]),
        ("p < 10⁻³⁰⁰", [1e-300]),
        ("valor 0.032", [0.032]),
        ("1.234.567,89 votos", [1234567.89]),
        ("versão 0.1.0", [0.0, 1.0]),
    ],
)
def test_extrair_numeros(texto: str, esperado: list[float]) -> None:
    candidatos = [c for n in extrair_numeros(texto) for c in n.candidatos]
    for v in esperado:
        assert any(abs(c - v) <= abs(v) * 1e-9 + 1e-15 for c in candidatos), (texto, candidatos)


# ----------------------------------------------------------------- grounding
def test_grounding_aprova_numeros_do_json() -> None:
    dados = {
        "valor": 20.8,
        "secoes": 18,
        "p": "1,2 × 10^-8",
        "raridade": "cerca de 1 em 83 milhões",
    }
    texto = (
        "No 1º turno, 18 seções tiveram o mesmo valor. A abstenção chegou a 20,8%. "
        "O p-value foi 1,2 × 10^-8, cerca de 1 em 83 milhões."
    )
    r = validar(texto, dados)
    assert r.aprovado, r


def test_grounding_reprova_numero_inventado() -> None:
    r = validar("A abstenção subiu 37,4 pontos e afetou 18 seções.", {"secoes": 18, "v": 20.8})
    assert not r.aprovado
    assert r.numeros_sem_lastro == ["37,4"]


def test_grounding_tolerancia_de_arredondamento() -> None:
    assert validar("z de 13,3", {"z": 13.2779}).aprovado
    assert not validar("z de 13,5", {"z": 13.2779}).aprovado


@pytest.mark.parametrize(
    ("texto", "aprovado"),
    [
        ("Os dados mostram fraude na zona 6.", False),
        ("Houve manipulação dos boletins.", False),
        ("Isso não constitui evidência de fraude.", True),
        ("Nenhum achado indica manipulação.", True),
    ],
)
def test_grounding_linguagem_conclusiva(texto: str, aprovado: bool) -> None:
    assert validar(texto, {"z": 6}).aprovado is aprovado


# --------------------------------------------------------------------- cadeia
def _laudo_fiel(rel: RelatorioAnomalias) -> str:
    r = rel.repeticoes[0]
    return (
        "## Resumo\nATENÇÃO: dados sintéticos.\n## Achados\n"
        f"Na zona {r.nr_zona}/{r.sg_uf}, {r.secoes_com_esse_valor} seções tiveram exatamente "
        f"{r.qt_votos_repetido} votos, contra {str(r.esperado_modelo_zona).replace('.', ',')} "
        f"esperadas. O p-value foi {r.p_value_texto} ({r.raridade}). "
        "Isso não constitui evidência de fraude."
    )


def test_cadeia_aprova_na_primeira(relatorio: RelatorioAnomalias) -> None:
    modelo = FakeListChatModel(responses=[_laudo_fiel(relatorio)])
    laudo = gerar_laudo(relatorio, modelo, "falso")
    assert laudo.tentativas == 1
    assert laudo.grounding.aprovado
    assert laudo.grounding.numeros_verificados >= 5


def test_cadeia_regenera_quando_reprovado(relatorio: RelatorioAnomalias) -> None:
    ruim = "Houve fraude: 999.999 votos foram desviados."
    modelo = FakeListChatModel(responses=[ruim, _laudo_fiel(relatorio)])
    laudo = gerar_laudo(relatorio, modelo, "falso")
    assert laudo.tentativas == 2
    assert not laudo.historico_grounding[0].aprovado
    assert laudo.historico_grounding[0].frases_conclusivas
    assert laudo.grounding.aprovado


def test_cadeia_reprovada_duas_vezes_e_registrada(relatorio: RelatorioAnomalias) -> None:
    modelo = FakeListChatModel(responses=["Média de 47,3 votos.", "Média de 47,3 votos."])
    laudo = gerar_laudo(relatorio, modelo, "falso")
    assert laudo.tentativas == 2
    assert not laudo.grounding.aprovado
    assert laudo.grounding.numeros_sem_lastro == ["47,3"]


def test_prompt_contem_regras_essenciais() -> None:
    for trecho in ("Não calcule nada", "Nunca afirme ou insinue", "explicações benignas"):
        assert trecho in SYSTEM_PROMPT


def test_criar_modelo_sem_chave() -> None:
    with pytest.raises(LLMIndisponivel, match="ANTHROPIC_API_KEY"):
        criar_modelo(Settings(anthropic_api_key=None))


def test_criar_modelo_payload_sem_temperatura() -> None:
    m = criar_modelo(Settings(anthropic_api_key="sk-teste", llm_effort="high"))
    payload = m._get_request_payload([("human", "oi")])  # type: ignore[attr-defined]
    assert payload["model"] == "claude-opus-5-5"
    assert "temperature" not in payload
    assert payload["output_config"] == {"effort": "high"}
    assert payload["fallbacks"] == "default"


def test_hash_nao_vira_numero_nem_lastro() -> None:
    sha = "c928321f63f2d0951abc10e5823ff00a8e1b2c3d4e5f60718293a4b5c6d7e8f9"
    assert validar("valor 5823", {"sha256": sha}).aprovado is False
    assert extrair_numeros("1,2 × 10^-999") == [] or all(
        n.trecho != "1,2 × 10^-999" for n in extrair_numeros("1,2 × 10^-999")
    )


def test_grounding_milhar_e_magnitude_de_queda() -> None:
    dados = {"secoes": 499248, "abstencoes": -2960239, "pct": 66.1}
    texto = "Foram 499.248 seções; a abstenção teve queda de 2.960.239 eleitores; 66,1%."
    r = validar(texto, dados)
    assert r.aprovado, r.numeros_sem_lastro
    # a magnitude não abre brecha para números inventados
    assert not validar("queda de 2.960.240 eleitores", dados).aprovado


class _ModeloCortado(FakeListChatModel):
    """Responde como a API quando a saída para no limite de tokens."""

    def invoke(self, *_a, **_k):  # type: ignore[override]
        return AIMessage(
            "## Resumo\nNa zona 12, seção", response_metadata={"stop_reason": "max_tokens"}
        )


def test_cadeia_recusa_laudo_cortado(relatorio: RelatorioAnomalias) -> None:
    with pytest.raises(LaudoTruncado):
        gerar_laudo(relatorio, _ModeloCortado(responses=["x"]), "falso")


def test_criar_modelo_streaming_com_limite_alto() -> None:
    assert Settings.model_fields["llm_max_tokens"].default == 32000
    m = criar_modelo(Settings(anthropic_api_key="sk-teste", llm_max_tokens=32000))
    assert m.streaming  # type: ignore[attr-defined]
    assert m._get_request_payload([("human", "oi")])["max_tokens"] == 32000  # type: ignore[attr-defined]


def test_texto_de_resposta_em_streaming_com_raciocinio() -> None:
    from app.llm.chain import _texto

    msg = AIMessage([{"type": "thinking", "thinking": "", "index": 0}, "## Resumo\nTexto."])
    assert _texto(msg) == "## Resumo\nTexto."
