"""Dependências da API: conexão somente leitura por requisição."""

from collections.abc import Iterator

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
