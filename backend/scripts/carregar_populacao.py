"""Baixa a população dos municípios (IBGE) e grava a comparação com os votantes (T41).

Uso:
  uv run python scripts/carregar_populacao.py            # banco real
  uv run python scripts/carregar_populacao.py --db X.duckdb
"""

import argparse
import logging
from pathlib import Path

from app.core.config import get_settings
from app.db.conexao import conectar
from app.geo import FonteGeo
from app.populacao import baixar, carregar_do_cache


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--db", type=Path, default=s.duckdb_path)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    pasta = s.data_dir / "raw" / "ibge"
    baixar(pasta)
    with conectar(args.db) as con:
        n = carregar_do_cache(con, pasta, FonteGeo(s.data_dir / "geo"))
    print(f"População gravada para {n:,} municípios em {args.db}")


if __name__ == "__main__":
    main()
