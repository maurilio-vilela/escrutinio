"""Horário de encerramento, biometria e seções extremas (T33).

Perguntas vindas de um relatório externo, respondidas com o método do
Escrutínio (comparação local e controle pelo 1º turno da mesma seção):

1. Encerramento. As seções que fecharam tarde no 2º turno (houve
   prorrogação até as 19h para as seções ainda abertas) votaram diferente?
   Comparar seções tardias com o resto do país mistura geografia (filas
   longas se concentram em certas regiões) com efeito. Por isso o efeito é
   estimado contra seções da mesma zona, separando:
   - a diferença que já existia no 1º turno nas mesmas seções (nível);
   - a mudança adicional do 1º para o 2º turno (diferença em diferenças).
   Erro-padrão agrupado por zona.
2. Biometria. Eleitores com biometria que não foram habilitados por ela
   (campo QT_ELEI_BIOM_SEM_HABILITACAO do BU). Totais, seções com taxa fora do
   padrão da zona (nulo empírico, FDR 5%) e associação com o voto dentro da
   zona (efeitos fixos de zona, erro-padrão agrupado).
3. Seções extremas (90% e 100% dos válidos) e quantas já eram extremas no
   1º turno.
4. Agregação oficial (DS_SECOES_AGREGADAS) contra a inferência da base.

Todos os números são calculados aqui (regra de ouro).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from app.etl.modelagem_bu import tem_bu
from app.stats.common import K_MAD, benjamini_hochberg
from app.stats.deltas import ajustar_nulo, p_nulo

if TYPE_CHECKING:
    from app.schemas.relatorio import UrnasRelatorio

log = logging.getLogger(__name__)
Z95 = 1.959963984540054


@dataclass(frozen=True)
class ParametrosUrnas:
    tardia_min: float = 16.0  # minutos após as 17h oficiais (depois das 17h15)
    controles_min: int = 10  # seções não tardias no grupo de comparação
    grupo_biom_min: int = 30
    alfa: float = 0.05


def _finalistas(con: duckdb.DuckDBPyConnection) -> list[int]:
    return [
        int(r[0])
        for r in con.execute(
            "SELECT nr_votavel FROM dim_votavel WHERE finalista AND nr_turno = 1 "
            "ORDER BY qt_votos_total DESC"
        ).fetchall()
    ]


# --------------------------------------------------------------- encerramento
def _faixas(con: duckdb.DuckDBPyConnection, fin: list[int]) -> pd.DataFrame:
    votos = ", ".join(
        f"sum(v.qt_votos) FILTER (WHERE v.nr_votavel = {nr})::BIGINT AS votos_{nr}" for nr in fin
    )
    base = f"""
        WITH v AS (
            SELECT b.nr_turno, b.sg_uf, b.faixa_encerramento, b.min_apos_17,
                   s.qt_aptos, s.qt_comparecimento, s.qt_validos, {votos}
            FROM fact_bu_secao b
            JOIN fact_secao_turno s USING (nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao)
            JOIN fact_votos v USING (nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao)
            WHERE b.faixa_encerramento IS NOT NULL
            GROUP BY b.nr_turno, b.sg_uf, b.cd_municipio, b.nr_zona, b.nr_secao,
                     b.faixa_encerramento, b.min_apos_17, s.qt_aptos, s.qt_comparecimento,
                     s.qt_validos
        )
    """
    somas = ", ".join(f"sum(votos_{nr})::BIGINT AS votos_{nr}" for nr in fin)
    df = con.execute(
        base
        + f"""
        SELECT nr_turno, CASE WHEN sg_uf = 'ZZ' THEN 'ZZ' ELSE 'BR' END AS abrangencia,
               faixa_encerramento, min(min_apos_17) AS ordem, count(*) AS n_secoes,
               sum(qt_aptos)::BIGINT AS aptos, sum(qt_comparecimento)::BIGINT AS comparecimento,
               sum(qt_validos)::BIGINT AS validos, {somas}
        FROM v GROUP BY 1, 2, 3 ORDER BY 1, 2, 4
        """
    ).df()
    for nr in fin:
        df[f"share_{nr}"] = df[f"votos_{nr}"] / df["validos"].replace(0, np.nan)
    return df


def _secoes_comparaveis(con: duckdb.DuckDBPyConnection, fin: list[int]) -> pd.DataFrame:
    cols = ", ".join(
        f"max(f.share_t1) FILTER (WHERE f.nr_votavel = {nr}) AS s{nr}_t1, "
        f"max(f.share_t2) FILTER (WHERE f.nr_votavel = {nr}) AS s{nr}_t2"
        for nr in fin
    )
    return con.execute(
        f"""
        SELECT c.sg_uf, c.cd_municipio, c.nr_zona, c.nr_secao,
               b1.min_apos_17 AS min_t1, b2.min_apos_17 AS min_t2,
               c.taxa_comparecimento_t1 AS comp_t1, c.taxa_comparecimento_t2 AS comp_t2,
               b1.taxa_biom_sem_hab AS biom_t1, b2.taxa_biom_sem_hab AS biom_t2,
               c.qt_comparecimento_t2 AS peso, {cols}
        FROM mart_secao_cruzada c
        JOIN mart_finalistas_secao f USING (sg_uf, cd_municipio, nr_zona, nr_secao)
        JOIN fact_bu_secao b1 ON b1.nr_turno = 1 AND b1.sg_uf = c.sg_uf
             AND b1.cd_municipio = c.cd_municipio AND b1.nr_zona = c.nr_zona
             AND b1.nr_secao = c.nr_secao
        JOIN fact_bu_secao b2 ON b2.nr_turno = 2 AND b2.sg_uf = c.sg_uf
             AND b2.cd_municipio = c.cd_municipio AND b2.nr_zona = c.nr_zona
             AND b2.nr_secao = c.nr_secao
        WHERE c.situacao_reconciliacao = 'normal' AND c.sg_uf <> 'ZZ'
        GROUP BY ALL
        """
    ).df()


def _efeito_local(
    df: pd.DataFrame, coluna: str, tardia: pd.Series, controles_min: int
) -> dict[str, float | int | None]:
    """Média, por grupo (zona; senão município), de (valor da seção tardia −
    mediana das não tardias do grupo); estimativa ponderada pelo número de
    seções tardias do grupo e erro-padrão agrupado por grupo."""
    d = pd.DataFrame(
        {
            "v": df[coluna].to_numpy(dtype=float),
            "kz": (df["sg_uf"] + "-" + df["nr_zona"].astype(str)).to_numpy(),
            "km": (df["sg_uf"] + "-" + df["cd_municipio"].astype(str)).to_numpy(),
            "tardia": tardia.to_numpy(),
        }
    )
    d = d[np.isfinite(d["v"])]
    ctrl = d[~d["tardia"]]
    med_z = ctrl.groupby("kz")["v"].agg(["median", "size"])
    med_m = ctrl.groupby("km")["v"].agg(["median", "size"])
    t = d[d["tardia"]].join(med_z, on="kz")
    na_zona = t["size"].fillna(0) >= controles_min
    tz = t[na_zona].assign(grupo="zona:" + t.loc[na_zona, "kz"])
    resto = t[~na_zona].drop(columns=["median", "size"]).join(med_m, on="km")
    no_mun = resto["size"].fillna(0) >= controles_min
    tm = resto[no_mun].assign(grupo="municipio:" + resto.loc[no_mun, "km"])
    tudo = pd.concat([tz, tm], ignore_index=True)
    tudo["dif"] = tudo["v"] - tudo["median"]
    if tudo.empty:
        return {
            "estimativa": None,
            "ic_inf": None,
            "ic_sup": None,
            "p_value": None,
            "n_tardias": 0,
            "n_grupos": 0,
        }
    por = tudo.groupby("grupo")["dif"].agg(["mean", "size"])
    w = por["size"].to_numpy(dtype=float)
    m = por["mean"].to_numpy(dtype=float)
    est = float((w * m).sum() / w.sum())
    g = len(por)
    se = float(np.sqrt((w**2 * (m - est) ** 2).sum()) / w.sum() * np.sqrt(g / max(g - 1, 1)))
    p = float(2 * stats.norm.sf(abs(est / se))) if se > 0 else None
    return {
        "estimativa": est,
        "ic_inf": est - Z95 * se,
        "ic_sup": est + Z95 * se,
        "p_value": p,
        "n_tardias": len(tudo),
        "n_grupos": g,
    }


def _efeitos(df: pd.DataFrame, fin: list[int], p: ParametrosUrnas) -> pd.DataFrame:
    tardia = df["min_t2"] >= p.tardia_min
    linhas = []
    metricas = [(f"share_{nr}", f"s{nr}_t1", f"s{nr}_t2") for nr in fin] + [
        ("taxa_comparecimento", "comp_t1", "comp_t2")
    ]
    for nome, c1, c2 in metricas:
        df[f"_d_{nome}"] = df[c2] - df[c1]
        for componente, col in (("nivel_1t", c1), ("mudanca_1t_2t", f"_d_{nome}")):
            loc = _efeito_local(df, col, tardia, p.controles_min)
            ingenuo = float(df.loc[tardia, col].mean() - df.loc[~tardia, col].mean())
            linhas.append({"metrica": nome, "componente": componente, "ingenuo": ingenuo, **loc})
    out = pd.DataFrame(linhas)
    out["n_secoes_tardias_total"] = int(tardia.sum())
    out["tardia_min"] = p.tardia_min
    return out


# ------------------------------------------------------------------ biometria
def _biometria_resumo(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """
        SELECT nr_turno, sg_uf, count(*) AS n_secoes,
               sum(qt_biom_sem_hab)::BIGINT AS biom_sem_hab,
               sum(qt_comparecimento_bu)::BIGINT AS comparecimento,
               sum(qt_biom_sem_hab) / nullif(sum(qt_comparecimento_bu), 0) AS taxa
        FROM fact_bu_secao GROUP BY ROLLUP (nr_turno, sg_uf)
        HAVING nr_turno IS NOT NULL
        ORDER BY nr_turno, sg_uf NULLS FIRST
        """
    ).df()


def _biometria_secoes(
    con: duckdb.DuckDBPyConnection, p: ParametrosUrnas, exec_id: str
) -> pd.DataFrame:
    """Seções do 2º turno com taxa de liberação sem biometria fora do padrão
    do grupo (zona; senão município; senão UF), por z robusto e nulo empírico."""
    df = con.execute(
        """
        SELECT b.sg_uf, b.cd_municipio, d.nm_municipio, b.nr_zona, b.nr_secao,
               b.qt_biom_sem_hab, b.qt_comparecimento_bu, b.taxa_biom_sem_hab AS taxa,
               b1.taxa_biom_sem_hab AS taxa_t1
        FROM fact_bu_secao b
        JOIN dim_secao d USING (sg_uf, cd_municipio, nr_zona, nr_secao)
        LEFT JOIN fact_bu_secao b1 ON b1.nr_turno = 1 AND b1.sg_uf = b.sg_uf
             AND b1.cd_municipio = b.cd_municipio AND b1.nr_zona = b.nr_zona
             AND b1.nr_secao = b.nr_secao
        WHERE b.nr_turno = 2 AND b.qt_comparecimento_bu >= 20 AND b.taxa_biom_sem_hab IS NOT NULL
        """
    ).df()
    df["grupo"] = None
    df["mediana_grupo"] = np.nan
    df["mad_grupo"] = np.nan
    for nome, chave in (
        ("zona", ["sg_uf", "nr_zona"]),
        ("municipio", ["sg_uf", "cd_municipio"]),
        ("uf", ["sg_uf"]),
    ):
        pend = df["grupo"].isna()
        g = df[pend].groupby(chave)["taxa"]
        est = pd.DataFrame(
            {
                "n": g.size(),
                "med": g.median(),
                "mad": g.apply(lambda x: float(np.median(np.abs(x - np.median(x))))),
            }
        )
        est = est[(est["n"] >= p.grupo_biom_min) & (est["mad"] > 0)]
        idx = df[pend].join(est, on=chave, how="inner").index
        sel = df.loc[idx].join(est, on=chave)
        df.loc[idx, "grupo"] = nome
        df.loc[idx, "mediana_grupo"] = sel["med"]
        df.loc[idx, "mad_grupo"] = sel["mad"]
    ok = df["grupo"].notna()
    df["z"] = np.nan
    df.loc[ok, "z"] = (df.loc[ok, "taxa"] - df.loc[ok, "mediana_grupo"]) / (
        K_MAD * df.loc[ok, "mad_grupo"]
    )
    z = df.loc[ok, "z"].to_numpy(dtype=float)
    nulo = ajustar_nulo("taxa_biom_sem_hab", z)
    pv = p_nulo(z, nulo)
    df["p_value"] = np.nan
    df.loc[ok, "p_value"] = pv
    df["q_value"] = np.nan
    df.loc[ok, "q_value"] = benjamini_hochberg(pv)
    df["anomalia"] = ok & (df["z"] > 0) & (df["q_value"] < p.alfa)
    df["id_execucao"] = exec_id
    log.info(
        "Biometria: %s seções testadas, %s fora do padrão",
        f"{int(ok.sum()):,}",
        int(df["anomalia"].sum()),
    )
    return df


def _associacao(df: pd.DataFrame, fin: list[int]) -> pd.DataFrame:
    """Dentro da zona (efeitos fixos): variação de share do finalista contra a
    taxa de liberação sem biometria. Coeficiente em pontos percentuais de
    share por +10 pontos de taxa, erro-padrão agrupado por zona. Inclui a
    correlação simples (sem controle) para comparação."""
    linhas = []
    base = df.dropna(subset=["biom_t2"]).copy()
    base["zona"] = base["sg_uf"] + "-" + base["nr_zona"].astype(str)
    base["d_biom"] = base["biom_t2"] - base["biom_t1"]
    for nr in fin:
        for nome, y_col, x_col in (
            ("nivel_2t", f"s{nr}_t2", "biom_t2"),
            ("mudanca_1t_2t", None, "d_biom"),
        ):
            y = base[f"s{nr}_t2"] - base[f"s{nr}_t1"] if y_col is None else base[y_col]
            x = base[x_col]
            m = np.isfinite(y) & np.isfinite(x)
            yy, xx, zz = y[m].to_numpy(float), x[m].to_numpy(float), base.loc[m, "zona"]
            yd = yy - pd.Series(yy).groupby(zz.to_numpy()).transform("mean").to_numpy()
            xd = xx - pd.Series(xx).groupby(zz.to_numpy()).transform("mean").to_numpy()
            sxx = float((xd**2).sum())
            beta = float((xd * yd).sum() / sxx) if sxx > 0 else np.nan
            e = yd - beta * xd
            sc = pd.Series(xd * e).groupby(zz.to_numpy()).sum().to_numpy()
            g = len(sc)
            se = float(np.sqrt((sc**2).sum()) / sxx * np.sqrt(g / max(g - 1, 1)))
            r_p = float(stats.pearsonr(xx, yy).statistic) if len(xx) > 2 else np.nan
            r_s = float(stats.spearmanr(xx, yy).statistic) if len(xx) > 2 else np.nan
            linhas.append(
                {
                    "nr_votavel": nr,
                    "componente": nome,
                    "pp_por_10pp": beta * 10,  # frações: 0.10 de taxa -> beta*0.10 de share
                    "ic_inf": (beta - Z95 * se) * 10,
                    "ic_sup": (beta + Z95 * se) * 10,
                    "p_value": float(2 * stats.norm.sf(abs(beta / se))) if se > 0 else None,
                    "pearson": r_p,
                    "spearman": r_s,
                    "n_secoes": int(m.sum()),
                    "n_zonas": g,
                }
            )
    return pd.DataFrame(linhas)


# ------------------------------------------------------------------- extremos
def _extremos(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """
        SELECT f.nr_votavel, coalesce(d.nm_urna, d.nm_votavel) AS nm_votavel, d.sg_partido,
               f.sg_uf,
               count(*) FILTER (WHERE f.share_t2 >= 0.9) AS secoes_90,
               count(*) FILTER (WHERE f.share_t2 = 1) AS secoes_100,
               count(*) FILTER (WHERE f.share_t2 >= 0.9 AND f.share_t1 >= 0.8) AS ja_fortes_1t,
               count(*) FILTER (WHERE f.share_t2 >= 0.9 AND f.share_t1 < 0.6) AS saltaram,
               count(*) FILTER (WHERE f.share_t2 IS NOT NULL) AS secoes
        FROM mart_finalistas_secao f
        JOIN dim_votavel d ON d.nr_turno = 1 AND d.nr_votavel = f.nr_votavel
        GROUP BY GROUPING SETS ((f.nr_votavel, 2, 3), (f.nr_votavel, 2, 3, f.sg_uf))
        ORDER BY f.nr_votavel, f.sg_uf NULLS FIRST
        """
    ).df()


def _agregacao(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    r = con.execute(
        """
        WITH ag AS (
            SELECT b.nr_turno, b.sg_uf, b.cd_municipio, b.nr_zona,
                   TRY_CAST(trim(s.unnest) AS INTEGER) AS nr_secao
            FROM fact_bu_secao b,
                 unnest(string_split(b.ds_secoes_agregadas, '/')) AS s
            WHERE b.n_agregadas > 0
        )
        SELECT count(*) FILTER (WHERE ag.nr_turno = 1),
               count(*) FILTER (WHERE ag.nr_turno = 2),
               count(*) FILTER (WHERE d.nr_secao IS NULL),
               count(*) FILTER (WHERE d.situacao_reconciliacao <> 'normal'),
               count(*) FILTER (WHERE d.situacao_reconciliacao = 'normal')
        FROM ag LEFT JOIN dim_secao d USING (sg_uf, cd_municipio, nr_zona, nr_secao)
        """
    ).fetchall()[0]
    return {
        "agregadas_1t": int(r[0]),
        "agregadas_2t": int(r[1]),
        # o caso comum: a seção agregada não existe nos arquivos de votação
        # (os votos vêm somados aos da urna principal)
        "agregadas_ausentes_da_base": int(r[2]),
        "agregadas_com_situacao_especial": int(r[3]),
        "agregadas_vistas_como_normais": int(r[4]),
    }


# ---------------------------------------------------------------- orquestração
def calcular_urnas(
    con: duckdb.DuckDBPyConnection, p: ParametrosUrnas, exec_id: str
) -> dict[str, int]:
    """Grava res_urnas_* e res_biometria_*; devolve contagens para a execução."""
    tabelas = (
        "res_urnas_faixas",
        "res_urnas_efeito",
        "res_biometria_resumo",
        "res_biometria_secoes",
        "res_biometria_associacao",
        "res_extremos",
        "res_agregacao_oficial",
    )
    if not tem_bu(con):
        for t in tabelas:
            con.execute(f"DROP TABLE IF EXISTS {t}")
        log.info("Boletim de Urna ausente: análises de horário e biometria puladas")
        return {}
    fin = _finalistas(con)
    faixas = _faixas(con, fin)
    secoes = _secoes_comparaveis(con, fin)
    efeito = _efeitos(secoes, fin, p)
    biom = _biometria_secoes(con, p, exec_id)
    assoc = _associacao(secoes, fin)
    resumo = _biometria_resumo(con)
    ext = _extremos(con)
    agreg = pd.DataFrame([_agregacao(con)])
    for nome, df in (
        ("res_urnas_faixas", faixas),
        ("res_urnas_efeito", efeito),
        ("res_biometria_resumo", resumo),
        ("res_biometria_secoes", biom[biom["anomalia"]].sort_values("p_value")),
        ("res_biometria_associacao", assoc),
        ("res_extremos", ext),
        ("res_agregacao_oficial", agreg),
    ):
        con.execute(f"DROP TABLE IF EXISTS {nome}")
        con.from_df(df).create(nome)
    n_anom = int(biom["anomalia"].sum())
    log.info("Urnas: %s seções tardias no 2º turno", int(efeito["n_secoes_tardias_total"].iloc[0]))
    return {"biometria": n_anom}


# ------------------------------------------------------------------ relatório
CONTEXTO = (
    "Por decisão do STF em 25/10/2026, as seções ainda abertas no 2º turno puderam "
    "funcionar até as 19h de Brasília; urnas já encerradas não reabriram. O Boletim de "
    "Urna registra a abertura e o encerramento de cada urna, não a hora de cada voto."
)
DEFINICAO_BIOMETRIA = (
    "Eleitores com biometria que não foram habilitados por ela (liberados de outra "
    "forma, por exemplo quando a digital não é lida). Não inclui eleitores sem "
    "biometria cadastrada nem indica voto irregular."
)
RESSALVAS_URNAS = [
    "Comparações simples entre seções tardias e o resto do país misturam geografia com "
    "efeito; a estimativa a considerar é a comparação dentro da mesma zona.",
    "O Boletim de Urna não informa a hora de cada voto nem quantos votaram após as 17h.",
    "A associação entre liberação sem biometria e voto é observacional: perfil do "
    "eleitorado (idade, por exemplo) afeta as duas coisas.",
]


def montar_urnas(con: duckdb.DuckDBPyConnection) -> UrnasRelatorio | None:
    """Seção `urnas` do relatório, com os números já calculados e arredondados
    na forma em que devem ser citados."""
    from app.schemas.relatorio import (
        AssociacaoBiometria,
        EfeitoUrna,
        FaixaUrna,
        UrnasRelatorio,
    )
    from app.stats.common import formatar_p

    tabelas = ("res_urnas_faixas", "res_urnas_efeito", "res_biometria_resumo")
    for t in tabelas:
        r = con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [t]
        ).fetchall()[0]
        if not r[0]:
            return None
    fin = con.execute(
        "SELECT nr_votavel, coalesce(sg_partido, nr_votavel::VARCHAR), coalesce(nm_urna, "
        "nm_votavel) FROM dim_votavel WHERE finalista AND nr_turno = 1 "
        "ORDER BY qt_votos_total DESC"
    ).fetchall()
    sig = {int(nr): str(s) for nr, s, _ in fin}
    nomes = {int(nr): f"{n} ({s})" for nr, s, n in fin}
    faixas = con.execute(
        "SELECT * FROM res_urnas_faixas WHERE abrangencia = 'BR' ORDER BY nr_turno, ordem"
    ).df()
    ef = con.execute("SELECT * FROM res_urnas_efeito").df()
    br = con.execute(
        "SELECT nr_turno, biom_sem_hab, taxa FROM res_biometria_resumo WHERE sg_uf IS NULL "
        "ORDER BY nr_turno"
    ).fetchall()
    assoc = con.execute("SELECT * FROM res_biometria_associacao").df()
    n_biom = con.execute("SELECT count(*) FROM res_biometria_secoes").fetchall()[0][0]
    ext = con.execute(
        "SELECT sg_partido, secoes_90, secoes_100, ja_fortes_1t, saltaram FROM res_extremos "
        "WHERE sg_uf IS NULL"
    ).df()
    ag = con.execute("SELECT agregadas_2t FROM res_agregacao_oficial").fetchall()[0][0]

    def indicador(m: str) -> str:
        if m == "taxa_comparecimento":
            return "comparecimento (% dos aptos)"
        return f"fatia de {nomes.get(int(m.removeprefix('share_')), m)} nos válidos"

    def r2(x: Any) -> float | None:
        return (
            None
            if x is None or (isinstance(x, float) and np.isnan(x))
            else round(float(x) * 100, 2)
        )

    efeitos = [
        EfeitoUrna(
            indicador=indicador(str(e["metrica"])),
            componente="diferenca_ja_no_1o_turno"
            if e["componente"] == "nivel_1t"
            else "mudanca_do_1o_para_o_2o_turno",
            comparacao_simples_pp=round(float(e["ingenuo"]) * 100, 2),
            comparacao_na_zona_pp=r2(e["estimativa"]),
            ic95_inferior_pp=r2(e["ic_inf"]),
            ic95_superior_pp=r2(e["ic_sup"]),
            p_value_texto=formatar_p(float(e["p_value"]))
            if e["p_value"] is not None and e["p_value"] == e["p_value"]
            else "—",
            diferenca_detectavel=bool(e["ic_inf"] > 0 or e["ic_sup"] < 0),
        )
        for e in ef.to_dict("records")
    ]
    return UrnasRelatorio(
        contexto=CONTEXTO,
        criterio_tardia="seção que encerrou depois das 17h15 (horário de Brasília) no 2º turno",
        secoes_tardias_2o_turno=int(ef["n_secoes_tardias_total"].iloc[0]),
        faixas=[
            FaixaUrna(
                turno=int(f["nr_turno"]),
                faixa_encerramento=str(f["faixa_encerramento"]),
                secoes=int(f["n_secoes"]),
                comparecimento=int(f["comparecimento"]),
                pct_por_finalista={sig[nr]: round(float(f[f"share_{nr}"]) * 100, 2) for nr in sig},
            )
            for f in faixas.to_dict("records")
        ],
        efeitos=efeitos,
        biometria_total_1o_turno=int(br[0][1]),
        biometria_pct_1o_turno=round(float(br[0][2]) * 100, 2),
        biometria_total_2o_turno=int(br[1][1]),
        biometria_pct_2o_turno=round(float(br[1][2]) * 100, 2),
        biometria_definicao=DEFINICAO_BIOMETRIA,
        biometria_secoes_fora_do_padrao=int(n_biom),
        biometria_associacao=[
            AssociacaoBiometria(
                finalista=nomes.get(int(a["nr_votavel"]), str(a["nr_votavel"])),
                componente="nivel_no_2o_turno"
                if a["componente"] == "nivel_2t"
                else "mudanca_do_1o_para_o_2o_turno",
                pp_de_fatia_por_10pp_de_taxa=round(float(a["pp_por_10pp"]), 2),
                ic95_inferior=round(float(a["ic_inf"]), 2),
                ic95_superior=round(float(a["ic_sup"]), 2),
                p_value_texto=formatar_p(float(a["p_value"])),
                correlacao_simples=round(float(a["pearson"]), 3),
            )
            for a in assoc.to_dict("records")
        ],
        extremos=[
            {
                "finalista": str(x["sg_partido"]),
                "secoes_90_pct_ou_mais": int(x["secoes_90"]),
                "secoes_100_pct": int(x["secoes_100"]),
                "ja_tinham_80_pct_ou_mais_no_1o_turno": int(x["ja_fortes_1t"]),
                "tinham_menos_de_60_pct_no_1o_turno": int(x["saltaram"]),
            }
            for x in ext.to_dict("records")
        ],
        secoes_agregadas_2o_turno=int(ag),
        ressalvas=RESSALVAS_URNAS,
    )
