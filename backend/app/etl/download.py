"""Download dos arquivos de votação por seção do TSE (T04) e das candidaturas (T26).

- URL base configurável (`ELEICOES_TSE_URL_BASE`).
- Cache: não baixa de novo se o arquivo local tem o mesmo tamanho e a mesma
  data de modificação informados pelo servidor.
- Novas tentativas com espera crescente para falhas de rede e erros 5xx.
- Integridade: confere o tamanho e abre o zip; grava SHA-256 em
  `manifesto_download.json` ao lado dos arquivos.
"""

from __future__ import annotations

import json
import logging
import time
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.etl.carga_raw import sha256_arquivo
from app.etl.layout import nome_zip_candidatos, nome_zip_detalhe, nome_zip_votacao

log = logging.getLogger(__name__)
MANIFESTO = "manifesto_download.json"


class ErroDownload(RuntimeError):
    """Falha definitiva ao baixar um arquivo do TSE."""


@dataclass
class ArquivoBaixado:
    nome: str
    url: str
    tamanho: int
    last_modified: str | None
    sha256: str
    baixado_em: str
    reaproveitado: bool


def arquivos_do_ano(ano: int, url_base: str) -> list[tuple[str, str]]:
    base = url_base.rstrip("/")
    return [
        (nome_zip_votacao(ano), f"{base}/votacao_secao/{nome_zip_votacao(ano)}"),
        (nome_zip_detalhe(ano), f"{base}/detalhe_votacao_secao/{nome_zip_detalhe(ano)}"),
        (nome_zip_candidatos(ano), f"{base}/consulta_cand/{nome_zip_candidatos(ano)}"),
    ]


def _ler_manifesto(destino: Path) -> dict[str, dict[str, object]]:
    p = destino / MANIFESTO
    if not p.exists():
        return {}
    dados: dict[str, dict[str, object]] = json.loads(p.read_text(encoding="utf-8"))
    return dados


def _gravar_manifesto(destino: Path, itens: dict[str, dict[str, object]]) -> None:
    (destino / MANIFESTO).write_text(
        json.dumps(itens, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _com_tentativas[T](func: Callable[[], T], tentativas: int, espera: float) -> T:
    ultimo: Exception | None = None
    for i in range(1, tentativas + 1):
        try:
            return func()
        except httpx.HTTPStatusError as e:
            if e.response.status_code < 500:
                raise
            ultimo = e
        except httpx.TransportError as e:
            ultimo = e
        log.warning("Tentativa %d/%d falhou: %s", i, tentativas, ultimo)
        if i < tentativas:
            time.sleep(espera * 2 ** (i - 1))
    raise ErroDownload(f"Falha após {tentativas} tentativas: {ultimo}")


def baixar_arquivo(
    client: httpx.Client,
    url: str,
    destino: Path,
    manifesto: dict[str, dict[str, object]],
    tentativas: int = 3,
    espera: float = 2.0,
    forcar: bool = False,
) -> ArquivoBaixado:
    nome = destino.name

    def cabecalho() -> httpx.Response:
        r = client.head(url, follow_redirects=True)
        r.raise_for_status()
        return r

    try:
        head = _com_tentativas(cabecalho, tentativas, espera)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise ErroDownload(
                f"{url} não encontrado (404). O TSE pode ter mudado o caminho ou ainda não "
                "publicou o arquivo. Ajuste ELEICOES_TSE_URL_BASE ou ELEICOES_ANO."
            ) from e
        raise ErroDownload(f"{url}: HTTP {e.response.status_code}") from e

    tamanho = int(head.headers.get("content-length", -1))
    last_mod = head.headers.get("last-modified")
    anterior = manifesto.get(nome)
    if (
        not forcar
        and destino.exists()
        and destino.stat().st_size == tamanho
        and anterior is not None
        and anterior.get("last_modified") == last_mod
    ):
        log.info("%s já está atualizado (%s bytes); download pulado", nome, f"{tamanho:,}")
        return ArquivoBaixado(
            nome=nome,
            url=str(anterior.get("url", url)),
            tamanho=tamanho,
            last_modified=last_mod,
            sha256=str(anterior.get("sha256", "")),
            baixado_em=str(anterior.get("baixado_em", "")),
            reaproveitado=True,
        )

    parcial = destino.with_suffix(destino.suffix + ".part")

    def baixar() -> None:
        with client.stream("GET", url, follow_redirects=True) as r:
            r.raise_for_status()
            with parcial.open("wb") as f:
                for bloco in r.iter_bytes(1 << 20):
                    f.write(bloco)

    log.info("Baixando %s (%s bytes)", url, f"{tamanho:,}")
    _com_tentativas(baixar, tentativas, espera)

    recebido = parcial.stat().st_size
    if tamanho >= 0 and recebido != tamanho:
        parcial.unlink(missing_ok=True)
        raise ErroDownload(f"{nome}: recebidos {recebido} bytes, esperados {tamanho}")
    if not zipfile.is_zipfile(parcial):
        parcial.unlink(missing_ok=True)
        raise ErroDownload(f"{nome}: o arquivo recebido não é um zip válido")
    parcial.replace(destino)

    item = ArquivoBaixado(
        nome=nome,
        url=url,
        tamanho=recebido,
        last_modified=last_mod,
        sha256=sha256_arquivo(destino),
        baixado_em=datetime.now(UTC).isoformat(timespec="seconds"),
        reaproveitado=False,
    )
    return item


def baixar_ano(
    ano: int,
    url_base: str,
    destino: Path,
    client: httpx.Client | None = None,
    forcar: bool = False,
    espera: float = 2.0,
) -> list[ArquivoBaixado]:
    destino.mkdir(parents=True, exist_ok=True)
    manifesto = _ler_manifesto(destino)
    proprio = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(60.0, read=300.0))
    try:
        resultado = []
        opcionais = {nome_zip_candidatos(ano)}
        for nome, url in arquivos_do_ano(ano, url_base):
            try:
                item = baixar_arquivo(
                    client, url, destino / nome, manifesto, forcar=forcar, espera=espera
                )
            except ErroDownload as e:
                if nome not in opcionais:
                    raise
                log.warning("%s indisponível (%s); partidos aparecerão pelo número", nome, e)
                continue
            dados = asdict(item)
            dados.pop("reaproveitado")
            manifesto[nome] = dados
            _gravar_manifesto(destino, manifesto)
            resultado.append(item)
        return resultado
    finally:
        if proprio:
            client.close()
