"""Rotas da análise por zona (T36): ranking das zonas, ficha da zona com as
suas seções e zonas do Brasil com o mesmo total. Números prontos do motor
estatístico (`app/stats/zonas.py`)."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.api.consulta import Filtros, linhas, paginar
from app.api.deps import calculo_limitado, exigir_tabela, get_con, tabela_existe
from app.schemas.api import Pagina

Con = Annotated[duckdb.DuckDBPyConnection, Depends(get_con)]
router = APIRouter(prefix="/zonas", tags=["zonas"])

_TABELAS = ("res_zonas", "res_zonas_empates", "res_zonas_totais", "res_zonas_totais_grupos")

# Ordenação no servidor (a lista é paginada): nome → ORDER BY.
_ORDEM = {
    "prioridade": "prioridade",
    "secoes_com_alarme": "secoes_com_alarme DESC, prioridade",
    "n_secoes": "n_secoes DESC, prioridade",
    "uf": "sg_uf, nr_zona",
}


def _finalistas(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    return linhas(
        con,
        "SELECT nr_votavel, coalesce(nm_urna, nm_votavel) AS nome, sg_partido FROM dim_votavel "
        "WHERE finalista AND nr_turno = 1 ORDER BY qt_votos_total DESC",
    )


def _json(itens: list[dict[str, Any]], *campos: str) -> list[dict[str, Any]]:
    for i in itens:
        for c in campos:
            if isinstance(i.get(c), str):
                i[c] = json.loads(i[c])
    return itens


@router.get("/resumo")
def resumo(con: Con) -> dict[str, Any]:
    """Panorama: quantas zonas têm cada alarme e as zonas com o mesmo total.
    `disponivel` é falso antes de o motor estatístico rodar a análise por zona."""
    if not all(tabela_existe(con, t) for t in _TABELAS):
        return {"disponivel": False}
    cont = linhas(
        con,
        """
        SELECT count(*) AS zonas,
               count(*) FILTER (WHERE alarmes_zona > 0) AS zonas_com_alarme,
               count(*) FILTER (WHERE alarmes_empate > 0) AS zonas_empate,
               count(*) FILTER (WHERE alarmes_resultado > 0) AS zonas_resultado,
               count(*) FILTER (WHERE alarmes_repeticao > 0) AS zonas_repeticao,
               count(*) FILTER (WHERE concentracao) AS zonas_concentracao,
               sum(n_secoes)::INTEGER AS secoes
        FROM res_zonas
        """,
    )[0]
    testes = linhas(
        con,
        """
        SELECT criterio, nr_votavel, count(*) AS testes,
               sum(pares_obs)::BIGINT AS pares_obs, sum(pares_esp) AS pares_esp,
               count(*) FILTER (WHERE anomalia) AS alarmes
        FROM res_zonas_empates GROUP BY ALL ORDER BY criterio, nr_votavel
        """,
    )
    return {
        "disponivel": True,
        "finalistas": _finalistas(con),
        "contagens": cont,
        "testes": testes,
        "totais": linhas(con, "SELECT * EXCLUDE (execucao_id) FROM res_zonas_totais ORDER BY 1, 2"),
    }


@router.get("")
def listar_zonas(
    con: Con,
    uf: Annotated[str | None, Query(pattern="^[A-Z]{2}$")] = None,
    apenas_alarmes: bool = False,
    ordem: Literal["prioridade", "secoes_com_alarme", "n_secoes", "uf"] = "prioridade",
    limite: Annotated[int, Query(ge=1, le=500)] = 50,
    cursor: str | None = None,
) -> Pagina[dict[str, Any]]:
    """Zonas em ordem de prioridade: primeiro as que têm alarmes próprios, depois
    pelo menor q de qualquer teste da zona."""
    exigir_tabela(con, "res_zonas")
    f = Filtros().igual("sg_uf", uf)
    if apenas_alarmes:
        f.condicao("(alarmes_zona > 0 OR secoes_com_alarme > 0)")
    itens, total, prox = paginar(
        con, "* EXCLUDE (execucao_id)", "res_zonas", f, _ORDEM[ordem], limite, cursor
    )
    return Pagina[dict[str, Any]](itens=itens, total=total, proximo_cursor=prox)


@router.get("/totais/grupos")
def grupos_totais(
    con: Con,
    turno: Annotated[int | None, Query(ge=1, le=2)] = None,
    candidato: int | None = None,
    limite: Annotated[int, Query(ge=1, le=500)] = 50,
    cursor: str | None = None,
) -> Pagina[dict[str, Any]]:
    """Grupos de zonas do Brasil com exatamente o mesmo total de votos de um finalista."""
    exigir_tabela(con, "res_zonas_totais_grupos")
    f = Filtros().igual("nr_turno", turno).igual("nr_votavel", candidato)
    itens, total, prox = paginar(
        con,
        "* EXCLUDE (execucao_id)",
        "res_zonas_totais_grupos",
        f,
        "n_zonas DESC, nr_turno, nr_votavel, total",
        limite,
        cursor,
    )
    return Pagina[dict[str, Any]](itens=_json(itens, "zonas"), total=total, proximo_cursor=prox)


_SQL_SECOES = """
WITH v AS (
    SELECT nr_turno, cd_municipio, nr_secao,
           sum(CASE WHEN nr_votavel = $a THEN qt_votos ELSE 0 END)::INTEGER AS votos_a,
           sum(CASE WHEN nr_votavel = $b THEN qt_votos ELSE 0 END)::INTEGER AS votos_b
    FROM fact_votos WHERE sg_uf = $uf AND nr_zona = $zona GROUP BY ALL
),
s AS (
    SELECT st.nr_turno, st.cd_municipio, st.nm_municipio, st.nr_secao, st.nm_local_votacao,
           st.qt_aptos, st.qt_comparecimento, st.qt_validos,
           coalesce(v.votos_a, 0) AS votos_a, coalesce(v.votos_b, 0) AS votos_b
    FROM fact_secao_turno st LEFT JOIN v USING (nr_turno, cd_municipio, nr_secao)
    WHERE st.sg_uf = $uf AND st.nr_zona = $zona
),
marcadas AS (
    -- quantas outras seções da zona, no mesmo turno, têm o mesmo valor
    SELECT *,
           CASE WHEN votos_a >= $vmin
                THEN count(*) OVER (PARTITION BY nr_turno, votos_a) - 1 ELSE 0 END AS iguais_a,
           CASE WHEN votos_b >= $vmin
                THEN count(*) OVER (PARTITION BY nr_turno, votos_b) - 1 ELSE 0 END AS iguais_b,
           CASE WHEN votos_a >= $vmin AND votos_b >= $vmin
                THEN count(*) OVER (PARTITION BY nr_turno, votos_a, votos_b) - 1 ELSE 0 END
               AS iguais_resultado
    FROM s
)
SELECT coalesce(m1.cd_municipio, m2.cd_municipio) AS cd_municipio,
       coalesce(m1.nm_municipio, m2.nm_municipio) AS nm_municipio,
       coalesce(m1.nr_secao, m2.nr_secao) AS nr_secao,
       coalesce(m2.nm_local_votacao, m1.nm_local_votacao) AS nm_local_votacao,
       m1.qt_aptos AS aptos_t1, m2.qt_aptos AS aptos_t2,
       m1.qt_comparecimento AS comparecimento_t1, m2.qt_comparecimento AS comparecimento_t2,
       m1.votos_a AS votos_a_t1, m2.votos_a AS votos_a_t2,
       m1.votos_b AS votos_b_t1, m2.votos_b AS votos_b_t2,
       m1.iguais_a AS iguais_a_t1, m2.iguais_a AS iguais_a_t2,
       m1.iguais_b AS iguais_b_t1, m2.iguais_b AS iguais_b_t2,
       m1.iguais_resultado AS iguais_resultado_t1, m2.iguais_resultado AS iguais_resultado_t2,
       EXISTS (SELECT 1 FROM res_deltas d WHERE d.anomalia AND d.sg_uf = $uf
               AND d.cd_municipio = coalesce(m1.cd_municipio, m2.cd_municipio)
               AND d.nr_secao = coalesce(m1.nr_secao, m2.nr_secao)
               AND d.nr_zona = $zona) AS alarme_variacao
FROM marcadas m1 FULL JOIN marcadas m2
  ON m2.nr_turno = 2 AND m1.nr_turno = 1
 AND m1.cd_municipio = m2.cd_municipio AND m1.nr_secao = m2.nr_secao
WHERE coalesce(m1.nr_turno, 1) = 1 AND coalesce(m2.nr_turno, 2) = 2
ORDER BY 1, 3
"""


@router.get("/{uf}/{zona}")
def ficha_zona(
    con: Con,
    uf: Annotated[str, Path(pattern="^[A-Z]{2}$")],
    zona: int,
) -> dict[str, Any]:
    """Tudo sobre a zona: resumo, testes por turno e critério, valores mais
    repetidos e cada seção com os votos dos finalistas nos dois turnos e
    quantas outras seções da zona repetem o mesmo número."""
    exigir_tabela(con, "res_zonas")
    z = linhas(
        con,
        "SELECT * EXCLUDE (execucao_id) FROM res_zonas WHERE sg_uf = ? AND nr_zona = ?",
        [uf, zona],
    )
    if not z:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Zona não encontrada.")
    fin = _finalistas(con)
    testes = _json(
        linhas(
            con,
            "SELECT * EXCLUDE (execucao_id, sg_uf, nr_zona) FROM res_zonas_empates "
            "WHERE sg_uf = ? AND nr_zona = ? ORDER BY nr_turno, criterio DESC, nr_votavel",
            [uf, zona],
        ),
        "valores",
    )
    repeticoes = linhas(
        con,
        "SELECT id, nr_turno, nr_votavel, nm_votavel, qt_votos, obs, p_combinado, anomalia "
        "FROM res_repeticoes WHERE sg_uf = ? AND nr_zona = ? ORDER BY p_combinado LIMIT 20",
        [uf, zona],
    )
    vmin = linhas(
        con,
        "SELECT coalesce(json_extract(parametros, '$.zonas.v_min')::INTEGER, 5) AS v "
        "FROM res_execucoes ORDER BY concluida_em DESC LIMIT 1",
    )
    params = {
        "a": fin[0]["nr_votavel"],
        "b": fin[1]["nr_votavel"],
        "uf": uf,
        "zona": zona,
        "vmin": vmin[0]["v"] if vmin else 5,
    }
    # A zona existe (senão já foi 404): a chave do cache não é inventável.
    secoes = calculo_limitado(("zona", uf, zona), lambda: linhas(con, _SQL_SECOES, params))
    return {
        "zona": z[0],
        "finalistas": fin,
        "testes": testes,
        "repeticoes": repeticoes,
        "secoes": secoes,
    }
