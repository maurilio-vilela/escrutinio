"""Repetições exatas concentradas por zona eleitoral (T10).

Pergunta: em uma zona, há mais seções do que o esperado em que um candidato
teve exatamente `v` votos?

Dois modelos locais, ambos exigidos para a anomalia (ADR-008):
- beta-binomial ajustada à própria zona (preferência média e sobredispersão):
  "há mais seções com v votos do que esta zona comporta?";
- vizinhança de valores: "a contagem em v é um pico em relação a v±1..v±5?".
O segundo protege contra seções atípicas (caudas pesadas), que a beta-binomial
trata como raríssimas. Contexto: concentração em relação ao Brasil,
condicionada por faixa (decil) de votos válidos da seção.
Ver docs/METODOLOGIA.md.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Final

import duckdb
import numpy as np
import pandas as pd

from app.stats.common import (
    benjamini_hochberg,
    betabinom_logpmf,
    betabinom_parametros,
    p_cauda_poisson,
    zscore,
)

log = logging.getLogger(__name__)

N_FAIXAS: Final = 10
P_ARMAZENAR: Final = 0.05  # grava só testes com p abaixo disso em algum modelo (ou anômalos)
JANELA_VIZINHANCA: Final = 5  # compara o valor v com v-5..v-1 e v+1..v+5
PSEUDOCONTAGEM: Final = 1.0  # suavização de Laplace: evita expectativa zero em caudas vazias

_SQL_BASE = """
WITH st AS (
    SELECT nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao, qt_validos,
           CAST(ntile({faixas}) OVER (PARTITION BY nr_turno ORDER BY qt_validos) AS INTEGER)
               AS faixa
    FROM fact_secao_turno WHERE qt_validos > 0
)
SELECT fv.nr_turno, fv.nr_votavel, fv.sg_uf, fv.nr_zona,
       CAST(fv.qt_votos AS INTEGER) AS x, CAST(st.qt_validos AS INTEGER) AS n, st.faixa
FROM fact_votos fv
JOIN dim_votavel dv USING (nr_turno, nr_votavel)
JOIN st USING (nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao)
WHERE dv.tipo = 'candidato'
ORDER BY fv.nr_turno, fv.nr_votavel, fv.sg_uf, fv.nr_zona
"""


@dataclass(frozen=True)
class ParametrosRepeticoes:
    v_min: int = 5
    alfa: float = 0.05
    obs_min: int = 3


def _esperado_vizinhanca(x: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Contagem esperada no valor exato v a partir dos vizinhos v±1..v±5 (sem o próprio v).

    Expectativa não paramétrica: sob uma distribuição suave, a contagem em um
    valor exato é parecida com a dos vizinhos; um pico isolado indica repetição.
    Soma-se uma pseudocontagem (Laplace) aos vizinhos para que caudas vazias não
    produzam expectativa zero, o que tornaria qualquer coincidência "impossível".
    """
    w = JANELA_VIZINHANCA
    h = np.bincount(x, minlength=int(v.max()) + w + 2).astype(float)
    cs = np.concatenate([[0.0], np.cumsum(h)])
    lo = np.maximum(v - w, 0)
    hi = v + w + 1
    soma = cs[hi] - cs[lo] - h[v]
    n_viz = (hi - lo) - 1
    esperado: np.ndarray = (soma + PSEUDOCONTAGEM) / n_viz
    return esperado


def _testes_locais(df: pd.DataFrame, v_min: int) -> pd.DataFrame:
    """Para cada (turno, votável, UF, zona, v) com v >= v_min repetido >= 2 vezes."""
    chaves = df[["nr_turno", "nr_votavel", "sg_uf", "nr_zona"]]
    mudou = (chaves != chaves.shift()).any(axis=1).to_numpy()
    inicios = np.flatnonzero(mudou)
    fins = np.append(inicios[1:], len(df))
    x_all = df["x"].to_numpy()
    n_all = df["n"].to_numpy()

    linhas: dict[str, list[object]] = {
        k: []
        for k in (
            "idx_grupo",
            "qt_votos",
            "obs",
            "n_secoes_zona",
            "share_zona",
            "rho_zona",
            "esperado_local",
            "var_local",
            "esperado_vizinhanca",
        )
    }
    for g, (i, j) in enumerate(zip(inicios, fins, strict=True)):
        x, n = x_all[i:j], n_all[i:j]
        valores, contagens = np.unique(x, return_counts=True)
        sel = (valores >= v_min) & (contagens >= 2)
        if not sel.any():
            continue
        v, obs = valores[sel], contagens[sel]
        alfa, beta, p, rho = betabinom_parametros(x, n)
        if np.isnan(alfa):
            continue
        prob = np.exp(betabinom_logpmf(v[None, :], n[:, None], alfa, beta))
        esperado = prob.sum(axis=0)
        var = (prob * (1 - prob)).sum(axis=0)
        esperado_viz = _esperado_vizinhanca(x, v)
        k = len(v)
        linhas["idx_grupo"].extend([g] * k)
        linhas["qt_votos"].extend(v.tolist())
        linhas["obs"].extend(obs.tolist())
        linhas["n_secoes_zona"].extend([j - i] * k)
        linhas["share_zona"].extend([p] * k)
        linhas["rho_zona"].extend([rho] * k)
        linhas["esperado_local"].extend(esperado.tolist())
        linhas["var_local"].extend(var.tolist())
        linhas["esperado_vizinhanca"].extend(esperado_viz.tolist())

    res = pd.DataFrame(linhas)
    grupos = df.iloc[inicios][["nr_turno", "nr_votavel", "sg_uf", "nr_zona"]].reset_index(drop=True)
    return (
        grupos.iloc[res["idx_grupo"].to_numpy()]
        .reset_index(drop=True)
        .join(res.drop(columns="idx_grupo"))
    )


def _contexto_brasil(df: pd.DataFrame, testes: pd.DataFrame) -> pd.DataFrame:
    """Esperado de seções com exatamente v votos se a zona seguisse o Brasil,
    condicionado à composição da zona por faixa de votos válidos."""
    # p_b(v): fração das seções da faixa b (no turno) em que o votável teve v votos
    base = ["nr_turno", "nr_votavel", "faixa"]
    n_faixa = df.groupby(base).size().reset_index(name="N_b")
    k_faixa = df.groupby([*base, "x"]).size().reset_index(name="K_b").merge(n_faixa, on=base)
    k_faixa["p_b"] = k_faixa["K_b"] / k_faixa["N_b"]
    prob = k_faixa.pivot_table(
        index=["nr_turno", "nr_votavel", "x"], columns="faixa", values="p_b", fill_value=0.0
    ).reindex(columns=range(1, N_FAIXAS + 1), fill_value=0.0)
    k_br = df.groupby(["nr_turno", "nr_votavel", "x"]).size().rename("k_brasil")
    comp = (
        df.groupby(["nr_turno", "nr_votavel", "sg_uf", "nr_zona", "faixa"])
        .size()
        .unstack("faixa", fill_value=0)
        .reindex(columns=range(1, N_FAIXAS + 1), fill_value=0)
    )
    idx_p = pd.MultiIndex.from_frame(testes[["nr_turno", "nr_votavel", "qt_votos"]])
    idx_c = pd.MultiIndex.from_frame(testes[["nr_turno", "nr_votavel", "sg_uf", "nr_zona"]])
    pb = prob.reindex(idx_p).fillna(0.0).to_numpy()
    nb = comp.reindex(idx_c).fillna(0).to_numpy()
    saida = testes.copy()
    saida["esperado_brasil"] = (nb * pb).sum(axis=1)
    saida["var_brasil"] = (nb * pb * (1 - pb)).sum(axis=1)
    saida["k_brasil"] = k_br.reindex(idx_p).fillna(0).astype(int).to_numpy()
    return saida


def calcular_repeticoes(
    con: duckdb.DuckDBPyConnection,
    params: ParametrosRepeticoes | None = None,
    execucao_id: str = "manual",
) -> pd.DataFrame:
    """Calcula os testes de repetição e grava `res_repeticoes`.

    Retorna todos os testes feitos (inclusive os não gravados), para auditoria.
    """
    params = params or ParametrosRepeticoes()
    df = con.execute(_SQL_BASE.format(faixas=N_FAIXAS)).df()
    log.info("Repetições: %s linhas seção x candidato", f"{len(df):,}")
    testes = _testes_locais(df, params.v_min)
    if testes.empty:
        con.execute(
            "CREATE OR REPLACE TABLE res_repeticoes AS SELECT NULL::VARCHAR AS id WHERE false"
        )
        return testes
    testes = _contexto_brasil(df, testes)

    testes["z_local"] = zscore(
        testes["obs"], testes["esperado_local"], np.sqrt(testes["var_local"])
    )
    testes["p_local"] = p_cauda_poisson(testes["obs"], testes["esperado_local"])
    testes["q_local"] = benjamini_hochberg(testes["p_local"].to_numpy())
    testes["z_brasil"] = zscore(
        testes["obs"], testes["esperado_brasil"], np.sqrt(testes["var_brasil"])
    )
    testes["p_brasil"] = p_cauda_poisson(testes["obs"], testes["esperado_brasil"])
    viz = testes["esperado_vizinhanca"]
    testes["z_vizinhanca"] = zscore(testes["obs"], viz, np.sqrt(viz))
    testes["p_vizinhanca"] = p_cauda_poisson(testes["obs"], viz)
    testes["q_vizinhanca"] = benjamini_hochberg(testes["p_vizinhanca"].to_numpy())
    testes["densidade"] = testes["obs"] / testes["n_secoes_zona"]
    testes["anomalia"] = (
        (testes["q_local"] < params.alfa)
        & (testes["q_vizinhanca"] < params.alfa)
        & (testes["obs"] >= params.obs_min)
    )
    testes["p_combinado"] = np.maximum(testes["p_local"], testes["p_vizinhanca"])
    testes["id"] = (
        testes["nr_turno"].astype(str)
        + "-"
        + testes["nr_votavel"].astype(str)
        + "-"
        + testes["sg_uf"]
        + "-"
        + testes["nr_zona"].astype(str)
        + "-"
        + testes["qt_votos"].astype(str)
    )
    testes["execucao_id"] = execucao_id
    gravar = testes[(testes["p_combinado"] < P_ARMAZENAR) | testes["anomalia"]]

    con.register("_rep", gravar)
    con.execute(
        """
        CREATE OR REPLACE TABLE res_repeticoes AS
        WITH principal AS (
            SELECT sg_uf, nr_zona, arg_max(cd_municipio, n) AS cd_municipio,
                   arg_max(nm_municipio, n) AS nm_municipio, count(*) AS n_municipios
            FROM (SELECT sg_uf, nr_zona, cd_municipio, any_value(nm_municipio) AS nm_municipio,
                         count(*) AS n FROM dim_secao GROUP BY ALL)
            GROUP BY ALL
        )
        SELECT r.id, r.execucao_id, CAST(r.nr_turno AS TINYINT) AS nr_turno,
               CAST(r.nr_votavel AS INTEGER) AS nr_votavel, dv.nm_votavel, r.sg_uf,
               CAST(r.nr_zona AS INTEGER) AS nr_zona,
               p.cd_municipio AS cd_municipio_principal,
               p.nm_municipio AS nm_municipio_principal, p.n_municipios AS n_municipios_zona,
               CAST(r.qt_votos AS INTEGER) AS qt_votos, CAST(r.obs AS INTEGER) AS obs,
               CAST(r.n_secoes_zona AS INTEGER) AS n_secoes_zona, r.share_zona, r.rho_zona,
               r.esperado_local, r.z_local, r.p_local, r.q_local,
               r.esperado_vizinhanca, r.z_vizinhanca, r.p_vizinhanca, r.q_vizinhanca,
               r.p_combinado, r.esperado_brasil, r.z_brasil, r.p_brasil, r.k_brasil,
               r.densidade, r.anomalia
        FROM _rep r
        JOIN dim_votavel dv ON dv.nr_turno = r.nr_turno AND dv.nr_votavel = r.nr_votavel
        LEFT JOIN principal p ON p.sg_uf = r.sg_uf AND p.nr_zona = r.nr_zona
        ORDER BY r.p_combinado
        """
    )
    con.unregister("_rep")
    log.info(
        "Repetições: %s testes, %s gravados, %s anomalias",
        f"{len(testes):,}",
        f"{len(gravar):,}",
        int(testes["anomalia"].sum()),
    )
    return testes
