"""Camada do Boletim de Urna: horário oficial, faixa de encerramento e
biometria por seção (T33).

- fact_bu_secao: (turno, seção) com abertura e encerramento no horário
  oficial da votação, minutos após as 17h, faixa de encerramento, eleitores
  com biometria não habilitados por ela e a taxa sobre o comparecimento,
  seções agregadas à urna e se o comparecimento confere com a base.
- dim_fuso_municipio: diferença (h) entre a hora local das urnas e o horário
  oficial, deduzida da mediana da abertura (a votação abre às 8h oficiais).
"""

from __future__ import annotations

import duckdb

CHAVE = "sg_uf, cd_municipio, nr_zona, nr_secao"

# Faixas de encerramento (minutos após as 17h oficiais). A prorrogação do 2º
# turno de 2026 permitiu às seções ainda abertas funcionar até as 19h.
FAIXAS = (
    (0, "até 17h00"),
    (15, "17h01 a 17h15"),
    (59, "17h16 a 17h59"),
    (119, "18h00 a 18h59"),
)
FAIXA_FINAL = "19h00 ou depois"


def _sql_faixa(col: str) -> str:
    partes = [f"WHEN {col} < {lim + 1} THEN '{rot}'" for lim, rot in FAIXAS]
    return f"CASE WHEN {col} IS NULL THEN NULL {' '.join(partes)} ELSE '{FAIXA_FINAL}' END"


def tem_bu(con: duckdb.DuckDBPyConnection) -> bool:
    r = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'raw_bu_secao'"
    ).fetchone()
    if not (r and r[0]):
        return False
    n = con.execute("SELECT count(*) FROM raw_bu_secao").fetchone()
    return bool(n and n[0])


def construir_bu(con: duckdb.DuckDBPyConnection) -> None:
    if not tem_bu(con):
        for t in ("fact_bu_secao", "dim_fuso_municipio"):
            con.execute(f"DROP TABLE IF EXISTS {t}")
        return
    con.execute(
        """
        CREATE OR REPLACE TABLE dim_fuso_municipio AS
        WITH m AS (
            SELECT nr_turno, sg_uf, cd_municipio,
                   median(hour(dt_abertura) + minute(dt_abertura) / 60.0) AS abertura_h,
                   count(*) AS n_urnas
            FROM raw_bu_secao WHERE dt_abertura IS NOT NULL
            GROUP BY 1, 2, 3
        )
        SELECT nr_turno, sg_uf, cd_municipio,
               CASE WHEN sg_uf = 'ZZ' THEN 0 ELSE 8 - round(abertura_h) END::INTEGER AS fuso_h,
               n_urnas
        FROM m
        """
    )
    minutos = "date_diff('second', date_trunc('day', e.enc) + INTERVAL 17 HOUR, e.enc) / 60.0"
    con.execute(
        f"""
        CREATE OR REPLACE TABLE fact_bu_secao AS
        WITH b AS (
            SELECT r.*, coalesce(f.fuso_h, 0) AS fuso_h
            FROM raw_bu_secao r
            LEFT JOIN dim_fuso_municipio f USING (nr_turno, sg_uf, cd_municipio)
        ),
        e AS (
            SELECT b.*,
                   dt_abertura + to_hours(fuso_h) AS abe,
                   dt_encerramento + to_hours(fuso_h) AS enc
            FROM b
        )
        SELECT e.nr_turno, e.sg_uf, e.cd_municipio, e.nr_zona, e.nr_secao,
               e.nr_local_votacao, e.ds_tipo_urna, e.fuso_h,
               e.abe AS dt_abertura_oficial, e.enc AS dt_encerramento_oficial,
               {minutos} AS min_apos_17,
               {_sql_faixa(minutos)} AS faixa_encerramento,
               e.qt_biom_sem_hab,
               e.qt_biom_sem_hab / nullif(e.qt_comparecimento, 0) AS taxa_biom_sem_hab,
               e.ds_secoes_agregadas,
               CASE WHEN e.ds_secoes_agregadas IS NULL THEN 0
                    ELSE len(string_split(e.ds_secoes_agregadas, '/')) END AS n_agregadas,
               e.qt_aptos AS qt_aptos_bu, e.qt_comparecimento AS qt_comparecimento_bu,
               e.qt_votos_presidente,
               s.qt_comparecimento IS NOT NULL AS na_base,
               s.qt_comparecimento = e.qt_comparecimento AS comparecimento_confere
        FROM e
        LEFT JOIN fact_secao_turno s
          ON s.nr_turno = e.nr_turno AND s.sg_uf = e.sg_uf AND s.cd_municipio = e.cd_municipio
         AND s.nr_zona = e.nr_zona AND s.nr_secao = e.nr_secao
        """
    )


def conciliar_bu(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Métricas de consistência entre o BU e a base de votação."""
    if not tem_bu(con):
        return {}
    r = con.execute(
        """
        SELECT count(*), count(*) FILTER (WHERE na_base),
               count(*) FILTER (WHERE na_base AND NOT comparecimento_confere),
               count(*) FILTER (WHERE n_agregadas > 0),
               count(*) FILTER (WHERE dt_encerramento_oficial IS NULL)
        FROM fact_bu_secao
        """
    ).fetchone() or (0, 0, 0, 0, 0)
    return {
        "bu_secoes": int(r[0]),
        "bu_secoes_na_base": int(r[1]),
        "bu_comparecimento_diverge": int(r[2]),
        "bu_urnas_com_agregadas": int(r[3]),
        "bu_sem_encerramento": int(r[4]),
    }
