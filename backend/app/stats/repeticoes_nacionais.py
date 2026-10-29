"""Repetições nacionais: o mesmo número de votos em seções de todo o Brasil (T26).

Pergunta: para um candidato e um turno, algum número exato de votos aparece em
mais seções do país do que a forma da distribuição permite esperar?

Método
- Histograma nacional: quantas seções (instaladas) deram exatamente `v` votos
  ao candidato, para cada `v`.
- Esperado para `v`: ajuste quadrático local de log(seções + 0,5) nos vizinhos
  v±1..6, excluindo o próprio `v`. A escala logarítmica acompanha caudas que
  caem exponencialmente (candidatos pequenos), onde uma parábola nas contagens
  brutas inventaria picos.
- Variância: Poisson (esperado) mais a incerteza do ajuste, pelo método delta
  (var log n ≈ 1/n). p-value unilateral (só excesso) pela binomial negativa
  com essa média e essa variância; q-value de Benjamini-Hochberg sobre todos
  os testes dos dois turnos. Alarme: q < alfa e excesso de pelo menos
  `excesso_min` seções. Escore z = (observado − esperado) / desvio, informativo.
- Calibração verificada nos dados reais de 2026: a fração de p < 0,01 é ~1%.

Complementa o módulo por zona (padrões locais) com a visão nacional; um pico
nacional também traz onde se concentra (UFs, municípios, zonas).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from app.stats.common import benjamini_hochberg

log = logging.getLogger(__name__)

JANELA = 6
MASSA_MIN_VIZINHOS = 30


@dataclass(frozen=True)
class ParametrosRepeticoesNacionais:
    v_min: int = 6
    alfa: float = 0.05
    excesso_min: int = 5


# Pesos que levam os log-valores dos vizinhos ao valor ajustado no centro.
_OFF = np.r_[-JANELA:0, 1 : JANELA + 1]
_PESOS = np.linalg.pinv(np.column_stack([np.ones(len(_OFF)), _OFF, _OFF**2]).astype(float))[0]


def esperado_local(hist: np.ndarray, v: int) -> tuple[float, float] | None:
    """(esperado, variância do ajuste) para o valor `v` do histograma, ou None
    se a vizinhança não existe ou tem pouca massa."""
    if v - JANELA < 0 or v + JANELA >= len(hist):
        return None
    viz = hist[v + _OFF].astype(float)
    if viz.sum() < MASSA_MIN_VIZINHOS:
        return None
    log_viz = np.log(viz + 0.5)
    esp = max(float(np.exp(_PESOS @ log_viz)) - 0.5, 0.5)
    var_log = float((_PESOS**2) @ (1.0 / (viz + 0.5)))
    return esp, esp**2 * var_log


def avaliar_histogramas(
    hists: dict[tuple[int, int], np.ndarray], p: ParametrosRepeticoesNacionais
) -> pd.DataFrame:
    """Uma linha por (turno, candidato, valor). Função pura (sem banco)."""
    linhas = []
    for (turno, nr), h in hists.items():
        for v in range(len(h)):
            r = esperado_local(h, v) if v >= p.v_min else None
            esp, var = r if r else (np.nan, np.nan)
            linhas.append((turno, nr, v, int(h[v]), esp, var))
    df = pd.DataFrame(
        linhas,
        columns=["nr_turno", "nr_votavel", "qt_votos", "secoes", "esperado", "var_ajuste"],
    )
    testado = df["esperado"].notna()
    total = df["esperado"] + df["var_ajuste"]
    df["testado"] = testado
    df["z"] = (df["secoes"] - df["esperado"]) / np.sqrt(total)
    # Binomial negativa com média = esperado e variância = esperado + variância
    # do ajuste (sobredispersão vinda da incerteza da vizinhança).
    prob = (df["esperado"] / total).clip(upper=1 - 1e-12)
    n_nb = df["esperado"] * prob / (1 - prob)
    pv = pd.Series(np.nan, index=df.index)
    pv[testado] = stats.nbinom.sf(df.loc[testado, "secoes"] - 1, n_nb[testado], prob[testado])
    df["p_value"] = pv
    df["q_value"] = np.nan
    if testado.any():
        df.loc[testado, "q_value"] = benjamini_hochberg(pv[testado].to_numpy(dtype=float))
    df["excesso"] = df["secoes"] - df["esperado"]
    df["anomalia"] = (testado & (df["q_value"] < p.alfa) & (df["excesso"] >= p.excesso_min)).fillna(
        False
    )
    return df.drop(columns=["var_ajuste"])


def calcular_repeticoes_nacionais(
    con: duckdb.DuckDBPyConnection, p: ParametrosRepeticoesNacionais, exec_id: str
) -> int:
    """Grava `res_repeticoes_nacionais` (histograma completo, com testes) e
    devolve o número de alarmes."""
    bruto = con.execute(
        """
        SELECT v.nr_turno, v.nr_votavel, v.qt_votos, count(*) AS n
        FROM fact_votos v
        JOIN fact_secao_turno s USING (nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao)
        JOIN dim_votavel d ON d.nr_turno = v.nr_turno AND d.nr_votavel = v.nr_votavel
        WHERE d.tipo = 'candidato' AND s.st_secao_instalada <> 'Não'
        GROUP BY ALL
        """
    ).fetchall()
    hists: dict[tuple[int, int], np.ndarray] = {}
    maximos: dict[tuple[int, int], int] = {}
    for t, nr, v, _ in bruto:
        maximos[(t, nr)] = max(maximos.get((t, nr), 0), int(v))
    for k, mx in maximos.items():
        hists[k] = np.zeros(mx + 1, dtype=np.int64)
    for t, nr, v, n in bruto:
        hists[(t, nr)][int(v)] = n
    df = avaliar_histogramas(hists, p)
    df["id_execucao"] = exec_id
    con.register("_rn", df)
    con.execute(
        """
        CREATE OR REPLACE TABLE res_repeticoes_nacionais AS
        WITH conc AS (
            SELECT v.nr_turno, v.nr_votavel, v.qt_votos,
                   count(DISTINCT v.sg_uf) AS n_ufs,
                   count(DISTINCT (v.sg_uf, v.cd_municipio)) AS n_municipios,
                   count(DISTINCT (v.sg_uf, v.nr_zona)) AS n_zonas
            FROM fact_votos v
            JOIN _rn r ON r.nr_turno = v.nr_turno AND r.nr_votavel = v.nr_votavel
                      AND r.qt_votos = v.qt_votos AND r.testado
            GROUP BY ALL
        ),
        zona AS (
            SELECT nr_turno, nr_votavel, qt_votos,
                   arg_max(sg_uf || ' zona ' || nr_zona, n) AS zona_mais_frequente,
                   max(n) AS secoes_na_zona_mais_frequente
            FROM (SELECT v.nr_turno, v.nr_votavel, v.qt_votos, v.sg_uf, v.nr_zona,
                         count(*) AS n
                  FROM fact_votos v
                  JOIN _rn r ON r.nr_turno = v.nr_turno AND r.nr_votavel = v.nr_votavel
                            AND r.qt_votos = v.qt_votos AND r.anomalia
                  GROUP BY ALL)
            GROUP BY ALL
        )
        SELECT r.id_execucao, r.nr_turno, r.nr_votavel,
               coalesce(d.nm_urna, d.nm_votavel) AS nm_votavel, d.sg_partido,
               r.qt_votos, r.secoes, r.esperado, r.excesso, r.z, r.p_value, r.q_value,
               r.testado, r.anomalia, c.n_ufs, c.n_municipios, c.n_zonas,
               z.zona_mais_frequente, z.secoes_na_zona_mais_frequente
        FROM _rn r
        JOIN dim_votavel d ON d.nr_turno = r.nr_turno AND d.nr_votavel = r.nr_votavel
        LEFT JOIN conc c ON c.nr_turno = r.nr_turno AND c.nr_votavel = r.nr_votavel
                        AND c.qt_votos = r.qt_votos
        LEFT JOIN zona z ON z.nr_turno = r.nr_turno AND z.nr_votavel = r.nr_votavel
                        AND z.qt_votos = r.qt_votos
        ORDER BY r.nr_turno, r.nr_votavel, r.qt_votos
        """
    )
    con.unregister("_rn")
    n_alarmes = int(df["anomalia"].sum())
    log.info(
        "Repetições nacionais: %s testes, %s alarmes", f"{int(df['testado'].sum()):,}", n_alarmes
    )
    return n_alarmes
