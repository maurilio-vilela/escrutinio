"""Proteções da segunda auditoria (T38): fila curta de cálculo, cache só de
recortes reais, laudo só de recorte existente, /health fora do threadpool,
títulos do PDF e downloads só do TSE."""

import asyncio
import threading
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api import deps
from app.api.routers.meta import health
from app.etl.download import _do_tse
from app.llm.pdf_abnt import Identificacao, montar_html
from tests.test_api_laudos import LAUDO_OK, _com_modelo


@pytest.fixture
def cache_vazio() -> None:
    deps._CACHE.clear()


def test_sem_vaga_e_fila_cheia_responde_na_hora(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Quem não acha vaga nem lugar na fila recebe 503 sem esperar (não prende
    um worker do threadpool)."""
    monkeypatch.setattr(deps, "_CALCULO", threading.BoundedSemaphore(1))
    monkeypatch.setattr(deps, "_ESPERA", threading.BoundedSemaphore(1))
    assert deps._CALCULO.acquire(blocking=False)
    assert deps._ESPERA.acquire(blocking=False)
    try:
        inicio = datetime.now()
        with pytest.raises(HTTPException) as e:
            deps.calculo_limitado(None, lambda: 1)
        assert e.value.status_code == 503
        assert (datetime.now() - inicio).total_seconds() < 1
    finally:
        deps._ESPERA.release()
        deps._CALCULO.release()


def test_fila_espera_vaga_e_calcula(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    banco = tmp_path / "x.duckdb"
    banco.write_bytes(b"")
    monkeypatch.setenv("ELEICOES_DUCKDB_PATH", str(banco))
    from app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr(deps, "_CALCULO", threading.BoundedSemaphore(1))
    monkeypatch.setattr(deps, "_ESPERA_S", 5)
    assert deps._CALCULO.acquire(blocking=False)
    threading.Timer(0.2, deps._CALCULO.release).start()
    assert deps.calculo_limitado(None, lambda: 42) == 42
    get_settings.cache_clear()


@pytest.mark.usefixtures("cache_vazio")
def test_recorte_inventado_nao_entra_no_cache(client: TestClient) -> None:
    for municipio in (990001, 990002, 990003):
        r = client.get("/comparativo/origem-votos", params={"municipio": municipio})
        assert r.status_code == 200
        r = client.get("/comparativo/resumo", params={"municipio": municipio})
        assert r.status_code == 200
    assert not any(990001 in k or 990002 in k for k in deps._CACHE)
    assert client.get("/comparativo/resumo").status_code == 200
    assert any("resumo" in k for k in deps._CACHE)


@pytest.mark.usefixtures("cache_vazio")
def test_rotas_pesadas_usam_o_cache(client: TestClient) -> None:
    for rota in ("/votos/regioes", "/mapa/ufs", "/mapa/municipios"):
        assert client.get(rota).status_code == 200
    rotulos = {k[1] for k in deps._CACHE}
    assert {"regioes", "mapa_ufs", "mapa_municipios"} <= rotulos


def test_laudo_de_recorte_inexistente_404(client: TestClient) -> None:
    _com_modelo(client, [LAUDO_OK])
    assert client.post("/laudos", json={"nivel": "uf", "uf": "ZZ"}).status_code == 404
    r = client.post("/laudos", json={"nivel": "municipio", "uf": "AC", "municipio": 999999})
    assert r.status_code == 404


def test_health_fora_do_threadpool() -> None:
    assert asyncio.iscoroutinefunction(health)


def test_pdf_subtitulos_viram_titulos() -> None:
    md = "# T\n\n## Resumo\n\nx\n\n## Introdução\n\na <b>\n\n### Um\n\ntexto\n\n#### Dois\n\nfim"
    h = montar_html(md, Identificacao("r", "t", "s", "l", 2026, "n"), datetime.now())
    assert '<h3 id="s1-1">1.1 UM</h3>' in h
    assert '<h4 id="s1-1-1">1.1.1 Dois</h4>' in h
    assert "&lt;h3" not in h and "&lt;b&gt;" in h


def test_download_so_do_tse() -> None:
    assert _do_tse("https://cdn.tse.jus.br/estatistica/bu.zip")
    assert _do_tse("https://tse.jus.br/a.zip")
    assert not _do_tse("http://cdn.tse.jus.br/a.zip")
    assert not _do_tse("https://cdn.tse.jus.br.evil.example/a.zip")
    assert not _do_tse("https://eviltse.jus.br/a.zip")
