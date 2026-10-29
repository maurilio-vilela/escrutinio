"""Testes do downloader do TSE com servidor HTTP simulado (T04)."""

import io
import zipfile
from pathlib import Path

import httpx
import pytest

from app.etl.download import ErroDownload, baixar_ano


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("x.csv", "a;b\n1;2\n")
    return buf.getvalue()


CONTEUDO = _zip_bytes()


def _servidor(falhas: dict[str, int] | None = None, status: int = 200) -> httpx.MockTransport:
    falhas = dict(falhas or {})
    chamadas: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        chamadas.append(f"{req.method} {req.url.path}")
        if status != 200:
            return httpx.Response(status)
        chave = req.url.path
        if falhas.get(chave, 0) > 0 and req.method == "GET":
            falhas[chave] -= 1
            return httpx.Response(503)
        headers = {"content-length": str(len(CONTEUDO)), "last-modified": "Mon, 26 Oct 2026"}
        if req.method == "HEAD":
            return httpx.Response(200, headers=headers)
        return httpx.Response(200, headers=headers, content=CONTEUDO)

    t = httpx.MockTransport(handler)
    t.chamadas = chamadas  # type: ignore[attr-defined]
    return t


def test_baixa_e_registra_manifesto(tmp_path: Path) -> None:
    t = _servidor()
    r = baixar_ano(2026, "https://cdn.exemplo/odsele", tmp_path, httpx.Client(transport=t))
    assert [a.nome for a in r] == [
        "votacao_secao_2026_BR.zip",
        "detalhe_votacao_secao_2026.zip",
        "consulta_cand_2026.zip",
    ]
    assert all(not a.reaproveitado and len(a.sha256) == 64 for a in r)
    assert (tmp_path / "manifesto_download.json").exists()
    assert not list(tmp_path.glob("*.part"))


def test_cache_evita_novo_download(tmp_path: Path) -> None:
    baixar_ano(2026, "https://x/o", tmp_path, httpx.Client(transport=_servidor()))
    t = _servidor()
    r = baixar_ano(2026, "https://x/o", tmp_path, httpx.Client(transport=t))
    assert all(a.reaproveitado for a in r)
    assert not any(c.startswith("GET") for c in t.chamadas)  # type: ignore[attr-defined]


def test_tenta_novamente_em_erro_5xx(tmp_path: Path) -> None:
    t = _servidor(falhas={"/o/votacao_secao/votacao_secao_2026_BR.zip": 2})
    r = baixar_ano(2026, "https://x/o", tmp_path, httpx.Client(transport=t), espera=0)
    assert r[0].tamanho == len(CONTEUDO)


def test_404_explica_o_que_fazer(tmp_path: Path) -> None:
    with pytest.raises(ErroDownload, match="ELEICOES_TSE_URL_BASE"):
        baixar_ano(2026, "https://x/o", tmp_path, httpx.Client(transport=_servidor(status=404)))


def test_candidaturas_sao_opcionais_no_download(tmp_path: Path) -> None:
    base = _servidor()

    def handler(req: httpx.Request) -> httpx.Response:
        if "consulta_cand" in req.url.path:
            return httpx.Response(404)
        return base.handle_request(req)

    r = baixar_ano(
        2026, "https://x/o", tmp_path, httpx.Client(transport=httpx.MockTransport(handler))
    )
    assert [a.nome for a in r] == ["votacao_secao_2026_BR.zip", "detalhe_votacao_secao_2026.zip"]
