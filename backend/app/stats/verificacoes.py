"""Verificações automáticas de cada alarme (T34).

Os "próximos passos" que um laudo recomendaria (conferir o boletim de urna,
ver o local de votação, os aptos, a agregação, o horário) são feitos aqui com
os dados que o sistema já tem. Cada alarme recebe uma lista de checagens:

- confere: o dado bate e não traz explicação nem problema;
- explica: há uma explicação benigna nos dados (agregação, remanejamento de
  eleitores no mesmo local, mudança de local, local especial);
- atencao: algo merece conferência (boletim diverge do arquivo publicado,
  boletim ausente, horário atípico);
- manual: depende de documento fora do sistema (ata da seção, contexto local).

Resumo do alarme: "atencao" se alguma checagem pede atenção; senão
"possivel_explicacao" se alguma explica; senão "sem_explicacao_nos_dados".
"""

from __future__ import annotations

import json
import logging
from typing import Any

import duckdb
import pandas as pd

from app.etl.modelagem import TOLERANCIA_APTOS_ABS, TOLERANCIA_APTOS_REL
from app.etl.modelagem_bu import tem_bu

log = logging.getLogger(__name__)

CHAVE = "sg_uf, cd_municipio, nr_zona, nr_secao"

# Locais com eleitorado de perfil próprio, pelo nome (sem acento, maiúsculas).
LOCAIS_ESPECIAIS = {
    "prisional": r"PRESIDIO|PENITENCI|CADEIA|PRISIONAL|DETENCAO|SOCIOEDUC|RESSOCIALIZ|"
    r"CENTRO DE RECUPERACAO|COMPLEXO PENAL",
    "indigena": r"ALDEIA|INDIGENA|FUNAI|TERRA IND",
    "quilombola": r"QUILOMB",
    "hospital": r"HOSPITAL",
    "assentamento": r"ASSENTAMENTO",
}
ENCERRAMENTO_PRECOCE_MIN = -30.0  # antes das 16h30 oficiais
ENCERRAMENTO_TARDIO_MIN = 120.0  # 19h ou depois


def _sql_especial(col: str) -> str:
    casos = " ".join(
        f"WHEN regexp_matches(strip_accents(upper({col})), '{rx}') THEN '{nome}'"
        for nome, rx in LOCAIS_ESPECIAIS.items()
    )
    return f"CASE {casos} ELSE NULL END"


def construir_mart(con: duckdb.DuckDBPyConnection) -> None:
    """mart_verif_secao: os fatos de cada seção usados nas checagens."""
    bu = tem_bu(con)
    if bu:
        diverg = f"""
            dv AS (
                SELECT f.nr_turno, f.sg_uf, f.cd_municipio, f.nr_zona, f.nr_secao,
                       sum(abs(f.qt_votos - coalesce(b.qt_votos, 0)))::INTEGER AS dif
                FROM fact_votos f
                JOIN (SELECT DISTINCT nr_turno, {CHAVE} FROM raw_bu_votos) p
                  USING (nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao)
                LEFT JOIN raw_bu_votos b
                  USING (nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao, nr_votavel)
                GROUP BY ALL
            ),
            ag AS (
                SELECT b.nr_turno, b.sg_uf, b.cd_municipio, b.nr_zona,
                       TRY_CAST(trim(s.unnest) AS INTEGER) AS nr_secao,
                       b.nr_secao AS urna_principal
                FROM fact_bu_secao b, unnest(string_split(b.ds_secoes_agregadas, '/')) AS s
                WHERE b.n_agregadas > 0
            ),"""
        juncoes = f"""
            LEFT JOIN fact_bu_secao b1 ON b1.nr_turno = 1 AND {_on("b1")}
            LEFT JOIN fact_bu_secao b2 ON b2.nr_turno = 2 AND {_on("b2")}
            LEFT JOIN dv d1 ON d1.nr_turno = 1 AND {_on("d1")}
            LEFT JOIN dv d2 ON d2.nr_turno = 2 AND {_on("d2")}
            LEFT JOIN ag g1 ON g1.nr_turno = 1 AND {_on("g1")}
            LEFT JOIN ag g2 ON g2.nr_turno = 2 AND {_on("g2")}"""
        cols_bu = """
               b1.nr_secao IS NOT NULL AS bu_t1, b2.nr_secao IS NOT NULL AS bu_t2,
               d1.dif AS bu_dif_t1, d2.dif AS bu_dif_t2,
               b1.ds_tipo_urna AS tipo_urna_t1, b2.ds_tipo_urna AS tipo_urna_t2,
               b1.min_apos_17 AS min_apos_17_t1, b2.min_apos_17 AS min_apos_17_t2,
               coalesce(b1.n_agregadas, 0) AS recebeu_agregadas_t1,
               coalesce(b2.n_agregadas, 0) AS recebeu_agregadas_t2,
               g1.urna_principal AS agregada_em_t1, g2.urna_principal AS agregada_em_t2,
               b2.taxa_biom_sem_hab AS taxa_biom_t2"""
    else:
        diverg = ""
        juncoes = ""
        cols_bu = """
               NULL::BOOLEAN AS bu_t1, NULL::BOOLEAN AS bu_t2,
               NULL::INTEGER AS bu_dif_t1, NULL::INTEGER AS bu_dif_t2,
               NULL::VARCHAR AS tipo_urna_t1, NULL::VARCHAR AS tipo_urna_t2,
               NULL::DOUBLE AS min_apos_17_t1, NULL::DOUBLE AS min_apos_17_t2,
               0 AS recebeu_agregadas_t1, 0 AS recebeu_agregadas_t2,
               NULL::INTEGER AS agregada_em_t1, NULL::INTEGER AS agregada_em_t2,
               NULL::DOUBLE AS taxa_biom_t2"""
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mart_verif_secao AS
        WITH s1 AS (SELECT * FROM fact_secao_turno WHERE nr_turno = 1),
             s2 AS (SELECT * FROM fact_secao_turno WHERE nr_turno = 2),
             loc AS (
                SELECT nr_turno, sg_uf, cd_municipio, nr_zona, nr_local_votacao,
                       sum(qt_aptos)::INTEGER AS aptos_local, count(*) AS secoes_local
                FROM fact_secao_turno GROUP BY ALL
             ),{diverg}
             base AS (SELECT * FROM dim_secao)
        SELECT base.sg_uf, base.cd_municipio, base.nr_zona, base.nr_secao, base.nm_municipio,
               base.situacao_reconciliacao,
               s1.nr_local_votacao AS local_t1, s2.nr_local_votacao AS local_t2,
               s1.nm_local_votacao AS nm_local_t1, s2.nm_local_votacao AS nm_local_t2,
               coalesce({_sql_especial("coalesce(s2.nm_local_votacao, s1.nm_local_votacao)")},
                        NULL) AS local_especial,
               s1.qt_aptos AS aptos_t1, s2.qt_aptos AS aptos_t2,
               s1.qt_comparecimento AS comp_t1, s2.qt_comparecimento AS comp_t2,
               l1.aptos_local AS aptos_local_t1, l2.aptos_local AS aptos_local_t2,
               l1.secoes_local AS secoes_local_t1, l2.secoes_local AS secoes_local_t2,
               {cols_bu}
        FROM base
        LEFT JOIN s1 ON {_on("s1", "base")}
        LEFT JOIN s2 ON {_on("s2", "base")}
        LEFT JOIN loc l1 ON l1.nr_turno = 1 AND l1.sg_uf = base.sg_uf
             AND l1.cd_municipio = base.cd_municipio AND l1.nr_zona = base.nr_zona
             AND l1.nr_local_votacao = s1.nr_local_votacao
        LEFT JOIN loc l2 ON l2.nr_turno = 2 AND l2.sg_uf = base.sg_uf
             AND l2.cd_municipio = base.cd_municipio AND l2.nr_zona = base.nr_zona
             AND l2.nr_local_votacao = s2.nr_local_votacao
        {juncoes}
        """
    )


def _on(a: str, b: str = "base") -> str:
    return " AND ".join(f"{a}.{k} = {b}.{k}" for k in CHAVE.split(", "))


# --------------------------------------------------------------- regras
def _n(x: Any) -> str:
    return f"{int(x):,}".replace(",", ".")


def checagens_secao(r: dict[str, Any], tem_boletim: bool) -> list[dict[str, str]]:
    """Checagens de uma seção a partir da sua linha em mart_verif_secao."""
    c: list[dict[str, str]] = []

    def add(codigo: str, titulo: str, status: str, detalhe: str) -> None:
        c.append({"codigo": codigo, "titulo": titulo, "status": status, "detalhe": detalhe})

    if tem_boletim:
        ausentes = [t for t, k in ((1, "bu_t1"), (2, "bu_t2")) if not r.get(k)]
        # O arquivo do BU só lista votáveis com voto: seção sem votante não aparece.
        sem_votante = [t for t in ausentes if (r.get(f"comp_t{t}") or 0) == 0]
        faltam = [t for t in ausentes if t not in sem_votante]
        difs = [(t, r.get(f"bu_dif_t{t}")) for t in (1, 2)]
        if sem_votante:
            add(
                "boletim_vazio",
                "Seção sem votantes",
                "explica",
                "Ninguém votou na seção no "
                + " e no ".join(f"{t}º turno" for t in sem_votante)
                + "; por isso ela não aparece no arquivo do boletim de urna, que só lista "
                "candidatos com voto.",
            )
        if faltam and not (r.get("agregada_em_t1") or r.get("agregada_em_t2")):
            add(
                "boletim",
                "Boletim de urna × arquivo publicado",
                "atencao",
                "Não há boletim de urna da seção no "
                + " e no ".join(f"{t}º turno" for t in faltam)
                + ", e ela não consta como agregada a outra urna.",
            )
        elif any(d for _, d in difs if d):
            txt = "; ".join(f"{t}º turno: {_n(d)} votos de diferença" for t, d in difs if d)
            add(
                "boletim",
                "Boletim de urna × arquivo publicado",
                "atencao",
                f"Os votos do boletim não batem com o arquivo publicado ({txt}).",
            )
        else:
            add(
                "boletim",
                "Boletim de urna × arquivo publicado",
                "confere",
                "Os votos de cada candidato no boletim de urna são iguais aos do arquivo "
                "publicado, nos turnos em que a seção teve boletim.",
            )
        for t in (1, 2):
            tipo = r.get(f"tipo_urna_t{t}")
            if tipo and tipo != "Apurada":
                add("urna", "Tipo de urna", "atencao", f"{t}º turno: urna do tipo '{tipo}'.")
    # local de votação
    l1, l2 = r.get("local_t1"), r.get("local_t2")
    if l1 is not None and l2 is not None and l1 != l2:
        add(
            "local",
            "Local de votação",
            "explica",
            f"A seção mudou de local entre os turnos ({r.get('nm_local_t1')} → "
            f"{r.get('nm_local_t2')}).",
        )
    elif l1 is not None or l2 is not None:
        add(
            "local",
            "Local de votação",
            "confere",
            f"Mesmo local nos dois turnos: {r.get('nm_local_t2') or r.get('nm_local_t1')}.",
        )
    if r.get("local_especial"):
        add(
            "especial",
            "Local de perfil próprio",
            "explica",
            f"Pelo nome, o local é de tipo {r['local_especial']}: eleitorado com padrão "
            "próprio de votação e de comparecimento.",
        )
    # aptos e remanejamento
    a1, a2 = r.get("aptos_t1"), r.get("aptos_t2")
    if a1 is not None and a2 is not None:
        tolerancia = max(TOLERANCIA_APTOS_ABS, TOLERANCIA_APTOS_REL * max(a1, a2))
        if a1 == a2:
            add("aptos", "Eleitores aptos", "confere", f"{_n(a1)} aptos nos dois turnos.")
        elif abs(a2 - a1) <= tolerancia:
            add(
                "aptos",
                "Eleitores aptos",
                "confere",
                f"Os aptos variaram pouco ({_n(a1)} → {_n(a2)}), dentro do normal de "
                "atualização do cadastro entre os turnos.",
            )
        else:
            al1, al2 = r.get("aptos_local_t1"), r.get("aptos_local_t2")
            if al1 is not None and al1 == al2 and l1 == l2:
                add(
                    "aptos",
                    "Eleitores aptos",
                    "explica",
                    f"Os aptos da seção mudaram ({_n(a1)} → {_n(a2)}), mas o total do local "
                    f"ficou igual ({_n(al1)}): eleitores remanejados entre seções do mesmo "
                    "local.",
                )
            else:
                add(
                    "aptos",
                    "Eleitores aptos",
                    "atencao",
                    f"Os aptos mudaram de {_n(a1)} para {_n(a2)} sem remanejamento visível "
                    "no local: conferir o cadastro da seção nos dois turnos.",
                )
    # agregação
    for t in (1, 2):
        if r.get(f"agregada_em_t{t}"):
            add(
                "agregacao",
                "Agregação",
                "explica",
                f"{t}º turno: a seção foi agregada à urna da seção {r[f'agregada_em_t{t}']}.",
            )
        if r.get(f"recebeu_agregadas_t{t}"):
            add(
                "agregacao",
                "Agregação",
                "explica",
                f"{t}º turno: a urna desta seção recebeu {r[f'recebeu_agregadas_t{t}']} "
                "seção(ões) agregada(s).",
            )
    # horário
    if tem_boletim:
        for t in (1, 2):
            m = r.get(f"min_apos_17_t{t}")
            if m is None or pd.isna(m):
                continue
            if m < ENCERRAMENTO_PRECOCE_MIN:
                add(
                    "horario",
                    "Horário de encerramento",
                    "atencao",
                    f"{t}º turno: a urna encerrou {_n(-m)} minutos antes das 17h oficiais.",
                )
            elif m >= ENCERRAMENTO_TARDIO_MIN:
                add(
                    "horario",
                    "Horário de encerramento",
                    "confere" if t == 2 else "explica",
                    f"{t}º turno: a urna encerrou {_n(m)} minutos depois das 17h oficiais"
                    + (" (prorrogação até as 19h)." if t == 2 else " (fila)."),
                )
    add(
        "manual",
        "Ata da seção e contexto local",
        "manual",
        "Fora do sistema: conferir a ata da mesa receptora e eventos locais no dia "
        "(acesso, clima, transporte, ocorrências).",
    )
    return c


def resumo(checagens: list[dict[str, str]]) -> str:
    st = {x["status"] for x in checagens}
    if "atencao" in st:
        return "atencao"
    if "explica" in st:
        return "possivel_explicacao"
    return "sem_explicacao_nos_dados"


# ------------------------------------------------------------- execução
def _linhas(
    con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None
) -> list[dict[str, Any]]:
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description or []]
    return [dict(zip(cols, x, strict=True)) for x in cur.fetchall()]


def calcular_verificacoes(con: duckdb.DuckDBPyConnection, exec_id: str) -> dict[str, int]:
    """Grava res_verificacoes: uma linha por alarme, com as checagens em JSON."""
    construir_mart(con)
    bu = tem_bu(con)
    saida: list[dict[str, Any]] = []

    def por_secao(chaves: list[tuple[Any, ...]]) -> dict[tuple[Any, ...], dict[str, Any]]:
        if not chaves:
            return {}
        marc = ", ".join(["(?, ?, ?, ?)"] * len(chaves))
        rows = _linhas(
            con,
            f"SELECT * FROM mart_verif_secao WHERE ({CHAVE}) IN ({marc})",
            [v for k in chaves for v in k],
        )
        return {(r["sg_uf"], r["cd_municipio"], r["nr_zona"], r["nr_secao"]): r for r in rows}

    # 1. Variações entre turnos e saltos a partir de zero (por seção)
    deltas = _linhas(
        con,
        f"SELECT DISTINCT {CHAVE}, tipo FROM res_deltas WHERE anomalia ORDER BY {CHAVE}",
    )
    # 2. Biometria fora do padrão (por seção)
    biom = (
        _linhas(con, f"SELECT {CHAVE} FROM res_biometria_secoes")
        if con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = "
            "'res_biometria_secoes'"
        ).fetchall()[0][0]
        else []
    )
    chaves = {(d["sg_uf"], d["cd_municipio"], d["nr_zona"], d["nr_secao"]) for d in deltas}
    chaves |= {(b["sg_uf"], b["cd_municipio"], b["nr_zona"], b["nr_secao"]) for b in biom}
    mart = por_secao(sorted(chaves))
    tipos: dict[tuple[Any, ...], set[str]] = {}
    for d in deltas:
        k = (d["sg_uf"], d["cd_municipio"], d["nr_zona"], d["nr_secao"])
        tipos.setdefault(k, set()).add("variacao" if d["tipo"] == "delta_extremo" else "salto_zero")
    for b in biom:
        tipos.setdefault((b["sg_uf"], b["cd_municipio"], b["nr_zona"], b["nr_secao"]), set()).add(
            "biometria"
        )
    for k, mods in tipos.items():
        r = mart.get(k)
        if r is None:
            continue
        ch = checagens_secao(r, bu)
        for mod in sorted(mods):
            saida.append(
                {
                    "modulo": mod,
                    "alarme_id": "-".join(str(x) for x in k),
                    "sg_uf": k[0],
                    "cd_municipio": k[1],
                    "nm_municipio": r["nm_municipio"],
                    "nr_zona": k[2],
                    "nr_secao": k[3],
                    "resumo": resumo(ch),
                    "checagens": json.dumps(ch, ensure_ascii=False),
                }
            )

    # 3. Repetições (por agrupamento): locais e checagens das seções
    reps = _linhas(
        con,
        "SELECT id, nr_turno, nr_votavel, sg_uf, nr_zona, qt_votos, nm_municipio_principal "
        "FROM res_repeticoes WHERE anomalia",
    )
    for rp in reps:
        secs = _linhas(
            con,
            """SELECT m.* FROM fact_votos f JOIN mart_verif_secao m
                 USING (sg_uf, cd_municipio, nr_zona, nr_secao)
               WHERE f.nr_turno = ? AND f.nr_votavel = ? AND f.sg_uf = ? AND f.nr_zona = ?
                 AND f.qt_votos = ?""",
            [rp["nr_turno"], rp["nr_votavel"], rp["sg_uf"], rp["nr_zona"], rp["qt_votos"]],
        )
        locais: dict[str, int] = {}
        for s in secs:
            nome = s["nm_local_t2"] or s["nm_local_t1"] or "?"
            locais[nome] = locais.get(nome, 0) + 1
        maior = max(locais.values()) if locais else 0
        ch = []
        ch.append(
            {
                "codigo": "locais",
                "titulo": "Locais de votação",
                "status": "explica" if maior >= 3 else "confere",
                "detalhe": f"{_n(len(secs))} seções em {_n(len(locais))} locais; o maior "
                f"reúne {_n(maior)} delas"
                + (
                    " (seções do mesmo local tendem a votar parecido)."
                    if maior >= 3
                    else "; as seções estão espalhadas pela zona."
                ),
            }
        )
        esp = sorted({s["local_especial"] for s in secs if s["local_especial"]})
        if esp:
            ch.append(
                {
                    "codigo": "especial",
                    "titulo": "Locais de perfil próprio",
                    "status": "explica",
                    "detalhe": "Há seções em locais de tipo " + ", ".join(esp) + ".",
                }
            )
        if bu:
            dif = [s for s in secs if (s.get("bu_dif_t1") or 0) or (s.get("bu_dif_t2") or 0)]
            ch.append(
                {
                    "codigo": "boletim",
                    "titulo": "Boletim de urna × arquivo publicado",
                    "status": "atencao" if dif else "confere",
                    "detalhe": (
                        f"{_n(len(dif))} seção(ões) com votos do boletim diferentes do arquivo."
                        if dif
                        else "Os votos dos boletins de todas as seções batem com o arquivo "
                        "publicado."
                    ),
                }
            )
        ch.append(
            {
                "codigo": "manual",
                "titulo": "Ata e contexto local",
                "status": "manual",
                "detalhe": "Fora do sistema: conferir as atas e o perfil das seções no local.",
            }
        )
        saida.append(
            {
                "modulo": "repeticao",
                "alarme_id": rp["id"],
                "sg_uf": rp["sg_uf"],
                "cd_municipio": None,
                "nm_municipio": rp["nm_municipio_principal"],
                "nr_zona": rp["nr_zona"],
                "nr_secao": None,
                "resumo": resumo(ch),
                "checagens": json.dumps(ch, ensure_ascii=False),
            }
        )

    # 4. Dígitos (por município ou UF): boletins e urnas do grupo
    digs = _linhas(
        con,
        "SELECT nivel, nr_turno, nr_votavel, sg_uf, cd_municipio, nm_municipio "
        "FROM res_benford WHERE anomalia",
    )
    for dg in digs:
        filtro = "sg_uf = ?" + (" AND cd_municipio = ?" if dg["cd_municipio"] is not None else "")
        params = [dg["sg_uf"]] + ([dg["cd_municipio"]] if dg["cd_municipio"] is not None else [])
        t = dg["nr_turno"]
        st = _linhas(
            con,
            f"""SELECT count(*) AS n,
                      count(*) FILTER (WHERE coalesce(bu_dif_t{t}, 0) > 0) AS diverge,
                      count(*) FILTER (WHERE NOT coalesce(bu_t{t}, FALSE)) AS sem_bu,
                      count(*) FILTER (WHERE coalesce(tipo_urna_t{t}, 'Apurada') <> 'Apurada')
                          AS outras_urnas
               FROM mart_verif_secao WHERE {filtro}""",
            params,
        )[0]
        ch = []
        if bu:
            ok = st["diverge"] == 0 and st["outras_urnas"] == 0
            ch.append(
                {
                    "codigo": "boletim",
                    "titulo": "Boletins de urna do grupo",
                    "status": "confere" if ok else "atencao",
                    "detalhe": (
                        f"Os boletins das {_n(st['n'])} seções batem com o arquivo publicado e "
                        "todas as urnas foram apuradas eletronicamente (nenhum boletim "
                        "recuperado ou votação em cédula)."
                        if ok
                        else f"{_n(st['diverge'])} seção(ões) com boletim diferente do arquivo "
                        f"e {_n(st['outras_urnas'])} urna(s) não apurada(s) eletronicamente."
                    ),
                }
            )
        ch.append(
            {
                "codigo": "manual",
                "titulo": "Boletins impressos",
                "status": "manual",
                "detalhe": "Fora do sistema: comparar boletins impressos de uma amostra de "
                "seções do município com os valores publicados.",
            }
        )
        alvo = dg["nm_municipio"] or f"UF {dg['sg_uf']}"
        saida.append(
            {
                "modulo": "digitos",
                "alarme_id": f"{dg['nivel']}-{t}-{dg['nr_votavel']}-{dg['sg_uf']}-"
                f"{dg['cd_municipio']}",
                "sg_uf": dg["sg_uf"],
                "cd_municipio": dg["cd_municipio"],
                "nm_municipio": alvo,
                "nr_zona": None,
                "nr_secao": None,
                "resumo": resumo(ch),
                "checagens": json.dumps(ch, ensure_ascii=False),
            }
        )

    df = pd.DataFrame(
        saida,
        columns=[
            "modulo",
            "alarme_id",
            "sg_uf",
            "cd_municipio",
            "nm_municipio",
            "nr_zona",
            "nr_secao",
            "resumo",
            "checagens",
        ],
    )
    # Os alarmes de dígitos não têm seção (None): sem o tipo inteiro anulável
    # o pandas passaria as chaves para float e a API devolveria 34134.0.
    df = df.astype({"cd_municipio": "Int64", "nr_zona": "Int64", "nr_secao": "Int64"})
    df["id_execucao"] = exec_id
    con.execute("DROP TABLE IF EXISTS res_verificacoes")
    con.from_df(df).create("res_verificacoes")
    contagem = df.groupby("resumo").size().to_dict() if len(df) else {}
    log.info("Verificações: %s alarmes; %s", len(df), contagem)
    return {"verificacoes_atencao": int(contagem.get("atencao", 0))}
