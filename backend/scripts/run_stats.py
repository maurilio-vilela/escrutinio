"""Executa o motor estatístico e grava o relatório nacional em data/reports.

Uso:
  uv run python scripts/run_stats.py --origem fixtures
  uv run python scripts/run_stats.py --origem tse
"""

import argparse
import logging
import time
from pathlib import Path

from app.core.config import get_settings
from app.db.conexao import conectar
from app.stats.runner import executar, montar_relatorio


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--origem", choices=["fixtures", "tse"], default="tse")
    ap.add_argument("--top", type=int, default=20, help="anomalias por módulo no relatório")
    ap.add_argument("--db", type=Path, default=None, help="arquivo DuckDB (padrão: pela origem)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    db = args.db or (s.fixtures_duckdb_path if args.origem == "fixtures" else s.duckdb_path)
    fonte = "sintetico" if args.origem == "fixtures" else "tse"

    t0 = time.perf_counter()
    with conectar(db) as con:
        exec_id = executar(con, s)
        rel = montar_relatorio(con, top_n=args.top)
    destino = s.data_dir / "reports" / f"relatorio_{fonte}_brasil.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(rel.model_dump_json(indent=2), encoding="utf-8")
    r = rel.resumo
    print(f"Execução {exec_id} em {time.perf_counter() - t0:.1f}s")
    print(
        f"Anomalias: dígitos {r.digitos.anomalias}, repetições {r.repeticoes.anomalias}, "
        f"deltas {r.deltas.anomalias}; prováveis agregações {r.secoes_provavel_agregacao}"
    )
    print(f"Relatório: {destino}")


if __name__ == "__main__":
    main()
