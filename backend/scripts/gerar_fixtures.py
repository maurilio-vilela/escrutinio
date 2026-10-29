"""Gera dados sintéticos no layout do TSE com anomalias plantadas.

Uso: uv run python scripts/gerar_fixtures.py [--destino DIR] [--seed N] [--escala X]
"""

import argparse
from pathlib import Path

from app.core.config import get_settings
from app.etl.fixtures import escrever_fixtures


def main() -> None:
    padrao = get_settings().data_dir / "fixtures" / "2026"
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--destino", type=Path, default=padrao)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--escala", type=float, default=1.0)
    args = ap.parse_args()
    m = escrever_fixtures(args.destino, seed=args.seed, escala=args.escala)
    print(f"Fixtures em {args.destino}: {m['n_secoes']} seções, {len(m['anomalias'])} anomalias.")
    for a in m["anomalias"]:
        print(f"  {a['id']} [{a['tipo']}] {a['descricao']}")


if __name__ == "__main__":
    main()
