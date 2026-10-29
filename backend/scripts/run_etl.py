"""Executa o ETL: carga raw (T06) e, a partir da T07, camadas core e mart.

Uso:
  uv run python scripts/run_etl.py --origem fixtures   # dados sintéticos
  uv run python scripts/run_etl.py --origem tse        # dados reais em data/raw/2026
"""

import argparse
import logging
import time
from pathlib import Path

from app.core.config import get_settings
from app.db.conexao import conectar
from app.etl.carga_raw import carregar_raw
from app.etl.modelagem import construir_modelo, escrever_relatorio


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--origem", choices=["fixtures", "tse"], default="tse")
    ap.add_argument("--db", type=Path, default=None, help="arquivo DuckDB de destino")
    ap.add_argument("--dir", type=Path, default=None, help="pasta com os .zip")
    ap.add_argument("--pular-raw", action="store_true", help="reconstrói só core/mart")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.origem == "fixtures":
        origem_dir, db, fonte = s.fixtures_dir, s.fixtures_duckdb_path, "sintetico"
    else:
        origem_dir, db, fonte = s.raw_dir, s.duckdb_path, "tse"
    origem_dir = args.dir or origem_dir
    db = args.db or db

    t0 = time.perf_counter()
    with conectar(db) as con:
        if not args.pular_raw:
            for r in carregar_raw(con, origem_dir, s.ano, fonte):
                print(
                    f"{r.tabela}: {r.linhas_carregadas:,} linhas de Presidente "
                    f"({r.linhas_outros_cargos:,} de outros cargos ignoradas)"
                )
        rec = construir_modelo(con)
        md = escrever_relatorio(rec, s.data_dir / "reports", fonte)
        print(f"Seções: {rec.metricas['secoes_total']:,} | situações: {rec.situacoes}")
        print(f"Relatório de reconciliação: {md}")
    print(f"Banco: {db}  |  tempo: {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
