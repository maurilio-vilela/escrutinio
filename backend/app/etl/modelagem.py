"""Camadas core e mart no DuckDB e relatório de reconciliação (T07).

Chave composta de seção em todas as tabelas: (sg_uf, cd_municipio, nr_zona, nr_secao).

Core
- dim_votavel       votáveis por turno (candidato, branco, nulo), totais, finalistas e
                    partido (de `raw_candidatura`, quando carregada)
- fact_secao_turno  uma linha por (turno, seção): aptos, comparecimento, válidos...
- fact_votos        votos por (turno, seção, votável) com os ZEROS recompostos
- dim_secao         uma linha por seção: presença e aptos nos dois turnos, situação

Mart
- mart_secao_cruzada     1º x 2º turno lado a lado, com deltas
- mart_finalistas_secao  votos e share dos finalistas nos dois turnos
- mart_votos_wide        (turno, seção) com uma coluna por votável
- mart_votos_municipio   votos por (turno, município, votável) e válidos do município
- mart_comparativo_secao 1º x 2º turno por seção: abstenções, brancos, nulos e
                         votos de cada candidato, com as diferenças e o balanço das
                         fontes do ganho dos finalistas (T26)

Situação da seção (`situacao_reconciliacao` em dim_secao):
- 'normal'               presente nos dois turnos, aptos estáveis, instalada
- 'ausente_t1'/'ausente_t2'  só existe em um turno (padrão de agregação)
- 'nao_instalada'        não instalada em algum turno (seção agregada a outra)
- 'hospedeira_agregacao' aptos sobem e há seção ausente/não instalada no mesmo local
- 'aptos_divergentes'    aptos mudam além da tolerância sem explicação no local
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb

from app.etl.layout import NR_VOTAVEL_BRANCO, NR_VOTAVEL_NULO

log = logging.getLogger(__name__)

CHAVE = "sg_uf, cd_municipio, nr_zona, nr_secao"

# Calibrado nos dados reais de 2026 (ver docs/entregas/T06.md): 99,95% das
# seções variam até 10 aptos entre turnos.
TOLERANCIA_APTOS_ABS = 10
TOLERANCIA_APTOS_REL = 0.05


@dataclass(frozen=True)
class Reconciliacao:
    metricas: dict[str, int]
    situacoes: dict[str, int]

    def como_dict(self) -> dict[str, Any]:
        return {"metricas": self.metricas, "situacoes": self.situacoes}


def _sql_core(con: duckdb.DuckDBPyConnection) -> None:
    b, n = NR_VOTAVEL_BRANCO, NR_VOTAVEL_NULO

    con.execute(
        f"""
        CREATE OR REPLACE TABLE dim_votavel AS
        WITH t AS (
            SELECT nr_turno, nr_votavel, any_value(nm_votavel) AS nm_votavel,
                   sum(qt_votos)::BIGINT AS qt_votos_total
            FROM raw_votacao_secao GROUP BY ALL
        )
        SELECT nr_turno, nr_votavel, nm_votavel,
               CASE nr_votavel WHEN {b} THEN 'branco' WHEN {n} THEN 'nulo'
                    ELSE 'candidato' END AS tipo,
               qt_votos_total,
               CASE WHEN nr_votavel NOT IN ({b}, {n}) THEN qt_votos_total
                    / sum(qt_votos_total) FILTER (WHERE nr_votavel NOT IN ({b}, {n}))
                      OVER (PARTITION BY nr_turno) END AS share_validos,
               nr_votavel IN (SELECT nr_votavel FROM raw_votacao_secao
                              WHERE nr_turno = 2 AND nr_votavel NOT IN ({b}, {n}))
                   AND nr_votavel NOT IN ({b}, {n}) AS finalista
        FROM t ORDER BY nr_turno, qt_votos_total DESC
        """
    )

    _partidos(con)

    # Detalhe é a fonte de presença e de aptos; votos são a fonte dos válidos.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE fact_secao_turno AS
        WITH d AS (
            SELECT nr_turno, {CHAVE},
                   any_value(nm_municipio) AS nm_municipio,
                   any_value(nr_local_votacao) AS nr_local_votacao,
                   any_value(nm_local_votacao) AS nm_local_votacao,
                   count(*) AS n_linhas_detalhe,
                   any_value(qt_aptos) AS qt_aptos,
                   any_value(qt_comparecimento) AS qt_comparecimento,
                   any_value(qt_abstencoes) AS qt_abstencoes,
                   any_value(st_secao_instalada) AS st_secao_instalada,
                   any_value(st_secao_anulada) AS st_secao_anulada,
                   any_value(ds_origem_voto) AS ds_origem_voto,
                   any_value(ds_modelo_urna) AS ds_modelo_urna,
                   any_value(dt_recebimento_bu) AS dt_recebimento_bu
            FROM raw_detalhe_votacao_secao GROUP BY ALL
        ),
        v AS (
            SELECT nr_turno, {CHAVE},
                   any_value(nm_municipio) AS nm_municipio_v,
                   any_value(nr_local_votacao) AS nr_local_votacao_v,
                   sum(qt_votos) AS qt_total_votos,
                   coalesce(sum(qt_votos) FILTER (WHERE nr_votavel NOT IN ({b}, {n})), 0)
                       AS qt_validos,
                   coalesce(sum(qt_votos) FILTER (WHERE nr_votavel = {b}), 0) AS qt_brancos,
                   coalesce(sum(qt_votos) FILTER (WHERE nr_votavel = {n}), 0) AS qt_nulos
            FROM raw_votacao_secao GROUP BY ALL
        )
        SELECT nr_turno, {CHAVE},
               coalesce(d.nm_municipio, v.nm_municipio_v) AS nm_municipio,
               coalesce(d.nr_local_votacao, v.nr_local_votacao_v) AS nr_local_votacao,
               d.nm_local_votacao,
               d.qt_aptos,
               coalesce(d.qt_comparecimento, v.qt_total_votos, 0) AS qt_comparecimento,
               d.qt_abstencoes,
               coalesce(v.qt_validos, 0) AS qt_validos,
               coalesce(v.qt_brancos, 0) AS qt_brancos,
               coalesce(v.qt_nulos, 0) AS qt_nulos,
               coalesce(v.qt_total_votos, 0) AS qt_total_votos,
               d.qt_abstencoes / nullif(d.qt_aptos, 0) AS taxa_abstencao,
               (coalesce(v.qt_brancos, 0) + coalesce(v.qt_nulos, 0))
                   / nullif(coalesce(d.qt_comparecimento, v.qt_total_votos), 0)
                   AS taxa_brancos_nulos,
               coalesce(d.qt_comparecimento, v.qt_total_votos) / nullif(d.qt_aptos, 0)
                   AS taxa_comparecimento,
               coalesce(d.st_secao_instalada, 'Sim') AS st_secao_instalada,
               d.st_secao_anulada, d.ds_origem_voto, d.ds_modelo_urna, d.dt_recebimento_bu,
               d.nr_turno IS NOT NULL AS tem_detalhe,
               v.nr_turno IS NOT NULL AS tem_votos,
               coalesce(d.n_linhas_detalhe, 0) AS n_linhas_detalhe
        FROM d FULL OUTER JOIN v USING (nr_turno, {CHAVE})
        """
    )

    # Zeros recompostos: toda seção do turno x todo votável do turno.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE fact_votos AS
        SELECT s.nr_turno, s.sg_uf, s.cd_municipio, s.nr_zona, s.nr_secao,
               dv.nr_votavel, coalesce(r.qt_votos, 0) AS qt_votos
        FROM fact_secao_turno s
        JOIN dim_votavel dv ON dv.nr_turno = s.nr_turno
        LEFT JOIN (
            SELECT nr_turno, {CHAVE}, nr_votavel, sum(qt_votos) AS qt_votos
            FROM raw_votacao_secao GROUP BY ALL
        ) r ON r.nr_turno = s.nr_turno AND r.sg_uf = s.sg_uf
           AND r.cd_municipio = s.cd_municipio AND r.nr_zona = s.nr_zona
           AND r.nr_secao = s.nr_secao AND r.nr_votavel = dv.nr_votavel
        ORDER BY s.nr_turno, s.sg_uf, s.cd_municipio, s.nr_zona, s.nr_secao, dv.nr_votavel
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE dim_secao AS
        WITH p AS (
            SELECT {CHAVE},
                   any_value(nm_municipio) AS nm_municipio,
                   any_value(nr_local_votacao) FILTER (WHERE nr_turno = 1) AS local_t1,
                   any_value(nr_local_votacao) FILTER (WHERE nr_turno = 2) AS local_t2,
                   bool_or(nr_turno = 1) AS presente_t1,
                   bool_or(nr_turno = 2) AS presente_t2,
                   any_value(qt_aptos) FILTER (WHERE nr_turno = 1) AS aptos_t1,
                   any_value(qt_aptos) FILTER (WHERE nr_turno = 2) AS aptos_t2,
                   bool_or(st_secao_instalada = 'Não') AS nao_instalada,
                   bool_or(st_secao_anulada = 'Sim') AS anulada
            FROM fact_secao_turno GROUP BY ALL
        ),
        q AS (
            SELECT *, coalesce(local_t1, local_t2) AS nr_local_votacao,
                   aptos_t2 - aptos_t1 AS delta_aptos,
                   abs(aptos_t2 - aptos_t1) > greatest({TOLERANCIA_APTOS_ABS},
                       {TOLERANCIA_APTOS_REL} * greatest(aptos_t1, aptos_t2)) AS aptos_fora
            FROM p
        ),
        locais_com_agregada AS (
            SELECT DISTINCT sg_uf, cd_municipio, nr_zona, nr_local_votacao
            FROM q WHERE NOT presente_t1 OR NOT presente_t2 OR nao_instalada
        )
        SELECT q.sg_uf, q.cd_municipio, q.nr_zona, q.nr_secao, q.nm_municipio,
               q.nr_local_votacao, q.presente_t1, q.presente_t2, q.aptos_t1, q.aptos_t2,
               q.delta_aptos, q.nao_instalada, q.anulada,
               CASE
                   WHEN NOT q.presente_t1 THEN 'ausente_t1'
                   WHEN NOT q.presente_t2 THEN 'ausente_t2'
                   WHEN q.nao_instalada THEN 'nao_instalada'
                   WHEN q.aptos_fora AND l.nr_local_votacao IS NOT NULL
                       THEN 'hospedeira_agregacao'
                   WHEN q.aptos_fora THEN 'aptos_divergentes'
                   ELSE 'normal'
               END AS situacao_reconciliacao,
               q.sg_uf = 'ZZ' AS exterior
        FROM q LEFT JOIN locais_com_agregada l
          ON l.sg_uf = q.sg_uf AND l.cd_municipio = q.cd_municipio
         AND l.nr_zona = q.nr_zona AND l.nr_local_votacao = q.nr_local_votacao
        """
    )


def _partidos(con: duckdb.DuckDBPyConnection) -> None:
    """Acrescenta partido e nome de urna a `dim_votavel`.

    A ligação usa o SQ_CANDIDATO da votação (o mesmo número pode ter duas
    candidaturas, como numa substituição) e, sem ele, o número do candidato.
    Sem `raw_candidatura`, as colunas existem e ficam nulas.
    """
    r = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'raw_candidatura'"
    ).fetchone()
    if not (r and r[0]):
        con.execute(
            "CREATE OR REPLACE TABLE dim_votavel AS SELECT *, "
            "NULL::VARCHAR AS nm_urna, NULL::INTEGER AS nr_partido, "
            "NULL::VARCHAR AS sg_partido, NULL::VARCHAR AS nm_partido, "
            "NULL::VARCHAR AS ds_coligacao FROM dim_votavel"
        )
        return
    con.execute(
        """
        CREATE OR REPLACE TABLE dim_votavel AS
        WITH sq AS (
            SELECT nr_turno, nr_votavel, any_value(sq_candidato) AS sq
            FROM raw_votacao_secao GROUP BY ALL
        ),
        c AS (
            SELECT v.nr_turno, v.nr_votavel, rc.*,
                   row_number() OVER (
                       PARTITION BY v.nr_turno, v.nr_votavel
                       ORDER BY rc.sq_candidato = sq.sq DESC NULLS LAST,
                                rc.nr_turno = v.nr_turno DESC
                   ) AS rk
            FROM dim_votavel v JOIN sq USING (nr_turno, nr_votavel)
            JOIN raw_candidatura rc ON rc.nr_candidato = v.nr_votavel
            WHERE v.tipo = 'candidato'
        )
        SELECT v.*, c.nm_urna_candidato AS nm_urna, c.nr_partido, c.sg_partido,
               c.nm_partido, c.ds_composicao_coligacao AS ds_coligacao
        FROM dim_votavel v
        LEFT JOIN c ON c.nr_turno = v.nr_turno AND c.nr_votavel = v.nr_votavel AND c.rk = 1
        ORDER BY v.nr_turno, v.qt_votos_total DESC
        """
    )


def _sql_mart(con: duckdb.DuckDBPyConnection) -> None:
    metricas = [
        "qt_aptos",
        "qt_comparecimento",
        "qt_abstencoes",
        "qt_validos",
        "qt_brancos",
        "qt_nulos",
        "taxa_abstencao",
        "taxa_brancos_nulos",
        "taxa_comparecimento",
    ]
    lado_a_lado = ",\n".join(f"t1.{m} AS {m}_t1, t2.{m} AS {m}_t2" for m in metricas)
    deltas = ",\n".join(f"t2.{m} - t1.{m} AS delta_{m.removeprefix('qt_')}" for m in metricas)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mart_secao_cruzada AS
        SELECT s.sg_uf, s.cd_municipio, s.nr_zona, s.nr_secao, s.nm_municipio,
               s.nr_local_votacao, s.situacao_reconciliacao, s.exterior,
               {lado_a_lado},
               {deltas},
               t1.st_secao_instalada AS instalada_t1, t2.st_secao_instalada AS instalada_t2,
               t1.ds_modelo_urna AS modelo_urna_t1, t2.ds_modelo_urna AS modelo_urna_t2
        FROM dim_secao s
        LEFT JOIN fact_secao_turno t1 ON t1.nr_turno = 1 AND t1.sg_uf = s.sg_uf
             AND t1.cd_municipio = s.cd_municipio AND t1.nr_zona = s.nr_zona
             AND t1.nr_secao = s.nr_secao
        LEFT JOIN fact_secao_turno t2 ON t2.nr_turno = 2 AND t2.sg_uf = s.sg_uf
             AND t2.cd_municipio = s.cd_municipio AND t2.nr_zona = s.nr_zona
             AND t2.nr_secao = s.nr_secao
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE mart_finalistas_secao AS
        WITH f AS (SELECT DISTINCT nr_votavel FROM dim_votavel WHERE finalista),
        v AS (
            SELECT fv.nr_turno, fv.sg_uf, fv.cd_municipio, fv.nr_zona, fv.nr_secao,
                   fv.nr_votavel, fv.qt_votos, st.qt_validos
            FROM fact_votos fv JOIN f USING (nr_votavel)
            JOIN fact_secao_turno st USING (nr_turno, {CHAVE})
        )
        SELECT s.sg_uf, s.cd_municipio, s.nr_zona, s.nr_secao, s.situacao_reconciliacao,
               f.nr_votavel,
               v1.qt_votos AS votos_t1, v2.qt_votos AS votos_t2,
               v1.qt_votos / nullif(v1.qt_validos, 0) AS share_t1,
               v2.qt_votos / nullif(v2.qt_validos, 0) AS share_t2,
               v2.qt_votos / nullif(v2.qt_validos, 0) - v1.qt_votos / nullif(v1.qt_validos, 0)
                   AS delta_share
        FROM dim_secao s CROSS JOIN f
        LEFT JOIN v v1 ON v1.nr_turno = 1 AND v1.sg_uf = s.sg_uf
             AND v1.cd_municipio = s.cd_municipio AND v1.nr_zona = s.nr_zona
             AND v1.nr_secao = s.nr_secao AND v1.nr_votavel = f.nr_votavel
        LEFT JOIN v v2 ON v2.nr_turno = 2 AND v2.sg_uf = s.sg_uf
             AND v2.cd_municipio = s.cd_municipio AND v2.nr_zona = s.nr_zona
             AND v2.nr_secao = s.nr_secao AND v2.nr_votavel = f.nr_votavel
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE mart_votos_wide AS
        PIVOT (SELECT nr_turno, {CHAVE}, 'v_' || nr_votavel AS votavel, qt_votos FROM fact_votos)
        ON votavel USING sum(qt_votos) GROUP BY nr_turno, {CHAVE}
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE mart_votos_municipio AS
        WITH v AS (
            SELECT nr_turno, sg_uf, cd_municipio, nr_votavel, sum(qt_votos)::BIGINT AS qt_votos
            FROM fact_votos GROUP BY ALL
        ),
        t AS (
            SELECT nr_turno, sg_uf, cd_municipio, any_value(nm_municipio) AS nm_municipio,
                   count(*) AS n_secoes, sum(qt_validos)::BIGINT AS qt_validos,
                   sum(qt_comparecimento)::BIGINT AS qt_comparecimento
            FROM fact_secao_turno GROUP BY ALL
        )
        SELECT v.*, t.nm_municipio, t.n_secoes, t.qt_validos, t.qt_comparecimento
        FROM v JOIN t USING (nr_turno, sg_uf, cd_municipio)
        ORDER BY nr_turno, sg_uf, cd_municipio, nr_votavel
        """
    )

    # Uma coluna por candidato: votos_<nr>_t1, votos_<nr>_t2, delta_<nr>. Quem
    # não foi ao 2º turno tem 0 nele (seção presente) e delta = -votos do 1º.
    # Os números vêm de dim_votavel (inteiros): a interpolação é segura.
    candidatos = [
        int(r[0])
        for r in con.execute(
            "SELECT nr_votavel FROM dim_votavel WHERE nr_turno = 1 AND tipo = 'candidato' "
            "ORDER BY qt_votos_total DESC"
        ).fetchall()
    ]
    finalistas = [
        int(r[0])
        for r in con.execute(
            "SELECT DISTINCT nr_votavel FROM dim_votavel WHERE finalista ORDER BY 1"
        ).fetchall()
    ]
    por_candidato = "".join(
        f""",
               sum(qt_votos) FILTER (WHERE nr_turno = 1 AND nr_votavel = {nr}) AS v{nr}_t1,
               sum(qt_votos) FILTER (WHERE nr_turno = 2 AND nr_votavel = {nr}) AS v{nr}_t2"""
        for nr in candidatos
    )
    colunas_candidato = "".join(
        f""",
               f.v{nr}_t1 AS votos_{nr}_t1,
               CASE WHEN c.qt_comparecimento_t2 IS NOT NULL THEN coalesce(f.v{nr}_t2, 0)
                    END AS votos_{nr}_t2,
               CASE WHEN c.qt_comparecimento_t2 IS NOT NULL THEN coalesce(f.v{nr}_t2, 0)
                    END - f.v{nr}_t1 AS delta_{nr}"""
        for nr in candidatos
    )

    # Balanço contábil por seção, sobre TODAS as seções (o lado ausente de uma
    # seção que só existe em um turno conta como 0), para que as somas batam
    # exatamente com os totais oficiais. ganho = fontes + resíduo; positivo =
    # a fonte cedeu votos aos finalistas, negativo = recebeu.
    def z(col: str) -> str:
        return f"coalesce({col}, 0)"

    ganho = " + ".join(f"({z(f'f.v{nr}_t2')} - {z(f'f.v{nr}_t1')})" for nr in finalistas) or "0"
    fontes = {
        "fonte_outros_t1": z("f.votos_outros_t1"),
        "fonte_abstencoes": f"{z('c.qt_abstencoes_t1')} - {z('c.qt_abstencoes_t2')}",
        "fonte_brancos": f"{z('c.qt_brancos_t1')} - {z('c.qt_brancos_t2')}",
        "fonte_nulos": f"{z('c.qt_nulos_t1')} - {z('c.qt_nulos_t2')}",
        "fonte_aptos": f"{z('c.qt_aptos_t2')} - {z('c.qt_aptos_t1')}",
    }
    soma_fontes = " + ".join(f"({e})" for e in fontes.values())
    balanco = (
        f",\n               {ganho} AS ganho_finalistas"
        + "".join(f",\n               {e} AS {k}" for k, e in fontes.items())
        + f",\n               ({ganho}) - ({soma_fontes}) AS residuo_balanco"
    )
    nao_finalistas = (
        f"nr_votavel NOT IN ({', '.join(map(str, finalistas))})" if finalistas else "TRUE"
    )
    b, n = NR_VOTAVEL_BRANCO, NR_VOTAVEL_NULO
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mart_comparativo_secao AS
        WITH f AS (
            SELECT {CHAVE}{por_candidato},
                   sum(qt_votos) FILTER (WHERE nr_turno = 1 AND {nao_finalistas}
                                          AND nr_votavel NOT IN ({b}, {n})) AS votos_outros_t1
            FROM fact_votos GROUP BY ALL
        )
        SELECT c.sg_uf, c.cd_municipio, c.nr_zona, c.nr_secao, c.nm_municipio,
               c.nr_local_votacao, c.situacao_reconciliacao, c.exterior,
               c.qt_aptos_t1, c.qt_aptos_t2, c.delta_aptos,
               c.qt_comparecimento_t1, c.qt_comparecimento_t2, c.delta_comparecimento,
               c.qt_abstencoes_t1, c.qt_abstencoes_t2, c.delta_abstencoes,
               c.qt_validos_t1, c.qt_validos_t2, c.delta_validos,
               c.qt_brancos_t1, c.qt_brancos_t2, c.delta_brancos,
               c.qt_nulos_t1, c.qt_nulos_t2, c.delta_nulos,
               f.votos_outros_t1{colunas_candidato}{balanco}
        FROM mart_secao_cruzada c
        LEFT JOIN f USING ({CHAVE})
        ORDER BY c.sg_uf, c.cd_municipio, c.nr_zona, c.nr_secao
        """
    )


def reconciliar(con: duckdb.DuckDBPyConnection) -> Reconciliacao:
    def um(sql: str) -> int:
        r = con.execute(sql).fetchone()
        return int(r[0]) if r and r[0] is not None else 0

    metricas = {
        "secoes_total": um("SELECT count(*) FROM dim_secao"),
        "secoes_t1": um("SELECT count(*) FROM dim_secao WHERE presente_t1"),
        "secoes_t2": um("SELECT count(*) FROM dim_secao WHERE presente_t2"),
        "secoes_ambos_turnos": um(
            "SELECT count(*) FROM dim_secao WHERE presente_t1 AND presente_t2"
        ),
        "secoes_exterior": um("SELECT count(*) FROM dim_secao WHERE exterior"),
        "secoes_detalhe_sem_votos": um(
            "SELECT count(*) FROM fact_secao_turno WHERE tem_detalhe AND NOT tem_votos"
        ),
        "secoes_votos_sem_detalhe": um(
            "SELECT count(*) FROM fact_secao_turno WHERE tem_votos AND NOT tem_detalhe"
        ),
        "secoes_detalhe_duplicado": um(
            "SELECT count(*) FROM fact_secao_turno WHERE n_linhas_detalhe > 1"
        ),
        "secoes_soma_votos_diferente_comparecimento": um(
            "SELECT count(*) FROM fact_secao_turno WHERE tem_votos AND tem_detalhe "
            "AND qt_total_votos <> qt_comparecimento"
        ),
        "secoes_comparecimento_acima_aptos": um(
            "SELECT count(*) FROM fact_secao_turno WHERE qt_comparecimento > qt_aptos"
        ),
        "secoes_zero_em_um_turno": um(
            "SELECT count(*) FROM mart_secao_cruzada WHERE "
            "(qt_comparecimento_t1 = 0) <> (qt_comparecimento_t2 = 0)"
        ),
        "linhas_fact_votos": um("SELECT count(*) FROM fact_votos"),
        "votaveis_t1": um("SELECT count(*) FROM dim_votavel WHERE nr_turno = 1"),
        "finalistas": um("SELECT count(DISTINCT nr_votavel) FROM dim_votavel WHERE finalista"),
    }
    situacoes = {
        str(k): int(v)
        for k, v in con.execute(
            "SELECT situacao_reconciliacao, count(*) FROM dim_secao GROUP BY 1 ORDER BY 2 DESC"
        ).fetchall()
    }
    con.execute(
        "CREATE OR REPLACE TABLE rel_reconciliacao AS "
        "SELECT * FROM (VALUES " + ", ".join(f"('{k}', {v})" for k, v in metricas.items()) + ") "
        "t(metrica, valor)"
    )
    return Reconciliacao(metricas, situacoes)


def escrever_relatorio(rec: Reconciliacao, destino: Path, fonte: str) -> Path:
    destino.mkdir(parents=True, exist_ok=True)
    (destino / f"reconciliacao_{fonte}.json").write_text(
        json.dumps(rec.como_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    linhas = [
        f"# Relatório de reconciliação 1º × 2º turno ({fonte})",
        "",
        "| Métrica | Valor |",
        "|---|---:|",
        *(f"| {k} | {v:,} |".replace(",", ".") for k, v in rec.metricas.items()),
        "",
        "## Situação das seções",
        "",
        "| Situação | Seções |",
        "|---|---:|",
        *(f"| {k} | {v:,} |".replace(",", ".") for k, v in rec.situacoes.items()),
        "",
    ]
    md = destino / f"reconciliacao_{fonte}.md"
    md.write_text("\n".join(linhas), encoding="utf-8")
    return md


def construir_modelo(con: duckdb.DuckDBPyConnection) -> Reconciliacao:
    from app.etl.modelagem_bu import conciliar_bu, construir_bu

    log.info("Construindo camada core")
    _sql_core(con)
    log.info("Construindo camada mart")
    _sql_mart(con)
    log.info("Construindo camada do Boletim de Urna")
    construir_bu(con)
    rec = reconciliar(con)
    rec.metricas.update(conciliar_bu(con))
    return rec
