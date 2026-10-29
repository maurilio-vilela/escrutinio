"""Download dos arquivos de votação por seção do TSE (T04) e das candidaturas (T26).

- URL base configurável (`ELEICOES_TSE_URL_BASE`).
- Cache: não baixa de novo se o arquivo local tem o mesmo tamanho e a mesma
  data de modificação informados pelo servidor.
- Novas tentativas com espera crescente para falhas de rede e erros 5xx.
- Integridade: confere o tamanho e abre o zip; grava SHA-256 em
  `manifesto_download.json` ao lado dos arquivos.
"""

from __future__ import annotations

import functools
import json
import logging
import time
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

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
    verificar: Callable[[Path], None] | None = None,
) -> ArquivoBaixado:
    """Baixa `url` para `destino`. `verificar` (por exemplo, o SHA-512 do TSE)
    roda no arquivo parcial, antes de ele ganhar o nome final: um arquivo
    reprovado nunca fica com um nome que a ETL carrega."""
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
    if verificar is not None:
        try:
            verificar(parcial)
        except BaseException:
            parcial.unlink(missing_ok=True)
            raise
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


# --------------------------------------------------------------- Boletim de Urna
PORTAL_CKAN = "https://dadosabertos.tse.jus.br/api/3/action/package_search"


def arquivos_bu(ano: int, client: httpx.Client) -> list[tuple[str, str, str | None]]:
    """(nome, url do zip, url do .sha512) do Boletim de Urna por UF e turno,
    listados pelo portal de dados abertos (os nomes trazem data e hora de
    geração, então não dá para montá-los de antemão)."""
    r = client.get(PORTAL_CKAN, params={"fq": f"name:resultados-{ano}-boletim-de-urna"})
    r.raise_for_status()
    pacotes = r.json()["result"]["results"]
    if not pacotes:
        raise ErroDownload(f"O portal do TSE não lista o Boletim de Urna de {ano}.")
    urls = [str(x["url"]) for x in pacotes[0]["resources"]]
    hashes = {u.removesuffix(".sha512") for u in urls if u.endswith(".sha512")}
    zips = [u for u in urls if u.endswith(".zip")]
    fora = [u for u in zips if not _do_tse(u)]
    if fora:
        log.warning("Ignorados %d arquivos do BU fora de https://*.tse.jus.br", len(fora))
    if zips and len(fora) == len(zips):
        raise ErroDownload("O portal do TSE listou o Boletim de Urna fora do domínio do TSE.")
    return [
        (u.rsplit("/", 1)[-1], u, f"{u}.sha512" if u in hashes else None)
        for u in zips
        if _do_tse(u)
    ]


def _do_tse(url: str) -> bool:
    """Só baixa por https de um host do TSE: o .sha512 vem da mesma origem do
    zip, então a confiança está toda no TLS do TSE."""
    partes = urlsplit(url)
    host = partes.hostname or ""
    return partes.scheme == "https" and (host == "tse.jus.br" or host.endswith(".tse.jus.br"))


def _conferir_sha512(client: httpx.Client, url_hash: str, arquivo: Path) -> None:
    import hashlib

    r = client.get(url_hash, follow_redirects=True)
    r.raise_for_status()
    esperado = r.text.split()[0].strip().lower()
    h = hashlib.sha512()
    with arquivo.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    if h.hexdigest() != esperado:
        raise ErroDownload(
            f"{arquivo.name.removesuffix('.part')}: SHA-512 não confere com o publicado pelo TSE"
        )


def baixar_bu(
    ano: int, destino: Path, client: httpx.Client | None = None, forcar: bool = False
) -> list[ArquivoBaixado]:
    """Baixa o Boletim de Urna (BU na Web) de todas as UFs e turnos para
    `destino`, conferindo cada zip contra o SHA-512 publicado pelo TSE."""
    destino.mkdir(parents=True, exist_ok=True)
    manifesto = _ler_manifesto(destino)
    proprio = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(60.0, read=600.0))
    try:
        resultado = []
        for nome, url, url_hash in arquivos_bu(ano, client):
            if url_hash is None:
                raise ErroDownload(f"{nome}: o TSE não publicou o SHA-512 deste arquivo")
            item = baixar_arquivo(
                client,
                url,
                destino / nome,
                manifesto,
                forcar=forcar,
                verificar=functools.partial(_conferir_sha512, client, url_hash),
            )
            dados = asdict(item)
            dados.pop("reaproveitado")
            manifesto[nome] = dados
            _gravar_manifesto(destino, manifesto)
            resultado.append(item)
            log.info("%s: %s bytes", nome, f"{item.tamanho:,}")
        return resultado
    finally:
        if proprio:
            client.close()
