"""Proteções para a publicação (T37): produção sem rotas de operação, laudo
com token, um laudo por vez, deduplicação, limite diário e PDF sem rede."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.routers import laudos as rotas_laudos
from app.llm.pdf_abnt import Identificacao, _html_corpo, gerar_pdf
from tests.test_api_laudos import LAUDO_OK, _com_modelo, _esperar


@pytest.fixture
def producao(
    db_completo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("ELEICOES_DUCKDB_PATH", str(db_completo))
    monkeypatch.setenv("ELEICOES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ELEICOES_AMBIENTE", "producao")
    monkeypatch.setenv("ELEICOES_ADMIN_TOKEN", "segredo-de-teste")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    yield TestClient(create_app())
    get_settings.cache_clear()


def test_producao_sem_rotas_de_operacao(producao: TestClient) -> None:
    assert producao.post("/jobs", json={"tipo": "pipeline", "origem": "fixtures"}).status_code in (
        404,
        405,
    )
    assert producao.get("/jobs").status_code == 404
    for rota in ("/docs", "/redoc", "/openapi.json"):
        assert producao.get(rota).status_code == 404
    assert producao.get("/meta").status_code == 200


def test_laudo_exige_token_em_producao(producao: TestClient) -> None:
    _com_modelo(producao, [LAUDO_OK])
    assert producao.post("/laudos", json={"nivel": "brasil"}).status_code == 403
    errado = {"x-admin-token": "outro"}
    assert producao.post("/laudos", json={"nivel": "brasil"}, headers=errado).status_code == 403
    certo = {"x-admin-token": "segredo-de-teste"}
    r = producao.post("/laudos", json={"nivel": "uf", "uf": "AC", "top": 2}, headers=certo)
    assert r.status_code == 202
    laudo = _esperar(producao, r.json()["id"])
    assert laudo["status"] in ("concluido", "erro")
    # mesmo escopo e execução: devolve o mesmo laudo, sem nova chamada paga
    if laudo["status"] == "concluido":
        r2 = producao.post("/laudos", json={"nivel": "uf", "uf": "AC", "top": 2}, headers=certo)
        assert r2.json()["id"] == laudo["id"]
    # leitura continua pública
    assert producao.get("/laudos").status_code == 200


def test_um_laudo_por_vez(producao: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELEICOES_LAUDO_PUBLICO", "true")
    from app.core.config import get_settings

    get_settings.cache_clear()
    _com_modelo(producao, [LAUDO_OK])
    assert rotas_laudos._GERANDO.acquire(blocking=False)
    try:
        r = producao.post("/laudos", json={"nivel": "uf", "uf": "RR"})
        assert r.status_code == 429
    finally:
        rotas_laudos._GERANDO.release()


def test_limite_diario(producao: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELEICOES_LAUDO_PUBLICO", "true")
    monkeypatch.setenv("ELEICOES_LAUDOS_POR_DIA", "0")
    from app.core.config import get_settings

    get_settings.cache_clear()
    _com_modelo(producao, [LAUDO_OK])
    r = producao.post("/laudos", json={"nivel": "uf", "uf": "RR"})
    assert r.status_code == 429


def test_pdf_gerado_uma_vez(client: TestClient) -> None:
    _com_modelo(client, [LAUDO_OK])
    r = client.post("/laudos", json={"nivel": "zona", "uf": "RR", "zona": 3, "top": 2})
    laudo = _esperar(client, r.json()["id"])
    assert laudo["status"] == "concluido"
    a = client.get(f"/laudos/{laudo['id']}/pdf")
    assert a.status_code == 200
    from app.core.config import get_settings

    arquivo = get_settings().data_dir / "pdf" / f"laudo_{laudo['id']}.pdf"
    assert arquivo.exists()
    assert client.get(f"/laudos/{laudo['id']}/pdf").content == a.content
    assert client.get("/laudos/..%2F..%2Fetc/pdf").status_code in (404, 422)


def test_pdf_sem_html_cru_nem_rede() -> None:
    md = "# T\n\nTexto <img src='http://169.254.169.254/x'> e <b>negrito cru</b>; p < 0,05."
    corpo = _html_corpo(md)
    assert "<img" not in corpo and "&lt;img" in corpo
    ident = Identificacao(
        responsavel="R", titulo="T", subtitulo="S", local="L", ano=2026, natureza="N"
    )
    # não tenta buscar nada: o PDF sai mesmo com a URL interna no texto
    assert gerar_pdf(md, ident, datetime(2026, 10, 29)).startswith(b"%PDF")


def test_geo_uf_inexistente_nao_busca_ibge(client: TestClient) -> None:
    assert client.get("/geo/municipios", params={"uf": "QQ"}).status_code == 404
