"""Deltas anômalos entre 1º e 2º turno na mesma seção (T11).

Para cada seção elegível e métrica (taxa de abstenção, taxa de brancos+nulos,
share de válidos de cada finalista): delta = valor no 2º turno − valor no 1º.
O delta é comparado à distribuição dos deltas do grupo de referência local
(zona -> município -> UF) com z-score robusto (mediana e MAD). O p-value vem de
um nulo empírico (Efron): uma t de Student ajustada aos z-scores de cada
métrica, porque as caudas reais são mais pesadas que a normal.

Regras diretas, sem z-score:
- ``salto_zero``: comparecimento zero em um turno e positivo no outro;
- ``salto_zero_candidato``: finalista com 0 votos no 1º turno e muitos no 2º.

Seções de provável agregação vão para `res_agregacoes`, não para os deltas.
Ver docs/METODOLOGIA.md.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Final

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from app.stats.common import benjamini_hochberg, zscore, zscore_robusto

log = logging.getLogger(__name__)

Z_ARMAZENAR: Final = 3.0  # grava deltas com |z_robusto| acima disso (ou anômalos)
AMOSTRA_NULO: Final = 100_000  # z-scores usados para ajustar a t do nulo empírico
SITUACOES_ELEGIVEIS: Final = ("normal", "aptos_divergentes")
SITUACOES_AGREGACAO: Final = ("ausente_t1", "ausente_t2", "nao_instalada", "hospedeira_agregacao")


@dataclass(frozen=True)
class ParametrosDeltas:
    z_min: float = 3.0
    alfa: float = 0.05
    salto_min: int = 100
    grupo_n_min: int = 30


_ELEGIVEL = f"""
    situacao_reconciliacao IN {SITUACOES_ELEGIVEIS}
    AND coalesce(instalada_t1, 'Sim') = 'Sim' AND coalesce(instalada_t2, 'Sim') = 'Sim'
    AND qt_comparecimento_t1 > 0 AND qt_comparecimento_t2 > 0
"""

_SQL_DELTAS = f"""
WITH base AS (
    SELECT sg_uf, cd_municipio, nr_zona, nr_secao, nm_municipio, situacao_reconciliacao,
           'taxa_abstencao' AS metrica, taxa_abstencao_t1 AS valor_t1,
           taxa_abstencao_t2 AS valor_t2
    FROM mart_secao_cruzada WHERE {_ELEGIVEL}
    UNION ALL
    SELECT sg_uf, cd_municipio, nr_zona, nr_secao, nm_municipio, situacao_reconciliacao,
           'taxa_brancos_nulos', taxa_brancos_nulos_t1, taxa_brancos_nulos_t2
    FROM mart_secao_cruzada WHERE {_ELEGIVEL}
    UNION ALL
    SELECT m.sg_uf, m.cd_municipio, m.nr_zona, m.nr_secao, m.nm_municipio,
           m.situacao_reconciliacao, 'share_' || f.nr_votavel, f.share_t1, f.share_t2
    FROM mart_secao_cruzada m
    JOIN mart_finalistas_secao f USING (sg_uf, cd_municipio, nr_zona, nr_secao)
    WHERE {_ELEGIVEL.replace("situacao_reconciliacao", "m.situacao_reconciliacao")}
      AND m.qt_validos_t1 > 0 AND m.qt_validos_t2 > 0
),
d AS (SELECT *, valor_t2 - valor_t1 AS delta FROM base WHERE valor_t1 IS NOT NULL
      AND valor_t2 IS NOT NULL),
gz AS (SELECT sg_uf, nr_zona, metrica, count(*) AS n, median(delta) AS med, mad(delta) AS mad,
              avg(delta) AS media, stddev_samp(delta) AS dp FROM d GROUP BY ALL),
gm AS (SELECT sg_uf, cd_municipio, metrica, count(*) AS n, median(delta) AS med,
              mad(delta) AS mad, avg(delta) AS media, stddev_samp(delta) AS dp
       FROM d GROUP BY ALL),
gu AS (SELECT sg_uf, metrica, count(*) AS n, median(delta) AS med, mad(delta) AS mad,
              avg(delta) AS media, stddev_samp(delta) AS dp FROM d GROUP BY ALL)
SELECT d.*,
       CASE WHEN gz.n >= $n_min AND gz.mad > 0 THEN 'zona'
            WHEN gm.n >= $n_min AND gm.mad > 0 THEN 'municipio'
            ELSE 'uf' END AS grupo_referencia,
       CASE WHEN gz.n >= $n_min AND gz.mad > 0 THEN gz.n
            WHEN gm.n >= $n_min AND gm.mad > 0 THEN gm.n ELSE gu.n END AS n_grupo,
       CASE WHEN gz.n >= $n_min AND gz.mad > 0 THEN gz.med
            WHEN gm.n >= $n_min AND gm.mad > 0 THEN gm.med ELSE gu.med END AS mediana_grupo,
       CASE WHEN gz.n >= $n_min AND gz.mad > 0 THEN gz.mad
            WHEN gm.n >= $n_min AND gm.mad > 0 THEN gm.mad ELSE gu.mad END AS mad_grupo,
       CASE WHEN gz.n >= $n_min AND gz.mad > 0 THEN gz.media
            WHEN gm.n >= $n_min AND gm.mad > 0 THEN gm.media ELSE gu.media END AS media_grupo,
       CASE WHEN gz.n >= $n_min AND gz.mad > 0 THEN gz.dp
            WHEN gm.n >= $n_min AND gm.mad > 0 THEN gm.dp ELSE gu.dp END AS dp_grupo
FROM d
JOIN gz USING (sg_uf, nr_zona, metrica)
JOIN gm USING (sg_uf, cd_municipio, metrica)
JOIN gu USING (sg_uf, metrica)
"""

_SQL_SALTO_ZERO = """
SELECT sg_uf, cd_municipio, nr_zona, nr_secao, nm_municipio, situacao_reconciliacao,
       'qt_comparecimento' AS metrica,
       CAST(qt_comparecimento_t1 AS DOUBLE) AS valor_t1,
       CAST(qt_comparecimento_t2 AS DOUBLE) AS valor_t2,
       CAST(qt_comparecimento_t2 - qt_comparecimento_t1 AS DOUBLE) AS delta,
       'salto_zero' AS tipo
FROM mart_secao_cruzada
WHERE situacao_reconciliacao IN ('normal', 'aptos_divergentes')
  AND coalesce(instalada_t1, 'Sim') = 'Sim' AND coalesce(instalada_t2, 'Sim') = 'Sim'
  AND (qt_comparecimento_t1 = 0) <> (qt_comparecimento_t2 = 0)
UNION ALL
SELECT m.sg_uf, m.cd_municipio, m.nr_zona, m.nr_secao, m.nm_municipio,
       m.situacao_reconciliacao, 'votos_' || f.nr_votavel,
       CAST(f.votos_t1 AS DOUBLE), CAST(f.votos_t2 AS DOUBLE),
       CAST(f.votos_t2 - f.votos_t1 AS DOUBLE), 'salto_zero_candidato'
FROM mart_secao_cruzada m
JOIN mart_finalistas_secao f USING (sg_uf, cd_municipio, nr_zona, nr_secao)
WHERE m.situacao_reconciliacao IN ('normal', 'aptos_divergentes')
  AND m.qt_comparecimento_t1 > 0 AND f.votos_t1 = 0 AND f.votos_t2 >= $salto_min
"""


@dataclass(frozen=True)
class NuloEmpirico:
    metrica: str
    gl: float
    loc: float
    escala: float
    n: int


def ajustar_nulo(metrica: str, z: np.ndarray) -> NuloEmpirico:
    """Ajusta uma t de Student (máxima verossimilhança) aos z-scores de uma métrica.

    Acima de `AMOSTRA_NULO` valores, usa uma amostra **sistemática** dos valores
    ordenados (quantis igualmente espaçados). Ela reproduz o ajuste com todos
    os dados (na base de 2026, a mesma contagem de alarmes com diferença de no
    máximo 1) e é determinística; amostras aleatórias faziam a contagem variar
    de 22 a 38 na mesma métrica. Anomalias são raras e não deslocam o ajuste; se
    pesarem, engrossam as caudas e o teste fica mais conservador.
    """
    z = np.sort(z[np.isfinite(z)])
    if len(z) > AMOSTRA_NULO:
        amostra = z[np.linspace(0, len(z) - 1, AMOSTRA_NULO).astype(int)]
    else:
        amostra = z
    gl, loc, escala = stats.t.fit(amostra)
    return NuloEmpirico(metrica, float(gl), float(loc), float(escala), len(z))


def p_nulo(z: np.ndarray, nulo: NuloEmpirico) -> np.ndarray:
    """p-value bilateral sob o nulo empírico."""
    return np.asarray(2 * stats.t.sf(np.abs((z - nulo.loc) / nulo.escala), nulo.gl), dtype=float)


def calcular_deltas(
    con: duckdb.DuckDBPyConnection,
    params: ParametrosDeltas | None = None,
    execucao_id: str = "manual",
) -> pd.DataFrame:
    """Calcula deltas e grava `res_deltas` e `res_agregacoes`."""
    params = params or ParametrosDeltas()
    d = con.execute(_SQL_DELTAS, {"n_min": params.grupo_n_min}).df()
    d["z_robusto"] = zscore_robusto(d["delta"], d["mediana_grupo"], d["mad_grupo"])
    d["z_classico"] = zscore(d["delta"], d["media_grupo"], d["dp_grupo"])
    d["p_value"] = np.nan
    d["q_value"] = np.nan
    nulos = []
    for metrica, idx in d.groupby("metrica").groups.items():
        z = d.loc[idx, "z_robusto"].to_numpy(dtype=float)
        nulo = ajustar_nulo(str(metrica), z)
        nulos.append(nulo)
        p = p_nulo(z, nulo)
        d.loc[idx, "p_value"] = p
        d.loc[idx, "q_value"] = benjamini_hochberg(p)
    d["tipo"] = "delta_extremo"
    d["anomalia"] = (d["z_robusto"].abs() >= params.z_min) & (d["q_value"] < params.alfa)
    n_testes = len(d)

    saltos = con.execute(_SQL_SALTO_ZERO, {"salto_min": params.salto_min}).df()
    saltos["anomalia"] = True

    gravar = pd.concat(
        [d[(d["z_robusto"].abs() >= Z_ARMAZENAR) | d["anomalia"]], saltos], ignore_index=True
    )
    gravar["flag_aptos_divergentes"] = gravar["situacao_reconciliacao"] == "aptos_divergentes"
    gravar["execucao_id"] = execucao_id
    con.register("_deltas", gravar)
    con.execute(
        """
        CREATE OR REPLACE TABLE res_deltas AS
        SELECT execucao_id, sg_uf, cd_municipio, nm_municipio, nr_zona, nr_secao, metrica,
               tipo, valor_t1, valor_t2, delta, grupo_referencia,
               CAST(n_grupo AS INTEGER) AS n_grupo, mediana_grupo, mad_grupo, media_grupo,
               dp_grupo, z_robusto, z_classico, p_value, q_value, situacao_reconciliacao,
               flag_aptos_divergentes, anomalia
        FROM _deltas
        ORDER BY anomalia DESC, abs(z_robusto) DESC NULLS FIRST
        """
    )
    con.unregister("_deltas")

    con.execute(
        f"""
        CREATE OR REPLACE TABLE res_agregacoes AS
        SELECT '{execucao_id}' AS execucao_id, sg_uf, cd_municipio, nm_municipio, nr_zona,
               nr_secao, nr_local_votacao, situacao_reconciliacao, qt_aptos_t1, qt_aptos_t2,
               qt_comparecimento_t1, qt_comparecimento_t2, instalada_t1, instalada_t2
        FROM mart_secao_cruzada
        WHERE situacao_reconciliacao IN {SITUACOES_AGREGACAO}
        ORDER BY sg_uf, cd_municipio, nr_zona, nr_local_votacao, nr_secao
        """
    )
    con.execute(
        "CREATE OR REPLACE TABLE res_deltas_nulo (execucao_id VARCHAR, metrica VARCHAR, "
        "graus_liberdade DOUBLE, loc DOUBLE, escala DOUBLE, n BIGINT)"
    )
    for nu in nulos:
        con.execute(
            "INSERT INTO res_deltas_nulo VALUES (?, ?, ?, ?, ?, ?)",
            [execucao_id, nu.metrica, nu.gl, nu.loc, nu.escala, nu.n],
        )
    n_anom = int(gravar["anomalia"].sum())
    log.info(
        "Deltas: %s testes, %s gravados, %s anomalias (%s saltos a partir de zero)",
        f"{n_testes:,}",
        f"{len(gravar):,}",
        n_anom,
        len(saltos),
    )
    return gravar
