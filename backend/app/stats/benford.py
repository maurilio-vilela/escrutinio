"""Testes de dígitos agrupados por município e UF (T09).

Três testes por (turno, candidato, grupo):

- ``1bl``: 1º dígito contra Benford. Apenas informativo: votos por seção variam
  pouco em ordem de grandeza, o que viola a premissa da lei.
- ``2bl``: 2º dígito contra Benford, com a média do dígito (teste de Mebane).
  Também informativo: o padrão do 2º dígito depende do patamar de votos de cada
  grupo, e contagens em faixa estreita reprovam Benford em qualquer amostra
  grande (Deckert, Myagkov & Ordeshook, 2011).
- ``ultimo_digito``: último dígito dos valores >= 10 contra uma expectativa
  suave do próprio grupo (média móvel de 10 unidades sobre o histograma de
  votos). A média móvel preserva a tendência do grupo e elimina só o padrão
  fino, onde aparecem arredondamento e números inventados (Beber & Scacco,
  2012). **É o único teste de dígitos que gera anomalia.**

Unidade de observação: votos de um candidato em uma seção (zeros excluídos).
Ver docs/METODOLOGIA.md e ADR-009.
"""

from __future__ import annotations

import logging
from typing import Final

import duckdb
import numpy as np
import pandas as pd

from app.stats.common import (
    BENFORD_2BL_DP,
    BENFORD_2BL_MEDIA,
    FAIXAS_MAD,
    FloatArray,
    benford_esperado,
    benjamini_hochberg,
    classificar_mad,
    mad_benford,
    zscore,
)

log = logging.getLogger(__name__)

ALFA_BENFORD: Final = 0.05
MAD_LIMIAR: Final = FAIXAS_MAD[2][2]  # 0,012: acima disso, "não conformidade"
ORDENS_MIN_1BL: Final = 2.0
DP_MIN_ULTIMO: Final = 5.0  # abaixo disso, poucos valores distintos: teste limitado
JANELA_SUAVE: Final = 10
SEM_MUNICIPIO: Final = -1  # marcador do nível UF (evita chave nula no pandas)

TESTES: Final = ("1bl", "2bl", "ultimo_digito")
DIGITOS: Final[dict[str, list[int]]] = {
    "1bl": list(range(1, 10)),
    "2bl": list(range(10)),
    "ultimo_digito": list(range(10)),
}
CHAVE: Final = ["nivel", "nr_turno", "sg_uf", "cd_municipio", "nr_votavel", "teste"]

_SQL_CONTAGENS = f"""
WITH v AS (
    SELECT fv.nr_turno, fv.sg_uf, fv.cd_municipio, fv.nr_votavel,
           CAST(fv.qt_votos AS VARCHAR) AS s
    FROM fact_votos fv
    JOIN dim_votavel dv USING (nr_turno, nr_votavel)
    WHERE dv.tipo = 'candidato' AND fv.qt_votos > 0
),
d AS (
    SELECT nr_turno, sg_uf, cd_municipio, nr_votavel, '1bl' AS teste,
           CAST(substr(s, 1, 1) AS INTEGER) AS d FROM v
    UNION ALL
    SELECT nr_turno, sg_uf, cd_municipio, nr_votavel, '2bl',
           CAST(substr(s, 2, 1) AS INTEGER) FROM v WHERE length(s) >= 2
    UNION ALL
    SELECT nr_turno, sg_uf, cd_municipio, nr_votavel, 'ultimo_digito',
           CAST(right(s, 1) AS INTEGER) FROM v WHERE length(s) >= 2
)
SELECT 'municipio' AS nivel, nr_turno, sg_uf, cd_municipio, nr_votavel, teste, d,
       count(*) AS n
FROM d GROUP BY ALL
UNION ALL
SELECT 'uf', nr_turno, sg_uf, {SEM_MUNICIPIO}, nr_votavel, teste, d, count(*)
FROM d GROUP BY ALL
"""

_SQL_DISPERSAO = f"""
WITH v AS (
    SELECT fv.nr_turno, fv.sg_uf, fv.cd_municipio, fv.nr_votavel, fv.qt_votos
    FROM fact_votos fv JOIN dim_votavel dv USING (nr_turno, nr_votavel)
    WHERE dv.tipo = 'candidato' AND fv.qt_votos > 0
)
SELECT 'municipio' AS nivel, nr_turno, sg_uf, cd_municipio, nr_votavel,
       log10(quantile_cont(qt_votos, 0.95) / quantile_cont(qt_votos, 0.05)) AS ordens_grandeza,
       stddev_samp(qt_votos) AS dp_votos, avg(qt_votos) AS media_votos
FROM v GROUP BY ALL
UNION ALL
SELECT 'uf', nr_turno, sg_uf, {SEM_MUNICIPIO}, nr_votavel,
       log10(quantile_cont(qt_votos, 0.95) / quantile_cont(qt_votos, 0.05)),
       stddev_samp(qt_votos), avg(qt_votos)
FROM v GROUP BY ALL
"""


def _matriz(contagens: pd.DataFrame, teste: str) -> pd.DataFrame:
    """Contagens de um teste em formato largo: uma coluna por dígito."""
    sub = contagens[contagens["teste"] == teste]
    largo = (
        sub.groupby([*CHAVE, "d"])["n"]
        .sum()
        .unstack(fill_value=0)
        .reindex(columns=DIGITOS[teste], fill_value=0)
        .reset_index()
    )
    largo.columns = [*CHAVE, *[f"d{d}" for d in DIGITOS[teste]]]
    return largo


_SQL_VALORES = f"""
WITH v AS (
    SELECT fv.nr_turno, fv.sg_uf, fv.cd_municipio, fv.nr_votavel, fv.qt_votos
    FROM fact_votos fv JOIN dim_votavel dv USING (nr_turno, nr_votavel)
    WHERE dv.tipo = 'candidato' AND fv.qt_votos > 0
)
SELECT 'municipio' AS nivel, nr_turno, sg_uf, cd_municipio, nr_votavel, qt_votos,
       count(*) AS n
FROM v GROUP BY ALL
UNION ALL
SELECT 'uf', nr_turno, sg_uf, {SEM_MUNICIPIO}, nr_votavel, qt_votos, count(*)
FROM v GROUP BY ALL
"""


def esperado_ultimo_digito(valores: np.ndarray, contagens: np.ndarray) -> FloatArray:
    """Proporções esperadas do último dígito (valores >= 10) sob suavidade local.

    Cada contagem h[v] é substituída pela média de h em [v-5, v+4]. Uma tendência
    linear passa intacta; picos em valores "redondos" são diluídos.
    """
    h = np.bincount(valores.astype(int), weights=contagens.astype(float))
    meia = JANELA_SUAVE // 2
    cs = np.concatenate([[0.0], np.cumsum(h)])
    idx = np.arange(len(h))
    hi = np.minimum(idx + meia, len(h))
    lo = np.maximum(idx - meia, 0)
    suave = (cs[hi] - cs[lo]) / JANELA_SUAVE
    v = idx[10:]
    esp = np.bincount(v % 10, weights=suave[10:], minlength=10)
    total = esp.sum()
    return np.asarray(esp / total if total > 0 else np.full(10, 0.1), dtype=float)


def _esperados_ultimo(con: duckdb.DuckDBPyConnection, chaves: pd.DataFrame) -> list[FloatArray]:
    """Expectativa suave do último dígito para cada grupo em `chaves` (mesma ordem)."""
    valores = con.execute(_SQL_VALORES).df()
    grupos = {k: g for k, g in valores.groupby(CHAVE[:-1], sort=False)}
    saida = []
    for k in chaves[CHAVE[:-1]].itertuples(index=False, name=None):
        g = grupos.get(k)
        if g is None:
            saida.append(np.full(10, 0.1))
        else:
            saida.append(esperado_ultimo_digito(g["qt_votos"].to_numpy(), g["n"].to_numpy()))
    return saida


def _qui_quadrado_linhas(m: FloatArray, esp: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Qui-quadrado de aderência com proporções esperadas diferentes por linha."""
    from scipy import stats

    n = m.sum(axis=1, keepdims=True)
    e = n * esp
    with np.errstate(divide="ignore", invalid="ignore"):
        chi2 = np.where(e > 0, (m - e) ** 2 / e, 0.0).sum(axis=1)
    return chi2, np.asarray(stats.chi2.sf(chi2, m.shape[1] - 1), dtype=float)


def calcular_benford(
    con: duckdb.DuckDBPyConnection,
    n_min: int,
    execucao_id: str = "manual",
    alfa: float = ALFA_BENFORD,
) -> pd.DataFrame:
    """Calcula os três testes de dígitos para todos os grupos e grava `res_benford`."""
    contagens = con.execute(_SQL_CONTAGENS).df()
    dispersao = con.execute(_SQL_DISPERSAO).df()

    partes = []
    for teste in TESTES:
        largo = _matriz(contagens, teste)
        cols = [f"d{d}" for d in DIGITOS[teste]]
        m = largo[cols].to_numpy(dtype=float)
        n = m.sum(axis=1)
        manter = n > 0
        largo, m, n = largo[manter].reset_index(drop=True), m[manter], n[manter]
        freq = m / n[:, None]
        if teste == "ultimo_digito":
            esp = np.vstack(_esperados_ultimo(con, largo)) if len(largo) else np.zeros((0, 10))
        else:
            esp = np.tile(benford_esperado(1 if teste == "1bl" else 2), (len(largo), 1))
        mad = mad_benford(freq, esp)
        chi2, p = _qui_quadrado_linhas(m, esp)
        mad_acaso = (np.sqrt(2 / np.pi) * np.sqrt(esp * (1 - esp)) / np.sqrt(n)[:, None]).mean(
            axis=1
        )
        desvios = freq - esp
        idx = np.abs(desvios).argmax(axis=1)

        df = largo[CHAVE].copy()
        df["digito"] = {"1bl": 1, "2bl": 2, "ultimo_digito": None}[teste]
        df["n_obs"] = n.astype(int)
        df["contagens"] = [list(map(int, r)) for r in m]
        df["freq_obs"] = [list(r) for r in freq]
        df["freq_esp"] = [list(r) for r in esp]
        df["chi2"], df["p_value"] = chi2, p
        df["mad"], df["mad_acaso"] = mad, mad_acaso
        df["classificacao_mad"] = [classificar_mad(x, 1 if teste == "1bl" else 2) for x in mad]
        df["digito_maior_desvio"] = np.array(DIGITOS[teste])[idx]
        df["desvio_maior"] = desvios[np.arange(len(df)), idx]
        if teste == "2bl":
            media = (freq * np.arange(10)).sum(axis=1)
            df["media_digito"] = media
            df["z_media"] = zscore(media, BENFORD_2BL_MEDIA, BENFORD_2BL_DP / np.sqrt(n))
        else:
            df["media_digito"] = np.nan
            df["z_media"] = np.nan
        partes.append(df)

    res = pd.concat(partes, ignore_index=True)
    res = res.merge(dispersao, on=CHAVE[:-1], how="left")
    res["amostra_suficiente"] = res["n_obs"] >= n_min
    aplic = np.full(len(res), "adequada", dtype=object)
    aplic[(res["teste"] == "1bl") & (res["ordens_grandeza"].fillna(0) < ORDENS_MIN_1BL)] = (
        "limitada"
    )
    aplic[(res["teste"] == "2bl").to_numpy()] = "informativa"
    aplic[(res["teste"] == "ultimo_digito") & (res["dp_votos"].fillna(0) < DP_MIN_ULTIMO)] = (
        "limitada"
    )
    aplic[~res["amostra_suficiente"].to_numpy()] = "amostra_insuficiente"
    res["aplicabilidade"] = aplic
    insuf = ~res["amostra_suficiente"]
    res.loc[insuf, ["chi2", "p_value"]] = np.nan

    res["q_value"] = np.nan
    for _, idx in res.groupby(["nivel", "teste"]).groups.items():
        res.loc[idx, "q_value"] = benjamini_hochberg(res.loc[idx, "p_value"].to_numpy())

    res["anomalia"] = (
        (res["teste"] == "ultimo_digito")
        & (res["aplicabilidade"] == "adequada")
        & (res["q_value"] < alfa)
        & (res["mad"] > MAD_LIMIAR)
    )
    res["execucao_id"] = execucao_id

    nomes = (
        con.execute("SELECT DISTINCT sg_uf, cd_municipio, nm_municipio FROM dim_secao")
        .df()
        .drop_duplicates(["sg_uf", "cd_municipio"])
    )
    votaveis = con.execute(
        "SELECT nr_turno, nr_votavel, nm_votavel FROM dim_votavel WHERE tipo = 'candidato'"
    ).df()
    res = res.merge(nomes, on=["sg_uf", "cd_municipio"], how="left").merge(
        votaveis, on=["nr_turno", "nr_votavel"], how="left"
    )

    con.register("_res_benford", res)
    con.execute(
        f"""CREATE OR REPLACE TABLE res_benford AS
        SELECT execucao_id, nivel, CAST(nr_turno AS TINYINT) AS nr_turno, sg_uf,
               CAST(NULLIF(cd_municipio, {SEM_MUNICIPIO}) AS INTEGER) AS cd_municipio,
               nm_municipio, CAST(nr_votavel AS INTEGER) AS nr_votavel, nm_votavel, teste,
               CAST(digito AS TINYINT) AS digito, n_obs,
               CAST(contagens AS INTEGER[]) AS contagens, CAST(freq_obs AS DOUBLE[]) AS freq_obs,
               CAST(freq_esp AS DOUBLE[]) AS freq_esp, chi2, p_value, q_value, mad, mad_acaso,
               classificacao_mad, digito_maior_desvio,
               desvio_maior, media_digito, z_media, ordens_grandeza, dp_votos, media_votos,
               amostra_suficiente, aplicabilidade, anomalia
        FROM _res_benford"""
    )
    con.unregister("_res_benford")
    log.info("Benford: %d grupos-teste, %d anomalias", len(res), int(res["anomalia"].sum()))
    return res
