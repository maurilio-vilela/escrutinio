"""Rotas do Boletim de Urna: horário de encerramento, biometria, seções
extremas e agregação oficial (T33). Números prontos do motor estatístico."""

from __future__ import annotations

from typing import Annotated, Any

import duckdb
from fastapi import APIRouter, Depends, Query

from app.api.consulta import Filtros, linhas, paginar
from app.api.deps import get_con, tabela_existe
from app.schemas.api import Pagina

Con = Annotated[duckdb.DuckDBPyConnection, Depends(get_con)]

router = APIRouter(prefix="/urnas", tags=["boletim de urna"])

_TABELAS = (
    "res_urnas_faixas",
    "res_urnas_efeito",
    "res_biometria_resumo",
    "res_biometria_associacao",
    "res_extremos",
    "res_agregacao_oficial",
)


@router.get("/resumo")
def resumo(con: Con) -> dict[str, Any]:
    """Tudo o que a página de urnas mostra, de uma vez. `disponivel` é falso
    quando o Boletim de Urna não foi carregado."""
    if not all(tabela_existe(con, t) for t in _TABELAS):
        return {"disponivel": False}
    fin = linhas(
        con,
        "SELECT nr_votavel, coalesce(nm_urna, nm_votavel) AS nome, sg_partido FROM dim_votavel "
        "WHERE finalista AND nr_turno = 1 ORDER BY qt_votos_total DESC",
    )
    fuso = linhas(
        con,
        "SELECT fuso_h, count(*) AS municipios FROM dim_fuso_municipio WHERE nr_turno = 2 "
        "GROUP BY 1 ORDER BY 1",
    )
    alarmes_tardias = linhas(
        con,
        """
        WITH t AS (
            SELECT sg_uf, cd_municipio, nr_zona, nr_secao, min_apos_17 >= 16 AS tardia
            FROM fact_bu_secao WHERE nr_turno = 2 AND sg_uf <> 'ZZ'
        ),
        a AS (SELECT DISTINCT sg_uf, cd_municipio, nr_zona, nr_secao FROM res_deltas
              WHERE anomalia)
        SELECT t.tardia, count(*) AS secoes,
               count(a.nr_secao) AS secoes_com_alarme_de_variacao
        FROM t LEFT JOIN a USING (sg_uf, cd_municipio, nr_zona, nr_secao)
        GROUP BY 1 ORDER BY 1
        """,
    )
    return {
        "disponivel": True,
        "finalistas": fin,
        "faixas": linhas(
            con, "SELECT * FROM res_urnas_faixas ORDER BY nr_turno, abrangencia, ordem"
        ),
        "efeito": linhas(con, "SELECT * FROM res_urnas_efeito"),
        "alarmes_variacao_tardias": alarmes_tardias,
        "fuso": fuso,
        "biometria_resumo": linhas(con, "SELECT * FROM res_biometria_resumo"),
        "biometria_associacao": linhas(con, "SELECT * FROM res_biometria_associacao"),
        "biometria_n_anomalias": linhas(con, "SELECT count(*) AS n FROM res_biometria_secoes")[0][
            "n"
        ],
        "extremos": linhas(con, "SELECT * FROM res_extremos"),
        "agregacao": linhas(con, "SELECT * FROM res_agregacao_oficial")[0],
    }


@router.get("/biometria/secoes")
def biometria_secoes(
    con: Con,
    uf: Annotated[str | None, Query(pattern="^[A-Z]{2}$")] = None,
    limite: Annotated[int, Query(ge=1, le=500)] = 50,
    cursor: str | None = None,
) -> Pagina[dict[str, Any]]:
    """Seções do 2º turno com liberação sem biometria fora do padrão do grupo."""
    if not tabela_existe(con, "res_biometria_secoes"):
        return Pagina[dict[str, Any]](itens=[], total=0)
    itens, total, prox = paginar(
        con,
        "sg_uf, cd_municipio, nm_municipio, nr_zona, nr_secao, qt_biom_sem_hab, "
        "qt_comparecimento_bu, taxa, taxa_t1, grupo, mediana_grupo, z, p_value, q_value",
        "res_biometria_secoes",
        Filtros().igual("sg_uf", uf),
        "p_value, z DESC",
        limite,
        cursor,
    )
    return Pagina[dict[str, Any]](itens=itens, total=total, proximo_cursor=prox)
