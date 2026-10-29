"""Análise por zona eleitoral (T36): a zona como unidade, antes da seção.

Perguntas feitas a cada zona e turno (ADR-018):

1. Empates de um finalista. Quantos pares de seções da zona deram exatamente
   o mesmo número de votos ao candidato? O esperado vem dos pares vizinhos (a
   1 e a 2 votos de distância), com a correção de curvatura de uma forma
   gaussiana. A variância é ajustada aos próprios dados (nulo empírico), como
   nos deltas (ADR-010). Muitos valores repetidos poucas vezes cada, que não
   chegam a alarme valor a valor, somam-se aqui.
2. Resultado idêntico. Pares de seções com os mesmos votos para os dois
   finalistas ao mesmo tempo. Por acaso isso é raro, então poucos pares a
   mais já destoam: é o sinal de boletins copiados.
3. Concentração de alarmes. A zona tem mais seções com alarme (variação,
   biometria) do que o seu tamanho explica?

Contexto nacional: zonas com o mesmo total de votos de um finalista.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Final

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from app.schemas.relatorio import (
    AchadoZona,
    TesteZonas,
    TotalZonasIgual,
    ValorRepetido,
    ZonaLimiar,
    ZonaPrioritaria,
    ZonasRelatorio,
)
from app.stats.common import benjamini_hochberg, formatar_p, p_cauda_poisson, raridade_texto

log = logging.getLogger(__name__)

G: Final = ["nr_turno", "sg_uf", "nr_zona"]
# Pares vizinhos que estimam os pares exatos: distância 1 e 2 (um candidato) e
# os 4 vizinhos de cada lado no plano dos dois finalistas.
OFFSETS_UM: Final[list[tuple[int, ...]]] = [(1,), (2,)]
OFFSETS_AMBOS: Final[list[tuple[int, ...]]] = [(1, 0), (0, 1), (1, 1), (1, -1)]
TOP_VALORES: Final = 8
NULO_T_MIN: Final = 500  # zonas×turnos a partir das quais a cauda t é ajustada


@dataclass(frozen=True)
class ParametrosZonas:
    v_min: int = 5  # votos mínimos do candidato na seção para entrar no teste
    n_min: int = 20  # seções mínimas da zona no teste
    alfa: float = 0.05


_SQL_SECOES = """
SELECT fv.nr_turno, fv.sg_uf, fv.nr_zona, fv.cd_municipio, fv.nr_secao,
       sum(CASE WHEN fv.nr_votavel = $a THEN fv.qt_votos ELSE 0 END)::INTEGER AS a,
       sum(CASE WHEN fv.nr_votavel = $b THEN fv.qt_votos ELSE 0 END)::INTEGER AS b
FROM fact_votos fv
GROUP BY ALL
"""


def finalistas(con: duckdb.DuckDBPyConnection) -> list[tuple[int, str]]:
    """Os dois finalistas, do mais votado no 1º turno para o menos."""
    r = con.execute(
        "SELECT nr_votavel, coalesce(nm_urna, nm_votavel) FROM dim_votavel "
        "WHERE finalista AND nr_turno = 1 ORDER BY qt_votos_total DESC"
    ).fetchall()
    return [(int(n), str(nm)) for n, nm in r]


def _robusto(s: pd.Series) -> float:
    return float(1.4826 * (s - s.median()).abs().median())


def _pares(d: pd.DataFrame, cols: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pares de seções empatadas por zona e o esperado pelos vizinhos.

    Para pares a uma distância δ, o esperado é R(δ) ≈ R(0)·exp(-δᵀΣ⁻¹δ/4)
    numa forma gaussiana; desfazendo esse fator, cada vizinho estima R(0).
    """
    c = d.groupby([*G, *cols]).size().rename("k").reset_index()
    n = d.groupby(G).size().rename("n")
    obs = c.assign(p=c["k"] * (c["k"] - 1) / 2).groupby(G)["p"].sum().reindex(n.index, fill_value=0)
    sd = d.groupby(G)[cols].agg(_robusto).clip(lower=1.0).reindex(n.index)
    if len(cols) == 2:
        r = (
            d.groupby(G)[cols]
            .corr()
            .xs(cols[0], level=-1)[cols[1]]
            .fillna(0.0)
            .clip(-0.95, 0.95)
            .reindex(n.index)
            .fillna(0.0)
        )
    offsets = OFFSETS_UM if len(cols) == 1 else OFFSETS_AMBOS
    estimativas = []
    for off in offsets:
        s = c.copy()
        for col, dd in zip(cols, off, strict=True):
            s[col] = s[col] + dd
        m = c.merge(s, on=[*G, *cols], suffixes=("", "_s"))
        prod = (m["k"] * m["k_s"]).groupby([m[g] for g in G]).sum()
        p_viz = prod.reindex(n.index, fill_value=0)
        if len(cols) == 1:
            q = (off[0] / sd[cols[0]]) ** 2
        else:
            ua, ub = off[0] / sd[cols[0]], off[1] / sd[cols[1]]
            q = (ua**2 + ub**2 - 2 * r * ua * ub) / (1 - r**2)
        estimativas.append(p_viz / 2 * np.exp(q / 4))
    esp_viz = sum(estimativas) / len(estimativas)
    # Esperado da forma gaussiana: piso quando quase não há pares vizinhos.
    if len(cols) == 1:
        esp_g = n**2 / (4 * np.sqrt(np.pi) * sd[cols[0]])
    else:
        esp_g = n**2 / (8 * np.pi * sd[cols[0]] * sd[cols[1]] * np.sqrt(1 - r**2))
    out = pd.DataFrame({"n_secoes": n, "pares_obs": obs, "esp_viz": esp_viz, "esp_g": esp_g})
    return out, c


def _valores(c: pd.DataFrame, cols: list[str]) -> pd.Series:
    """Os valores mais repetidos de cada zona, em JSON, para a ficha."""
    ordem = [True] * len(G) + [False] * (1 + len(cols))
    rep = c[c["k"] >= 2].sort_values([*G, "k", *cols], ascending=ordem)
    rep = rep.groupby(G).head(TOP_VALORES)
    votos = rep[cols[0]].astype(str)
    for col in cols[1:]:
        votos = votos + "," + rep[col].astype(str)
    item = '{"votos":[' + votos + '],"secoes":' + rep["k"].astype(str) + "}"
    return "[" + item.groupby([rep[g] for g in G]).agg(",".join) + "]"


def _teste_candidato(d: pd.DataFrame, col: str) -> pd.DataFrame:
    """Empates de um finalista; variância e cauda ajustadas aos dados."""
    t, c = _pares(d, [col])
    lam = t["esp_viz"]
    res2 = (t["pares_obs"] - lam) ** 2
    ok = ((lam > 0) & (res2 > 0)).to_numpy()
    # log((obs-λ)²) ~ a + b·log λ + c·log N; +1,27 desfaz o viés do log de χ²₁
    x = np.column_stack(
        [np.ones(ok.sum()), np.log(lam.to_numpy()[ok]), np.log(t["n_secoes"].to_numpy()[ok])]
    )
    coef, *_ = np.linalg.lstsq(x, np.log(res2.to_numpy()[ok]), rcond=None)
    var = np.exp(coef[0] + 1.27) * lam ** coef[1] * t["n_secoes"] ** coef[2]
    z = (t["pares_obs"] - lam) / np.sqrt(var)
    zf = np.sort(z[np.isfinite(z)].to_numpy())
    if len(zf) >= NULO_T_MIN:
        gl, loc, esc = stats.t.fit(zf)
    else:
        # Poucas zonas (bases pequenas): a t ajustada seria puxada pelos próprios
        # alarmes. Usa normal com centro e escala robustos.
        gl, loc, esc = (
            np.inf,
            float(np.median(zf)),
            float(1.4826 * np.median(np.abs(zf - np.median(zf)))),
        )
    t["pares_esp"] = lam
    t["z"] = z
    t["p_value"] = np.where(lam > 0, stats.t.sf((z - loc) / esc, gl), 1.0)
    t["valores"] = _valores(c, [col]).reindex(t.index).fillna("[]")
    return t


def _teste_resultado(d: pd.DataFrame) -> pd.DataFrame:
    """Seções com o mesmo resultado para os dois finalistas: cauda binomial negativa."""
    t, c = _pares(d, ["a", "b"])
    lam = np.maximum(t["esp_viz"], t["esp_g"])
    # Var(T) = Σμ²/2 + Σμ³ (pares de Poisson), Σμ³ pela forma gaussiana, mais a
    # incerteza do esperado, média de 4 vizinhos.
    s3 = 4 * lam**2 / t["n_secoes"] * (4 / 3)
    var = np.maximum(lam + s3 + (lam / 2 + s3) / len(OFFSETS_AMBOS), lam * 1.0001)
    rr = lam**2 / (var - lam)
    t["pares_esp"] = lam
    t["z"] = (t["pares_obs"] - lam) / np.sqrt(var)
    t["p_value"] = np.where(lam > 0, stats.nbinom.sf(t["pares_obs"] - 1, rr, rr / (rr + lam)), 1.0)
    t["valores"] = _valores(c, ["a", "b"]).reindex(t.index).fillna("[]")
    return t


def _empates(
    con: duckdb.DuckDBPyConnection, fin: list[tuple[int, str]], params: ParametrosZonas
) -> pd.DataFrame:
    d = con.execute(_SQL_SECOES, {"a": fin[0][0], "b": fin[1][0]}).df()
    partes = []
    for col, (nr, nome) in zip(("a", "b"), fin, strict=True):
        dc = d[d[col] >= params.v_min]
        t = _teste_candidato(dc, col)
        t = t[t["n_secoes"] >= params.n_min]
        partes.append(t.assign(criterio="candidato", nr_votavel=nr, nm_votavel=nome))
    dr = d[(d["a"] >= params.v_min) & (d["b"] >= params.v_min)]
    t = _teste_resultado(dr)
    t = t[t["n_secoes"] >= params.n_min]
    partes.append(t.assign(criterio="resultado", nr_votavel=None, nm_votavel=None))
    e = pd.concat(partes).reset_index()
    e["q_value"] = np.nan
    for _crit, idx in e.groupby("criterio").groups.items():
        e.loc[idx, "q_value"] = benjamini_hochberg(e.loc[idx, "p_value"].to_numpy(dtype=float))
    e["anomalia"] = (e["q_value"] < params.alfa) & (e["pares_obs"] > e["pares_esp"])
    e["nr_votavel"] = e["nr_votavel"].astype("Int64")
    return e[
        [
            *G,
            "criterio",
            "nr_votavel",
            "nm_votavel",
            "n_secoes",
            "pares_obs",
            "pares_esp",
            "z",
            "p_value",
            "q_value",
            "anomalia",
            "valores",
        ]
    ]


def _totais(
    con: duckdb.DuckDBPyConnection, fin: list[tuple[int, str]]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Zonas do Brasil com o mesmo total de votos de um finalista."""
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE _tot AS
        SELECT nr_turno, nr_votavel, sg_uf, nr_zona, sum(qt_votos)::BIGINT AS total
        FROM fact_votos WHERE nr_votavel IN (?, ?) GROUP BY ALL
        """,
        [fin[0][0], fin[1][0]],
    )
    nomes = dict(fin)
    resumo = []
    chaves = con.execute("SELECT DISTINCT nr_turno, nr_votavel FROM _tot ORDER BY 1, 2").fetchall()
    for turno, nr in chaves:
        linhas = con.execute(
            "SELECT total, count(*) FROM _tot WHERE nr_turno = ? AND nr_votavel = ? GROUP BY 1",
            [turno, nr],
        ).fetchall()
        h = pd.Series(
            np.array([k for _, k in linhas], dtype=np.int64),
            index=np.array([v for v, _ in linhas], dtype=np.int64),
        )
        obs = int((h * (h - 1) // 2).sum())
        # vizinhos a 1 e 2 votos; a curvatura é desprezível com totais espalhados
        viz = [
            int((h.to_numpy() * h.reindex(h.index + dd, fill_value=0).to_numpy()).sum())
            for dd in (1, 2)
        ]
        esp = float(np.mean(viz)) / 2  # pares a +δ: cada par conta uma vez
        resumo.append(
            {
                "nr_turno": int(turno),
                "nr_votavel": int(nr),
                "nm_votavel": nomes[int(nr)],
                "zonas": int(h.sum()),
                "pares_obs": obs,
                "pares_esp": esp,
                "p_value": float(p_cauda_poisson(np.array([obs]), np.array([esp]))[0]),
            }
        )
    grupos = con.execute(
        """
        WITH rep AS (
            SELECT nr_turno, nr_votavel, total FROM _tot GROUP BY ALL HAVING count(*) >= 2
        )
        SELECT t.nr_turno, t.nr_votavel, t.total, count(*)::INTEGER AS n_zonas,
               to_json(list({'sg_uf': t.sg_uf, 'nr_zona': t.nr_zona}
                            ORDER BY t.sg_uf, t.nr_zona))::VARCHAR AS zonas
        FROM _tot t JOIN rep USING (nr_turno, nr_votavel, total)
        GROUP BY ALL ORDER BY n_zonas DESC, t.nr_turno, t.nr_votavel, t.total
        """
    ).df()
    grupos.insert(2, "nm_votavel", grupos["nr_votavel"].map(nomes))
    con.execute("DROP TABLE _tot")
    return pd.DataFrame(resumo), grupos


_SQL_ZONAS = """
WITH sec AS (
    SELECT sg_uf, nr_zona, cd_municipio, nm_municipio, count(*) AS n
    FROM dim_secao GROUP BY ALL
),
principal AS (
    SELECT sg_uf, nr_zona, arg_max(cd_municipio, n) AS cd_municipio,
           arg_max(nm_municipio, n) AS nm_municipio, count(*) AS n_municipios,
           sum(n)::INTEGER AS n_secoes
    FROM sec GROUP BY ALL
),
turnos AS (
    SELECT sg_uf, nr_zona,
           sum(CASE WHEN nr_turno = 2 THEN qt_aptos END)::INTEGER AS aptos,
           sum(CASE WHEN nr_turno = 1 THEN qt_comparecimento END)::INTEGER AS comparecimento_t1,
           sum(CASE WHEN nr_turno = 2 THEN qt_comparecimento END)::INTEGER AS comparecimento_t2,
           sum(CASE WHEN nr_turno = 1 THEN qt_validos END)::INTEGER AS validos_t1,
           sum(CASE WHEN nr_turno = 2 THEN qt_validos END)::INTEGER AS validos_t2
    FROM fact_secao_turno GROUP BY ALL
),
votos AS (
    SELECT sg_uf, nr_zona,
           sum(CASE WHEN nr_turno = 1 AND nr_votavel = $a THEN qt_votos END)::INTEGER AS votos_a_t1,
           sum(CASE WHEN nr_turno = 2 AND nr_votavel = $a THEN qt_votos END)::INTEGER AS votos_a_t2,
           sum(CASE WHEN nr_turno = 1 AND nr_votavel = $b THEN qt_votos END)::INTEGER AS votos_b_t1,
           sum(CASE WHEN nr_turno = 2 AND nr_votavel = $b THEN qt_votos END)::INTEGER AS votos_b_t2
    FROM fact_votos GROUP BY ALL
),
alarme_secao AS (
    SELECT DISTINCT sg_uf, nr_zona, cd_municipio, nr_secao, 'variacao' AS m
    FROM res_deltas WHERE anomalia
    UNION
    SELECT DISTINCT sg_uf, nr_zona, cd_municipio, nr_secao, 'biometria'
    FROM res_biometria_secoes WHERE anomalia
),
por_zona AS (
    SELECT sg_uf, nr_zona,
           count(DISTINCT (cd_municipio, nr_secao)) FILTER (WHERE m = 'variacao')
               AS alarmes_variacao,
           count(DISTINCT (cd_municipio, nr_secao)) FILTER (WHERE m = 'biometria')
               AS alarmes_biometria,
           count(DISTINCT (cd_municipio, nr_secao)) AS secoes_com_alarme
    FROM alarme_secao GROUP BY ALL
),
rep AS (
    SELECT sg_uf, nr_zona, count(*) FILTER (WHERE anomalia) AS alarmes_repeticao,
           min(greatest(q_local, q_vizinhanca)) AS q_rep
    FROM res_repeticoes GROUP BY ALL
),
emp AS (
    SELECT sg_uf, nr_zona,
           count(*) FILTER (WHERE anomalia AND criterio = 'candidato') AS alarmes_empate,
           count(*) FILTER (WHERE anomalia AND criterio = 'resultado') AS alarmes_resultado,
           min(q_value) AS q_emp
    FROM res_zonas_empates GROUP BY ALL
),
ver AS (
    SELECT sg_uf, nr_zona, count(*) FILTER (WHERE resumo = 'atencao') AS verificacoes_atencao
    FROM res_verificacoes WHERE nr_zona IS NOT NULL GROUP BY ALL
)
SELECT p.sg_uf, p.nr_zona::INTEGER AS nr_zona, p.cd_municipio AS cd_municipio_principal,
       p.nm_municipio AS nm_municipio_principal, p.n_municipios::INTEGER AS n_municipios,
       p.n_secoes, t.aptos, t.comparecimento_t1, t.comparecimento_t2, t.validos_t1, t.validos_t2,
       v.votos_a_t1, v.votos_a_t2, v.votos_b_t1, v.votos_b_t2,
       coalesce(e.alarmes_empate, 0)::INTEGER AS alarmes_empate,
       coalesce(e.alarmes_resultado, 0)::INTEGER AS alarmes_resultado,
       coalesce(r.alarmes_repeticao, 0)::INTEGER AS alarmes_repeticao,
       coalesce(z.alarmes_variacao, 0)::INTEGER AS alarmes_variacao,
       coalesce(z.alarmes_biometria, 0)::INTEGER AS alarmes_biometria,
       coalesce(z.secoes_com_alarme, 0)::INTEGER AS secoes_com_alarme,
       coalesce(w.verificacoes_atencao, 0)::INTEGER AS verificacoes_atencao,
       e.q_emp, r.q_rep
FROM principal p
LEFT JOIN turnos t USING (sg_uf, nr_zona)
LEFT JOIN votos v USING (sg_uf, nr_zona)
LEFT JOIN por_zona z USING (sg_uf, nr_zona)
LEFT JOIN rep r USING (sg_uf, nr_zona)
LEFT JOIN emp e USING (sg_uf, nr_zona)
LEFT JOIN ver w USING (sg_uf, nr_zona)
"""


def _zonas(
    con: duckdb.DuckDBPyConnection, fin: list[tuple[int, str]], params: ParametrosZonas
) -> pd.DataFrame:
    z = con.execute(_SQL_ZONAS, {"a": fin[0][0], "b": fin[1][0]}).df()
    # Concentração: seções com alarme contra o esperado pelo tamanho da zona.
    total_alarmes = int(z["secoes_com_alarme"].sum())
    z["alarmes_esperados"] = total_alarmes * z["n_secoes"] / z["n_secoes"].sum()
    z["p_concentracao"] = np.where(
        z["secoes_com_alarme"] > 0,
        p_cauda_poisson(z["secoes_com_alarme"].to_numpy(), z["alarmes_esperados"].to_numpy()),
        1.0,
    )
    z["q_concentracao"] = benjamini_hochberg(z["p_concentracao"].to_numpy(dtype=float))
    z["concentracao"] = (z["q_concentracao"] < params.alfa) & (z["secoes_com_alarme"] >= 2)
    z["alarmes_zona"] = (
        z["alarmes_empate"]
        + z["alarmes_resultado"]
        + z["alarmes_repeticao"]
        + z["concentracao"].astype(int)
    )
    # Prioridade: alarmes da própria zona primeiro, depois o menor q (p corrigido)
    # de qualquer teste da zona, que já leva em conta o número de testes.
    z["menor_q"] = z[["q_emp", "q_rep", "q_concentracao"]].min(axis=1).fillna(1.0)
    z = z.sort_values(
        ["alarmes_zona", "menor_q", "secoes_com_alarme"], ascending=[False, True, False]
    ).reset_index(drop=True)
    z["prioridade"] = np.arange(1, len(z) + 1)
    z["nr_votavel_a"], z["nr_votavel_b"] = fin[0][0], fin[1][0]
    return z.drop(columns=["q_emp", "q_rep"])


def calcular_zonas(
    con: duckdb.DuckDBPyConnection,
    params: ParametrosZonas | None = None,
    execucao_id: str = "manual",
) -> dict[str, int]:
    """Grava `res_zonas_empates`, `res_zonas`, `res_zonas_totais` e
    `res_zonas_totais_grupos`. Roda depois de repetições, deltas, urnas e
    verificações, cujos alarmes a zona soma."""
    params = params or ParametrosZonas()
    fin = finalistas(con)
    if len(fin) < 2:
        log.warning("Zonas: menos de dois finalistas; nada a calcular")
        return {}
    emp = _empates(con, fin, params)
    emp["execucao_id"] = execucao_id
    con.execute("DROP TABLE IF EXISTS res_zonas_empates")
    con.from_df(emp).create("res_zonas_empates")
    zonas = _zonas(con, fin, params)
    zonas["execucao_id"] = execucao_id
    con.execute("DROP TABLE IF EXISTS res_zonas")
    con.from_df(zonas).create("res_zonas")
    resumo, grupos = _totais(con, fin)
    for nome, df in (("res_zonas_totais", resumo), ("res_zonas_totais_grupos", grupos)):
        con.execute(f"DROP TABLE IF EXISTS {nome}")
        con.from_df(df.assign(execucao_id=execucao_id)).create(nome)
    cont = {
        "zonas_empate": int((emp["anomalia"] & (emp["criterio"] == "candidato")).sum()),
        "zonas_resultado_identico": int((emp["anomalia"] & (emp["criterio"] == "resultado")).sum()),
        "zonas_concentracao": int(zonas["concentracao"].sum()),
    }
    log.info("Zonas: %s zonas; alarmes %s", len(zonas), cont)
    return cont


EXPLICACAO_ZONAS = (
    "A análise começa pela zona eleitoral. Em cada zona e turno, conta-se quantos pares "
    "de seções deram exatamente o mesmo número de votos a um finalista (empates) e quantos "
    "pares deram o mesmo resultado aos dois finalistas ao mesmo tempo (resultado idêntico). "
    "O esperado vem dos pares a 1 e 2 votos de distância na própria zona. Somar a zona "
    "inteira encontra padrões que, valor a valor, se perdem entre milhares de testes. A "
    "zona também é testada pela concentração de seções com alarme de variação ou de "
    "biometria, contra o esperado pelo seu tamanho."
)


def _nome(nome: str) -> str:
    """'LAURO DE FREITAS' -> 'Lauro de Freitas' (partículas em minúscula)."""
    return " ".join(
        p if p in {"da", "de", "do", "das", "dos", "e"} else p.capitalize()
        for p in nome.lower().split()
    )


def montar_zonas(con: duckdb.DuckDBPyConnection, filtro: str, top: int) -> ZonasRelatorio | None:
    """Bloco `zonas` do relatório. `filtro` é a cláusula do escopo sobre
    `sg_uf`, `nr_zona` e `cd_municipio_principal`."""
    tem = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name IN "
        "('res_zonas', 'res_zonas_empates', 'res_zonas_totais')"
    ).fetchone()
    if not tem or tem[0] < 3:
        return None
    nomes = dict(finalistas(con))
    z = con.execute(f"SELECT * FROM res_zonas WHERE {filtro} ORDER BY prioridade").df()
    if z.empty:
        return None
    chaves = set(zip(z["sg_uf"], z["nr_zona"], strict=True))
    e = con.execute("SELECT * FROM res_zonas_empates").df()
    e = e[[k in chaves for k in zip(e["sg_uf"], e["nr_zona"], strict=True)]]

    def _crit(row: pd.Series) -> str:
        if row["criterio"] == "resultado":
            return "resultado idêntico dos dois finalistas"
        return f"empates de {nomes.get(int(row['nr_votavel']), row['nm_votavel'])}"

    testes = [
        TesteZonas(
            criterio=_crit(g.iloc[0]),
            zonas_testadas=len(g),
            pares_observados=int(g["pares_obs"].sum()),
            pares_esperados=round(float(g["pares_esp"].sum()), 1),
            alarmes=int(g["anomalia"].sum()),
        )
        for _, g in e.groupby(["criterio", e["nr_votavel"].fillna(0)])
    ]

    def _achado(a: pd.Series) -> AchadoZona:
        return AchadoZona(
            turno=int(a["nr_turno"]),
            criterio=_crit(a),
            pares_observados=int(a["pares_obs"]),
            pares_esperados=round(float(a["pares_esp"]), 1),
            p_value_texto=formatar_p(float(a["p_value"])),
            q_value=round(float(a["q_value"]), 4),
            raridade=raridade_texto(float(a["p_value"])),
            alarme=bool(a["anomalia"]),
            valores_mais_repetidos=[
                ValorRepetido(votos=v["votos"], secoes=v["secoes"])
                for v in json.loads(a["valores"])[:5]
            ],
        )

    def _local(r: pd.Series) -> str:
        n_mun = int(r["n_municipios"])
        local = f"{_nome(str(r['nm_municipio_principal']))}/{r['sg_uf']}, zona {r['nr_zona']}"
        if n_mun > 1:
            local += f" (e mais {n_mun - 1} município{'s' if n_mun > 2 else ''})"
        return local

    limiar = None
    sem_alarme = e[~e["anomalia"]]
    if not sem_alarme.empty:
        a0 = sem_alarme.sort_values(["q_value", "p_value"]).iloc[0]
        r0 = z[(z["sg_uf"] == a0["sg_uf"]) & (z["nr_zona"] == a0["nr_zona"])].iloc[0]
        limiar = ZonaLimiar(
            local=_local(r0), sg_uf=str(a0["sg_uf"]), nr_zona=int(a0["nr_zona"]), achado=_achado(a0)
        )

    prioritarias = []
    for _, r in z.head(top).iterrows():
        ez = e[(e["sg_uf"] == r["sg_uf"]) & (e["nr_zona"] == r["nr_zona"])]
        ez = ez[(ez["anomalia"]) | (ez["q_value"] < 0.25)].sort_values("p_value")
        achados = [_achado(a) for _, a in ez.iterrows()]
        local = _local(r)
        prioritarias.append(
            ZonaPrioritaria(
                prioridade=int(r["prioridade"]),
                local=local,
                sg_uf=str(r["sg_uf"]),
                nr_zona=int(r["nr_zona"]),
                secoes=int(r["n_secoes"]),
                com_alarme=bool(r["alarmes_zona"] > 0),
                alarmes_repeticao_por_valor=int(r["alarmes_repeticao"]),
                secoes_com_alarme_de_variacao=int(r["alarmes_variacao"]),
                secoes_com_alarme_de_biometria=int(r["alarmes_biometria"]),
                secoes_com_alarme=int(r["secoes_com_alarme"]),
                secoes_com_alarme_esperadas_pelo_tamanho=round(float(r["alarmes_esperados"]), 2),
                concentracao_de_alarmes=bool(r["concentracao"]),
                achados=achados,
            )
        )
    totais = [
        TotalZonasIgual(
            turno=int(t["nr_turno"]),
            candidato=str(t["nm_votavel"]),
            zonas=int(t["zonas"]),
            pares_de_zonas_com_o_mesmo_total=int(t["pares_obs"]),
            pares_esperados=round(float(t["pares_esp"]), 1),
            p_value_texto=formatar_p(float(t["p_value"])),
        )
        for _, t in con.execute("SELECT * FROM res_zonas_totais ORDER BY 1, 2").df().iterrows()
    ]
    return ZonasRelatorio(
        explicacao=EXPLICACAO_ZONAS,
        zonas_no_escopo=len(z),
        zonas_com_alarme=int((z["alarmes_zona"] > 0).sum()),
        testes=testes,
        prioritarias=prioritarias,
        mais_proxima_do_limiar=limiar,
        totais_iguais_brasil=totais,
    )
