"""Baixa do CDN do TSE os arquivos de votação por seção (Presidente) do ano configurado.

Uso: uv run python scripts/download_tse.py [--forcar]
"""

import argparse
import logging

from app.core.config import get_settings
from app.etl.download import baixar_ano


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--forcar", action="store_true", help="baixa mesmo se já estiver atualizado")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for a in baixar_ano(s.ano, s.tse_url_base, s.raw_dir, forcar=args.forcar):
        estado = "reaproveitado" if a.reaproveitado else "baixado"
        print(f"{a.nome}: {a.tamanho:,} bytes, {estado}, sha256 {a.sha256[:16]}…")
    print(f"Pasta: {s.raw_dir}")


if __name__ == "__main__":
    main()
