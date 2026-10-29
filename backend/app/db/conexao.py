"""Conexões com o banco analítico DuckDB."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb


@contextmanager
def conectar(caminho: Path, somente_leitura: bool = False) -> Iterator[duckdb.DuckDBPyConnection]:
    """Abre o arquivo DuckDB. Para escrita, cria a pasta se necessário."""
    if not somente_leitura:
        caminho.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(caminho), read_only=somente_leitura)
    try:
        yield con
    finally:
        con.close()
