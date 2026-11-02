"""Executa o ETL: carga raw (T06) e, a partir da T07, camadas core e mart.

Uso:
  uv run python scripts/run_etl.py --origem fixtures   # dados sintéticos
  uv run python scripts/run_etl.py --origem tse        # dados reais em data/raw/2026
"""

import argparse
import logging
import os
import time
from pathlib import Path

import duckdb

from app.core.config import get_settings
from app.db.conexao import conectar
from app.etl.carga_raw import carregar_raw
from app.etl.modelagem import construir_modelo, escrever_relatorio
from app.geo import FonteGeo
from app.populacao import carregar_do_cache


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
    if args.pular_raw:
        with conectar(db) as con:
            _modelar(con, s.data_dir, fonte)
    else:
        # Carga completa num arquivo novo, trocado de forma atômica no final:
        # o banco fica compacto (o DuckDB não devolve espaço de tabelas
        # recriadas) e resultados estatísticos antigos não sobrevivem a dados novos.
        novo = db.with_name(db.name + ".novo")
        for f in (novo, novo.with_name(novo.name + ".wal")):
            f.unlink(missing_ok=True)
        with conectar(novo) as con:
            for r in carregar_raw(con, origem_dir, s.ano, fonte):
                print(
                    f"{r.tabela}: {r.linhas_carregadas:,} linhas de Presidente "
                    f"({r.linhas_outros_cargos:,} de outros cargos ignoradas)"
                )
            _modelar(con, s.data_dir, fonte)
            _preservar_historico(con, db)
        os.replace(novo, db)
        db.with_name(db.name + ".wal").unlink(missing_ok=True)
        print("Resultados estatísticos anteriores descartados: rode a estatística (make stats).")
    tamanho = db.stat().st_size / 1e6
    print(f"Banco: {db} ({tamanho:,.0f} MB)  |  tempo: {time.perf_counter() - t0:.1f}s")


def _modelar(con: duckdb.DuckDBPyConnection, data_dir: Path, fonte: str) -> None:
    rec = construir_modelo(con)
    md = escrever_relatorio(rec, data_dir / "reports", fonte)
    print(f"Seções: {rec.metricas['secoes_total']:,} | situações: {rec.situacoes}")
    print(f"Relatório de reconciliação: {md}")
    if fonte != "tse":
        return
    # População do IBGE (T41): só a partir do cache; baixar é `make populacao`.
    n = carregar_do_cache(con, data_dir / "raw" / "ibge", FonteGeo(data_dir / "geo"))
    if n is None:
        print("População do IBGE ainda não baixada: rode `make populacao`.")
    else:
        print(f"População do IBGE: {n:,} municípios")


def _preservar_historico(con: duckdb.DuckDBPyConnection, antigo: Path) -> None:
    """Copia `res_execucoes` do banco anterior (histórico de execuções)."""
    if not antigo.exists():
        return
    try:
        caminho = str(antigo).replace("'", "''")
        con.execute(f"ATTACH '{caminho}' AS antigo (READ_ONLY)")
    except duckdb.Error:
        return
    try:
        existe = con.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_catalog = 'antigo' AND table_name = 'res_execucoes'"
        ).fetchone()
        if existe and existe[0]:
            con.execute("CREATE TABLE res_execucoes AS SELECT * FROM antigo.res_execucoes")
    finally:
        con.execute("DETACH antigo")


if __name__ == "__main__":
    main()
