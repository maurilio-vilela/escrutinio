"""Baixa do CDN do TSE os arquivos de votação por seção (Presidente) do ano configurado.

Uso: uv run python scripts/download_tse.py [--forcar]
"""

import argparse
import logging

from app.core.config import get_settings
from app.etl.download import baixar_ano, baixar_bu


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--forcar", action="store_true", help="baixa mesmo se já estiver atualizado")
    ap.add_argument(
        "--bu", action="store_true", help="baixa também o Boletim de Urna (~5 GB, por UF e turno)"
    )
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for a in baixar_ano(s.ano, s.tse_url_base, s.raw_dir, forcar=args.forcar):
        estado = "reaproveitado" if a.reaproveitado else "baixado"
        print(f"{a.nome}: {a.tamanho:,} bytes, {estado}, sha256 {a.sha256[:16]}…")
    print(f"Pasta: {s.raw_dir}")
    if args.bu:
        bu = baixar_bu(s.ano, s.raw_dir / "buweb", forcar=args.forcar)
        total = sum(a.tamanho for a in bu)
        print(f"Boletim de Urna: {len(bu)} arquivos, {total / 1e9:.1f} GB em {s.raw_dir / 'buweb'}")


if __name__ == "__main__":
    main()
