"""Auxiliares de consulta: filtros parametrizados, paginação e conversão de linhas."""

from __future__ import annotations

import base64
import binascii
import math
from typing import Any

import duckdb
from fastapi import HTTPException, status


class Filtros:
    """Acumula cláusulas `coluna op ?` com parâmetros vinculados (nunca interpolados)."""

    def __init__(self) -> None:
        self.clausulas: list[str] = []
        self.params: list[Any] = []

    def igual(self, coluna: str, valor: Any) -> Filtros:
        if valor is not None:
            self.clausulas.append(f"{coluna} = ?")
            self.params.append(valor)
        return self

    def condicao(self, sql: str, *valores: Any) -> Filtros:
        self.clausulas.append(sql)
        self.params.extend(valores)
        return self

    @property
    def where(self) -> str:
        return "WHERE " + " AND ".join(self.clausulas) if self.clausulas else ""


# Maior deslocamento aceito: muito acima do total de seções, abaixo do limite do DuckDB.
OFFSET_MAX = 10_000_000


def ler_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        offset = int(base64.urlsafe_b64decode(cursor.encode()).decode())
    except (ValueError, binascii.Error, UnicodeDecodeError) as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Cursor inválido.") from e
    if not 0 <= offset <= OFFSET_MAX:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Cursor inválido.")
    return offset


def gerar_cursor(offset: int, limite: int, total: int) -> str | None:
    prox = offset + limite
    return base64.urlsafe_b64encode(str(prox).encode()).decode() if prox < total else None


def _limpar(v: Any) -> Any:
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def linhas(
    con: duckdb.DuckDBPyConnection,
    sql: str,
    params: list[Any] | dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description or []]
    return [{c: _limpar(v) for c, v in zip(cols, r, strict=True)} for r in cur.fetchall()]


def paginar(
    con: duckdb.DuckDBPyConnection,
    select: str,
    tabela: str,
    filtros: Filtros,
    ordem: str,
    limite: int,
    cursor: str | None,
) -> tuple[list[dict[str, Any]], int, str | None]:
    offset = ler_cursor(cursor)
    r = con.execute(f"SELECT count(*) FROM {tabela} {filtros.where}", filtros.params).fetchone()
    total = int(r[0]) if r else 0
    itens = linhas(
        con,
        f"SELECT {select} FROM {tabela} {filtros.where} ORDER BY {ordem} LIMIT ? OFFSET ?",
        [*filtros.params, limite, offset],
    )
    return itens, total, gerar_cursor(offset, limite, total)
