"""Eleitores e votantes comparados à população dos municípios (T41).

Descritivo, não estatístico: não gera alarme. Mais votantes do que moradores
mostra que parte dos eleitores tem domicílio eleitoral no município sem morar
nele; a Lei 9.504/97 (art. 92) prevê revisão do eleitorado nesses casos.
"""

from __future__ import annotations

import csv
import io
from typing import Annotated, Any

import duckdb
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.api.consulta import linhas
from app.api.deps import calculo_limitado, exigir_tabela, get_con, recorte_existe
from app.schemas.api import (
    ClassePopulacao,
    FinalistaMunicipio,
    MunicipioPopulacao,
    ResumoPopulacao,
    UfPopulacao,
)

Con = Annotated[duckdb.DuckDBPyConnection, Depends(get_con)]
UFParam = Annotated[str | None, Query(min_length=2, max_length=2, pattern="^[A-Z]{2}$")]

router = APIRouter(prefix="/populacao", tags=["eleitores e população"])

TABELA = "mart_eleitores_populacao"
DESTACADAS = ("acima", "proximo", "parecido")


@router.get("/resumo", response_model=ResumoPopulacao)
def resumo(con: Con) -> ResumoPopulacao:
    """Contagem de municípios por faixa, no Brasil e em cada UF."""
    return calculo_limitado(("populacao", "resumo"), lambda: _resumo(con))


def _resumo(con: duckdb.DuckDBPyConnection) -> ResumoPopulacao:
    exigir_tabela(con, TABELA)
    ufs = [
        UfPopulacao(**r)
        for r in linhas(
            con,
            f"""
            SELECT sg_uf, count(*)::INTEGER AS municipios,
                   count(*) FILTER (WHERE classe = 'acima')::INTEGER AS acima,
                   count(*) FILTER (WHERE classe = 'proximo')::INTEGER AS proximo,
                   count(*) FILTER (WHERE classe = 'parecido')::INTEGER AS parecido,
                   max(razao_max) AS maior_razao,
                   sum(votantes_t2)::BIGINT AS votantes_t2,
                   sum(pop_censo_2022)::BIGINT AS pop_censo_2022,
                   sum(pop_estimada_2026)::BIGINT AS pop_estimada_2026
            FROM {TABELA} GROUP BY sg_uf ORDER BY sg_uf
            """,
            [],
        )
    ]
    t = linhas(
        con,
        f"""
        SELECT count(*)::INTEGER AS municipios,
               count(*) FILTER (WHERE classe = 'acima')::INTEGER AS acima,
               count(*) FILTER (WHERE classe = 'proximo')::INTEGER AS proximo,
               count(*) FILTER (WHERE classe = 'parecido')::INTEGER AS parecido,
               count(*) FILTER (WHERE classe = 'sem_populacao')::INTEGER AS sem_populacao,
               median(razao_censo) AS mediana_razao_censo,
               median(razao_estimativa) AS mediana_razao_estimativa
        FROM {TABELA}
        """,
        [],
    )[0]
    fonte = con.execute("SELECT any_value(fonte) FROM dim_populacao_municipio").fetchone()
    return ResumoPopulacao(**t, fonte=fonte[0] if fonte else None, ufs=ufs)


@router.get("/municipios", response_model=list[MunicipioPopulacao])
def municipios(
    con: Con,
    uf: UFParam = None,
    classe: Annotated[list[ClassePopulacao] | None, Query()] = None,
) -> list[MunicipioPopulacao]:
    """Municípios com população, eleitores, votantes e votos dos finalistas no
    2º turno. Com `uf`, todos os da UF; sem ela, só os de votantes em 90% ou
    mais da população (`classe` muda o recorte). Do maior para o menor."""
    classes = tuple(classe) if classe else (None if uf else DESTACADAS)
    chave = ("populacao", uf, classes) if recorte_existe(con, uf) else None
    return calculo_limitado(chave, lambda: _municipios(con, uf, classes))


def _municipios(
    con: duckdb.DuckDBPyConnection, uf: str | None, classes: tuple[str, ...] | None
) -> list[MunicipioPopulacao]:
    exigir_tabela(con, TABELA)
    cond: list[str] = []
    params: list[Any] = []
    if uf:
        cond.append("p.sg_uf = ?")
        params.append(uf)
    if classes:
        cond.append(f"p.classe IN ({', '.join('?' for _ in classes)})")
        params.extend(classes)
    where = f"WHERE {' AND '.join(cond)}" if cond else ""
    fin = linhas(
        con,
        f"""
        SELECT m.sg_uf, m.cd_municipio, m.nr_votavel,
               coalesce(d.nm_urna, d.nm_votavel) AS nome, d.sg_partido,
               m.qt_votos::BIGINT AS votos, m.qt_votos / nullif(m.qt_validos, 0) AS share
        FROM mart_votos_municipio m
        JOIN dim_votavel d ON d.nr_turno = m.nr_turno AND d.nr_votavel = m.nr_votavel
        JOIN {TABELA} p ON p.sg_uf = m.sg_uf AND p.cd_municipio = m.cd_municipio
        WHERE m.nr_turno = 2 AND d.tipo = 'candidato' {"AND " + " AND ".join(cond) if cond else ""}
        ORDER BY m.qt_votos DESC
        """,
        params,
    )
    por_mun: dict[tuple[str, int], list[FinalistaMunicipio]] = {}
    for f in fin:
        por_mun.setdefault((f.pop("sg_uf"), f.pop("cd_municipio")), []).append(
            FinalistaMunicipio(**f)
        )
    rows = linhas(
        con,
        f"""
        SELECT p.* EXCLUDE (aptos_t1) FROM {TABELA} p {where}
        ORDER BY p.razao_max DESC NULLS LAST, p.sg_uf, p.nm_municipio
        """,
        params,
    )
    return [
        MunicipioPopulacao(**r, finalistas=por_mun.get((r["sg_uf"], r["cd_municipio"]), []))
        for r in rows
    ]


@router.get("/municipios.csv", response_class=Response)
def municipios_csv(
    con: Con,
    uf: UFParam = None,
    classe: Annotated[list[ClassePopulacao] | None, Query()] = None,
) -> Response:
    """O mesmo recorte de `/populacao/municipios`, em CSV (`;`, UTF-8)."""
    itens = municipios(con, uf, classe)
    nomes: list[str] = []
    for m in itens:
        for f in m.finalistas:
            rot = f"{f.nome} ({f.sg_partido})" if f.sg_partido else f.nome
            if rot not in nomes:
                nomes.append(rot)
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";")
    w.writerow(
        [
            "UF",
            "Município",
            "Código IBGE",
            "População Censo 2022",
            "População estimada 2026",
            "Eleitores aptos",
            "Votantes 1º turno",
            "Votantes 2º turno",
            "Votantes 2º turno / Censo 2022 (%)",
            "Votantes 2º turno / estimativa 2026 (%)",
            "Eleitores aptos / estimativa 2026 (%)",
            "Faixa",
        ]
        + [f"{n} votos 2º turno" for n in nomes]
        + [f"{n} % dos válidos" for n in nomes]
    )
    faixa = {
        "acima": "Mais votantes que habitantes",
        "proximo": "95% a 100% da população",
        "parecido": "90% a 95% da população",
        "abaixo": "Abaixo de 90% da população",
        "sem_populacao": "Sem população do IBGE",
    }

    def pct(v: float | None) -> str:
        return "" if v is None else f"{100 * v:.1f}".replace(".", ",")

    for m in itens:
        por_nome = {
            (f"{f.nome} ({f.sg_partido})" if f.sg_partido else f.nome): f for f in m.finalistas
        }
        nome = m.nm_municipio
        if nome[:1] in ("=", "+", "-", "@"):  # não vira fórmula na planilha
            nome = "'" + nome
        w.writerow(
            [
                m.sg_uf,
                nome,
                m.cd_ibge or "",
                m.pop_censo_2022 or "",
                m.pop_estimada_2026 or "",
                m.aptos_t2,
                m.votantes_t1,
                m.votantes_t2,
                pct(m.razao_censo),
                pct(m.razao_estimativa),
                pct(m.razao_aptos),
                faixa[m.classe],
            ]
            + [por_nome[n].votos if n in por_nome else "" for n in nomes]
            + [pct(por_nome[n].share) if n in por_nome else "" for n in nomes]
        )
    nome_arq = "_".join(p for p in ("eleitores_populacao", uf) if p)
    return Response(
        "﻿" + saida.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{nome_arq}.csv"',
            "Cache-Control": "public, max-age=3600",
        },
    )
