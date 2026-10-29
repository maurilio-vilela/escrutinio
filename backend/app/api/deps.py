"""Dependências da API: conexão somente leitura por requisição."""

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterator
from typing import Any

import duckdb
from fastapi import HTTPException, status

from app.core.config import get_settings


def get_con() -> Iterator[duckdb.DuckDBPyConnection]:
    """Abre o banco em modo somente leitura para a duração da requisição.

    Somente leitura permite várias requisições simultâneas. Enquanto um job de
    ETL/estatística escreve no banco, a abertura falha e a API responde 503.
    """
    caminho = get_settings().duckdb_path
    if not caminho.exists():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Banco analítico ainda não foi gerado. Rode `make dados` ou "
            "`make pipeline-fixtures`.",
        )
    try:
        con = duckdb.connect(str(caminho), read_only=True)
    except duckdb.IOException as e:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Banco em uso por um processamento (ETL ou estatística). "
            "Tente novamente em instantes.",
        ) from e
    try:
        yield con
    finally:
        con.close()


def tabela_existe(con: duckdb.DuckDBPyConnection, nome: str) -> bool:
    r = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [nome]
    ).fetchone()
    return bool(r and r[0])


def exigir_tabela(con: duckdb.DuckDBPyConnection, nome: str) -> None:
    if not tabela_existe(con, nome):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"A tabela {nome} ainda não existe. Rode o motor estatístico (`make stats`).",
        )


def limitar_concorrencia(nome: str, maximo: int) -> Callable[[], Iterator[None]]:
    """Dependência que deixa no máximo `maximo` requisições da rota ao mesmo
    tempo e responde 429 às demais, para rotas pesadas (CSV completo, relatório,
    PDF) não ocuparem todos os workers."""
    vagas = threading.BoundedSemaphore(maximo)

    def dependencia() -> Iterator[None]:
        if not vagas.acquire(blocking=False):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Muitos pedidos ao mesmo tempo. Tente novamente em instantes.",
            )
        try:
            yield
        finally:
            vagas.release()

    dependencia.__name__ = f"limite_{nome}"
    return dependencia


_CACHE: OrderedDict[tuple[Hashable, ...], Any] = OrderedDict()
_CACHE_MAX = 512
_CACHE_LOCK = threading.Lock()
# Cálculos pesados (agregados das páginas) ao mesmo tempo, no processo todo,
# e quantos pedidos podem aguardar uma vaga. Quem espera ocupa um worker do
# threadpool: a fila é curta para nunca prender os 40 workers (auditoria run-2).
_CALCULO = threading.BoundedSemaphore(3)
_ESPERA = threading.BoundedSemaphore(6)
_ESPERA_S = 10


def _ocupado() -> HTTPException:
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Muitos pedidos ao mesmo tempo. Tente novamente em instantes.",
        headers={"Retry-After": "5"},
    )


def _vaga_de_calculo() -> None:
    """Pega uma vaga de cálculo. Sem vaga livre, entra na fila curta; com a
    fila cheia (ou depois de `_ESPERA_S`), responde 503 na hora."""
    if _CALCULO.acquire(blocking=False):
        return
    if not _ESPERA.acquire(blocking=False):
        raise _ocupado()
    try:
        if not _CALCULO.acquire(timeout=_ESPERA_S):
            raise _ocupado()
    finally:
        _ESPERA.release()


def recorte_existe(
    con: duckdb.DuckDBPyConnection,
    uf: str | None = None,
    municipio: int | None = None,
    zona: int | None = None,
) -> bool:
    """O recorte tem ao menos uma seção? Recortes inventados não entram no
    cache: senão qualquer um enche o LRU com chaves novas e expulsa as úteis."""
    if uf is None and municipio is None and zona is None:
        return True
    clausulas, params = [], []
    for coluna, valor in (("sg_uf", uf), ("cd_municipio", municipio), ("nr_zona", zona)):
        if valor is not None:
            clausulas.append(f"{coluna} = ?")
            params.append(valor)
    r = con.execute(
        f"SELECT 1 FROM dim_secao WHERE {' AND '.join(clausulas)} LIMIT 1", params
    ).fetchone()
    return r is not None


def calculo_limitado[T](chave: tuple[Hashable, ...] | None, calcular: Callable[[], T]) -> T:
    """Roda um agregado pesado com teto global de concorrência e, quando há
    `chave`, guarda o resultado até a base mudar (a chave inclui a versão do
    arquivo DuckDB). Quem acerta o cache não espera; quem calcula pega uma
    vaga ou espera numa fila curta, e recebe 503 quando ela está cheia."""
    versao = get_settings().duckdb_path.stat().st_mtime_ns
    k = (versao, *chave) if chave is not None else None
    if k is not None:
        with _CACHE_LOCK:
            if k in _CACHE:
                _CACHE.move_to_end(k)
                return _CACHE[k]  # type: ignore[no-any-return]
    _vaga_de_calculo()
    try:
        valor = calcular()
    finally:
        _CALCULO.release()
    if k is not None:
        with _CACHE_LOCK:
            _CACHE[k] = valor
            while len(_CACHE) > _CACHE_MAX:
                _CACHE.popitem(last=False)
    return valor
