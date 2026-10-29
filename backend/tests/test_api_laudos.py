"""Testes das rotas de laudos (T17) com modelos falsos (sem chamada externa)."""

import time
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.api.routers.laudos import obter_fabrica_modelo
from app.core.config import Settings

LAUDO_OK = (
    "## Resumo\nATENÇÃO: dados sintéticos.\n## Achados\nForam encontrados padrões raros "
    "que merecem verificação. Isso não constitui evidência de fraude."
)


def _com_modelo(client: TestClient, respostas: list[str] | Exception) -> None:
    def fabrica(_: Settings) -> BaseChatModel:
        if isinstance(respostas, Exception):
            raise respostas
        return FakeListChatModel(responses=respostas)

    f: Callable[[], Callable[[Settings], BaseChatModel]] = lambda: fabrica  # noqa: E731
    client.app.dependency_overrides[obter_fabrica_modelo] = f  # type: ignore[attr-defined]


def _esperar(client: TestClient, laudo_id: str) -> Any:
    for _ in range(100):
        r = client.get(f"/laudos/{laudo_id}").json()
        if r["status"] != "gerando":
            return r
        time.sleep(0.05)
    raise AssertionError("laudo não terminou")


def test_sem_chave_responde_503(client: TestClient) -> None:
    r = client.post("/laudos", json={"nivel": "brasil"})
    assert r.status_code == 503
    assert "indisponível" in r.json()["detail"]  # sem detalhe de operação


def test_gera_persiste_e_exporta(client: TestClient) -> None:
    _com_modelo(client, [LAUDO_OK])
    r = client.post("/laudos", json={"nivel": "uf", "uf": "RR", "top": 3})
    assert r.status_code == 202
    laudo = _esperar(client, r.json()["id"])
    assert laudo["status"] == "concluido"
    assert laudo["grounding"]["aprovado"] is True
    assert laudo["escopo_descricao"] == "UF RR"
    assert laudo["fonte"] == "sintetico"
    assert laudo["modelo"] == "claude-opus-5-5"
    # o JSON exato enviado ao modelo fica guardado
    assert laudo["json_entrada"]["escopo"]["sg_uf"] == "RR"
    assert all(d["secao"]["sg_uf"] == "RR" for d in laudo["json_entrada"]["deltas"])
    md = client.get(f"/laudos/{laudo['id']}/markdown")
    assert md.status_code == 200
    assert md.headers["content-type"].startswith("text/markdown")
    assert "números: conferidos" in md.text and "## Resumo" in md.text
    assert "modelo" not in md.text
    lista = client.get("/laudos").json()
    assert lista[0]["id"] == laudo["id"] and "texto" not in lista[0]
    pdf = client.get(f"/laudos/{laudo['id']}/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert client.get("/laudos/000000000000/pdf").status_code == 404


def test_reprovado_fica_marcado(client: TestClient) -> None:
    _com_modelo(client, ["Média de 47,3 votos.", "Média de 47,3 votos."])
    r = client.post("/laudos", json={"nivel": "brasil"})
    laudo = _esperar(client, r.json()["id"])
    assert laudo["status"] == "concluido"
    assert laudo["tentativas"] == 2
    assert laudo["grounding"]["aprovado"] is False
    assert laudo["grounding"]["numeros_sem_lastro"] == ["47,3"]
    md = client.get(f"/laudos/{laudo['id']}/markdown").text
    assert "NÃO CONFERIDOS" in md and "Atenção" in md


def test_falha_do_provedor_fica_registrada(client: TestClient) -> None:
    _com_modelo(client, RuntimeError("timeout simulado"))
    r = client.post("/laudos", json={"nivel": "brasil"})
    laudo = _esperar(client, r.json()["id"])
    assert laudo["status"] == "erro"
    assert (
        laudo["erro"] == "Falha ao gerar o laudo. Tente novamente mais tarde."
    )  # sem detalhe interno


def test_validacoes(client: TestClient) -> None:
    _com_modelo(client, [LAUDO_OK])
    assert client.post("/laudos", json={"nivel": "uf"}).status_code == 422
    assert client.post("/laudos", json={"nivel": "zona", "uf": "RR"}).status_code == 422
    assert client.post("/laudos", json={"nivel": "uf", "uf": "rr"}).status_code == 422
    assert client.get("/laudos/nao-existe").status_code == 404
    assert client.get("/laudos/nao-existe/markdown").status_code == 404
