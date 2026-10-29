"""Proteções para a publicação (T37): produção sem rotas de operação, laudo
com token, um laudo por vez, deduplicação, limite diário e PDF sem rede."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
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


# ------------------------------------------------ achados da auditoria (run-1)
def test_csv_nao_vaza_descritores(client: TestClient) -> None:
    """Cada exportação fecha o descritor e apaga os temporários."""
    import os

    def abertos() -> int:
        return len(os.listdir("/proc/self/fd"))

    client.get("/comparativo/secoes.csv", params={"uf": "RR"})  # aquece
    antes = abertos()
    for i in range(5):
        assert client.get("/comparativo/secoes.csv", params={"uf": "RR", "x": i}).status_code == 200
    assert abertos() <= antes


def test_csv_neutraliza_formulas() -> None:
    from app.api.routers.votos import _rotulo

    assert _rotulo(1, "=HYPERLINK(1)", None).startswith("'")
    assert _rotulo(2, "Nome\x00\n", "PT") == "Nome (PT)"


def test_bu_reprovado_no_sha512_nao_fica_na_pasta(tmp_path: Path) -> None:
    import hashlib
    import io
    import zipfile

    import httpx

    from app.etl.download import ErroDownload, baixar_bu

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("bweb_1t_XX.csv", "conteudo")
    dados = buf.getvalue()
    url = "https://cdn.tse.jus.br/estatistica/bweb_1t_XX_1.zip"

    def responder(req: httpx.Request) -> httpx.Response:
        if "package_search" in str(req.url):
            return httpx.Response(
                200,
                json={
                    "result": {"results": [{"resources": [{"url": url}, {"url": url + ".sha512"}]}]}
                },
            )
        if str(req.url).endswith(".sha512"):
            return httpx.Response(200, text=hashlib.sha512(b"outro").hexdigest() + "  x.zip")
        return httpx.Response(200, content=dados, headers={"content-length": str(len(dados))})

    with pytest.raises(ErroDownload, match="SHA-512"):
        baixar_bu(2026, tmp_path, client=httpx.Client(transport=httpx.MockTransport(responder)))
    assert list(tmp_path.glob("bweb_*.zip")) == []


def test_laudo_orfao_nao_bloqueia(tmp_path: Path) -> None:
    from app.llm.repositorio import GERACAO_MAX, RepositorioLaudos

    repo = RepositorioLaudos(tmp_path / "laudos.sqlite3")
    escopo = {"nivel": "uf", "sg_uf": "AC"}
    lid = repo.criar(escopo, "UF AC", "exe-1", "sintetico", "m", "medium", "{}")
    assert repo.existente(escopo, "exe-1") is not None  # recente: pode estar vivo
    velho = (datetime.now(UTC) - GERACAO_MAX - timedelta(minutes=1)).isoformat(timespec="seconds")
    with repo._con() as con:
        con.execute("UPDATE laudos SET criado_em = ? WHERE id = ?", [velho, lid])
    assert repo.existente(escopo, "exe-1") is None  # órfão: não bloqueia
    assert repo.reconciliar_orfaos() == 1
    assert repo.obter(lid)["status"] == "erro"  # type: ignore[index]


def test_relatorio_do_laudo_so_depois_dos_limites(
    producao: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api.routers import laudos as rotas

    chamadas = []
    original = rotas.montar_relatorio
    monkeypatch.setattr(
        rotas, "montar_relatorio", lambda *a, **k: chamadas.append(1) or original(*a, **k)
    )
    monkeypatch.setenv("ELEICOES_LAUDO_PUBLICO", "true")
    monkeypatch.setenv("ELEICOES_LAUDOS_POR_DIA", "0")
    from app.core.config import get_settings

    get_settings.cache_clear()
    _com_modelo(producao, [LAUDO_OK])
    for _ in range(3):
        assert producao.post("/laudos", json={"nivel": "uf", "uf": "RR"}).status_code == 429
    assert chamadas == []


def test_pdf_com_imagem_sai(tmp_path: Path) -> None:
    md = "# T\n\n![x](file:///etc/passwd) [link](javascript:alert(1)) texto."
    ident = Identificacao(
        responsavel="R", titulo="T", subtitulo="S", local="L", ano=2026, natureza="N"
    )
    corpo = _html_corpo(md)
    assert "<img" not in corpo and "javascript:" not in corpo
    assert gerar_pdf(md, ident, datetime(2026, 10, 29)).startswith(b"%PDF")


def test_cursor_gigante_400(client: TestClient) -> None:
    import base64

    c = base64.urlsafe_b64encode(str(2**63).encode()).decode()
    assert client.get("/comparativo/secoes", params={"cursor": c}).status_code == 400


def test_importar_a_api_nao_grava_dados(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Criar a aplicação não escreve nada; a reconciliação roda só na subida."""
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("ELEICOES_DATA_DIR", str(tmp_path / "dados"))
    get_settings.cache_clear()
    try:
        app = create_app()
        assert not (tmp_path / "dados").exists()
        with TestClient(app):  # o ciclo de vida roda aqui
            pass
        assert (tmp_path / "dados" / "laudos.sqlite3").exists()
    finally:
        get_settings.cache_clear()
