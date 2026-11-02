"""População dos municípios (IBGE) comparada a eleitores e votantes (T41).

Fontes, ambas do SIDRA/IBGE e guardadas em cache em `data/raw/ibge/`:
- Censo 2022, população residente (tabela 4709, variável 93);
- estimativa da população em 1º de julho de 2026 (tabela 6579, variável 9324).

O código do município no TSE é casado ao do IBGE pelo nome, como no mapa
(`app.geo`). A comparação é descritiva: não gera alarme. Num município em que
todos os eleitores moram, os votantes ficam bem abaixo da população, porque
menores de 16 anos não votam e parte dos eleitores se abstém.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import duckdb
import httpx

from app.geo import FonteGeo

log = logging.getLogger(__name__)

SIDRA = "https://apisidra.ibge.gov.br/values"
FONTES = {
    "censo_2022": f"{SIDRA}/t/4709/n6/all/v/93/p/2022",
    "estimativa_2026": f"{SIDRA}/t/6579/n6/all/v/9324/p/2026",
}

# Faixas de votantes do 2º turno sobre a população (maior das duas bases).
LIMITE_PARECIDO = 0.90
LIMITE_PROXIMO = 0.95


class ErroPopulacao(RuntimeError):
    """Arquivo do IBGE ausente ou em formato inesperado."""


def baixar(destino: Path, client: httpx.Client | None = None) -> dict[str, Path]:
    """Baixa as duas tabelas do SIDRA para `destino`, reaproveitando o cache."""
    destino.mkdir(parents=True, exist_ok=True)
    caminhos: dict[str, Path] = {}
    cliente = client or httpx.Client(timeout=180)
    try:
        for nome, url in FONTES.items():
            arq = destino / f"populacao_{nome}.json"
            if not arq.exists():
                r = cliente.get(url, follow_redirects=True)
                r.raise_for_status()
                ler_sidra_texto(r.text)  # valida antes de guardar
                arq.write_text(r.text, encoding="utf-8")
            caminhos[nome] = arq
    finally:
        if client is None:
            cliente.close()
    return caminhos


def ler_sidra_texto(texto: str) -> dict[str, int]:
    """Código IBGE (7 dígitos) -> população, da resposta JSON do SIDRA."""
    try:
        linhas = json.loads(texto)
        dados = {
            str(r["D1C"]): int(r["V"])
            for r in linhas[1:]  # a primeira linha é o cabeçalho
            if str(r.get("V", "")).isdigit()
        }
    except (ValueError, KeyError, TypeError, IndexError) as e:
        raise ErroPopulacao("Tabela do SIDRA em formato inesperado.") from e
    if not dados:
        raise ErroPopulacao("Tabela do SIDRA sem municípios.")
    return dados


def correspondencia(con: duckdb.DuckDBPyConnection, fonte: FonteGeo) -> dict[tuple[str, int], str]:
    """(UF, código TSE) -> código IBGE, para todos os municípios da base."""
    por_uf: dict[str, dict[int, str]] = {}
    for uf, cd, nm in con.execute(
        "SELECT sg_uf, cd_municipio, any_value(nm_municipio) FROM dim_secao "
        "WHERE sg_uf <> 'ZZ' GROUP BY ALL"
    ).fetchall():
        por_uf.setdefault(str(uf), {})[int(cd)] = str(nm)
    par: dict[tuple[str, int], str] = {}
    for uf, nomes in sorted(por_uf.items()):
        for ibge, tse in fonte.correspondencia(uf, nomes).items():
            par[(uf, tse)] = ibge
    return par


def carregar(
    con: duckdb.DuckDBPyConnection,
    censo: dict[str, int],
    estimativa: dict[str, int],
    par: dict[tuple[str, int], str],
    origem: str = "IBGE/SIDRA",
) -> int:
    """Grava `dim_populacao_municipio` e `mart_eleitores_populacao`.

    Devolve quantos municípios da base ficaram com população.
    """
    linhas = [
        (uf, tse, ibge, censo.get(ibge), estimativa.get(ibge), origem)
        for (uf, tse), ibge in sorted(par.items())
    ]
    con.execute(
        "CREATE OR REPLACE TABLE dim_populacao_municipio ("
        "sg_uf VARCHAR, cd_municipio INTEGER, cd_ibge VARCHAR, "
        "pop_censo_2022 INTEGER, pop_estimada_2026 INTEGER, fonte VARCHAR)"
    )
    if linhas:
        con.executemany("INSERT INTO dim_populacao_municipio VALUES (?, ?, ?, ?, ?, ?)", linhas)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mart_eleitores_populacao AS
        WITH t AS (
            SELECT sg_uf, cd_municipio, any_value(nm_municipio) AS nm_municipio,
                   sum(qt_aptos) FILTER (WHERE nr_turno = 1)::BIGINT AS aptos_t1,
                   sum(qt_aptos) FILTER (WHERE nr_turno = 2)::BIGINT AS aptos_t2,
                   sum(qt_comparecimento) FILTER (WHERE nr_turno = 1)::BIGINT AS votantes_t1,
                   sum(qt_comparecimento) FILTER (WHERE nr_turno = 2)::BIGINT AS votantes_t2,
                   sum(qt_validos) FILTER (WHERE nr_turno = 2)::BIGINT AS validos_t2
            FROM fact_secao_turno WHERE sg_uf <> 'ZZ'
            GROUP BY ALL
        )
        SELECT t.*, p.cd_ibge, p.pop_censo_2022, p.pop_estimada_2026,
               t.votantes_t2 / nullif(p.pop_censo_2022, 0) AS razao_censo,
               t.votantes_t2 / nullif(p.pop_estimada_2026, 0) AS razao_estimativa,
               t.aptos_t2 / nullif(p.pop_estimada_2026, 0) AS razao_aptos,
               greatest(t.votantes_t2 / nullif(p.pop_censo_2022, 0),
                        t.votantes_t2 / nullif(p.pop_estimada_2026, 0)) AS razao_max,
               CASE
                 WHEN razao_max IS NULL THEN 'sem_populacao'
                 WHEN razao_max > 1 THEN 'acima'
                 WHEN razao_max >= {LIMITE_PROXIMO} THEN 'proximo'
                 WHEN razao_max >= {LIMITE_PARECIDO} THEN 'parecido'
                 ELSE 'abaixo'
               END AS classe
        FROM t LEFT JOIN dim_populacao_municipio p USING (sg_uf, cd_municipio)
        """
    )
    r = con.execute(
        "SELECT count(*) FROM mart_eleitores_populacao WHERE classe <> 'sem_populacao'"
    ).fetchone()
    return int(r[0]) if r else 0


def carregar_do_cache(con: duckdb.DuckDBPyConnection, pasta: Path, fonte: FonteGeo) -> int | None:
    """Carrega a partir dos arquivos já baixados; `None` se ainda não há cache."""
    arquivos = {n: pasta / f"populacao_{n}.json" for n in FONTES}
    if not all(a.exists() for a in arquivos.values()):
        return None
    censo, estimativa = (ler_sidra_texto(arquivos[n].read_text(encoding="utf-8")) for n in FONTES)
    hashes = ", ".join(
        f"{n} sha256 {hashlib.sha256(a.read_bytes()).hexdigest()[:12]}" for n, a in arquivos.items()
    )
    return carregar(con, censo, estimativa, correspondencia(con, fonte), f"IBGE/SIDRA ({hashes})")
