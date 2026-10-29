"""Votos por região e comparativo 1º x 2º turno por seção (T26).

Descritivo, não estatístico: somas e diferenças feitas no DuckDB. Não gera
alarme; os alarmes continuam nos módulos de dígitos, repetições e deltas.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Annotated, Any, Literal

import duckdb
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse

from app.api.consulta import Filtros, linhas, paginar
from app.api.deps import (
    calculo_limitado,
    exigir_tabela,
    get_con,
    limitar_concorrencia,
    recorte_existe,
)
from app.schemas.api import (
    ComparativoSecao,
    Pagina,
    RegiaoVariacao,
    RepeticaoNacionalItem,
    ResumoComparativo,
    ResumoFinalista,
    SecaoComValor,
    TotaisTurnos,
    VariacaoFinalistaRegiao,
    VariacaoFinalistas,
    VotoCandidatoRegiao,
    VotoCandidatoSecao,
    VotosRegiao,
)
from app.schemas.relatorio import ComparativoTurnos
from app.stats.transferencia import comparar_turnos

Con = Annotated[duckdb.DuckDBPyConnection, Depends(get_con)]
UFParam = Annotated[str | None, Query(min_length=2, max_length=2, pattern="^[A-Z]{2}$")]
Situacao = Literal[
    "normal",
    "ausente_t1",
    "ausente_t2",
    "nao_instalada",
    "hospedeira_agregacao",
    "aptos_divergentes",
]

router = APIRouter()

# ------------------------------------------------------------ votos por região
votos = APIRouter(prefix="/votos", tags=["votos e comparativo"])

_SQL_REGIOES = """
WITH tot AS (
    SELECT {grp}, nr_turno, sum(qt_validos) AS validos, sum(n_secoes) AS n_secoes
    FROM (SELECT DISTINCT nr_turno, sg_uf, cd_municipio, nm_municipio, qt_validos, n_secoes
          FROM mart_votos_municipio {w})
    GROUP BY ALL
),
v AS (
    SELECT {grp_m}, m.nr_turno, m.nr_votavel, sum(m.qt_votos) AS votos
    FROM mart_votos_municipio m
    JOIN dim_votavel d ON d.nr_turno = m.nr_turno AND d.nr_votavel = m.nr_votavel
    WHERE d.tipo = 'candidato' {e}
    GROUP BY ALL
),
s AS (
    SELECT v.*, v.votos / nullif(tot.validos, 0) AS share,
           row_number() OVER (PARTITION BY {grp_v}, v.nr_turno ORDER BY v.votos DESC,
                              v.nr_votavel) AS posicao
    FROM v JOIN tot USING ({grp}, nr_turno)
),
r AS (
    SELECT {grp}, nr_turno,
           arg_max(nr_votavel, votos) FILTER (WHERE posicao = 1) AS vencedor,
           max(share) FILTER (WHERE posicao = 1)
             - coalesce(max(share) FILTER (WHERE posicao = 2), 0) AS margem
    FROM s GROUP BY ALL
)
SELECT {grp_c}, c.nr_votavel,
       max(c.votos) FILTER (WHERE c.nr_turno = 1)::BIGINT AS votos_t1,
       max(c.votos) FILTER (WHERE c.nr_turno = 2)::BIGINT AS votos_t2,
       max(c.share) FILTER (WHERE c.nr_turno = 1) AS share_t1,
       max(c.share) FILTER (WHERE c.nr_turno = 2) AS share_t2,
       (max(c.votos) FILTER (WHERE c.nr_turno = 2)
        - max(c.votos) FILTER (WHERE c.nr_turno = 1))::BIGINT AS delta_votos,
       max(c.share) FILTER (WHERE c.nr_turno = 2)
        - max(c.share) FILTER (WHERE c.nr_turno = 1) AS delta_share,
       any_value(t1.validos)::BIGINT AS validos_t1, any_value(t2.validos)::BIGINT AS validos_t2,
       greatest(any_value(t1.n_secoes), any_value(t2.n_secoes))::INTEGER AS n_secoes,
       any_value(r1.vencedor) AS vencedor_t1, any_value(r2.vencedor) AS vencedor_t2,
       any_value(r1.margem) AS margem_t1, any_value(r2.margem) AS margem_t2
FROM s c
LEFT JOIN tot t1 ON t1.nr_turno = 1 AND {j_t1}
LEFT JOIN tot t2 ON t2.nr_turno = 2 AND {j_t2}
LEFT JOIN r r1 ON r1.nr_turno = 1 AND {j_r1}
LEFT JOIN r r2 ON r2.nr_turno = 2 AND {j_r2}
GROUP BY ALL
ORDER BY {grp_c}, votos_t1 DESC NULLS LAST
"""


def _sql_regioes(por_municipio: bool, filtro: str) -> str:
    cols = ["sg_uf", "cd_municipio", "nm_municipio"] if por_municipio else ["sg_uf"]

    def junta(alias: str) -> str:
        return " AND ".join(f"{alias}.{k} = c.{k}" for k in cols)

    return _SQL_REGIOES.format(
        grp=", ".join(cols),
        grp_m=", ".join(f"m.{k}" for k in cols),
        grp_v=", ".join(f"v.{k}" for k in cols),
        grp_c=", ".join(f"c.{k}" for k in cols),
        w=f"WHERE {filtro}" if filtro else "",
        e=f"AND m.{filtro}" if filtro else "",
        j_t1=junta("t1"),
        j_t2=junta("t2"),
        j_r1=junta("r1"),
        j_r2=junta("r2"),
    )


@votos.get("/regioes", response_model=list[VotosRegiao])
def votos_regioes(con: Con, uf: UFParam = None) -> list[VotosRegiao]:
    """Votos de cada candidato nos dois turnos, por UF (sem `uf`) ou por
    município da UF. Share sobre os válidos da região; margem = share do 1º
    colocado menos o do 2º; diferenças são 2º turno menos 1º."""
    chave = ("regioes", uf) if recorte_existe(con, uf) else None
    return calculo_limitado(chave, lambda: _votos_regioes(con, uf))


def _votos_regioes(con: duckdb.DuckDBPyConnection, uf: str | None) -> list[VotosRegiao]:
    exigir_tabela(con, "mart_votos_municipio")
    params = [uf] if uf else []
    rows = linhas(con, _sql_regioes(uf is not None, "sg_uf = ?" if uf else ""), params * 2)
    regioes: dict[tuple[Any, ...], VotosRegiao] = {}
    for r in rows:
        chave = (r["sg_uf"], r.get("cd_municipio"))
        if chave not in regioes:
            regioes[chave] = VotosRegiao(
                sg_uf=r["sg_uf"],
                cd_municipio=r.get("cd_municipio"),
                nm_municipio=r.get("nm_municipio"),
                n_secoes=r["n_secoes"] or 0,
                validos_t1=r["validos_t1"],
                validos_t2=r["validos_t2"],
                vencedor_t1=r["vencedor_t1"],
                vencedor_t2=r["vencedor_t2"],
                margem_t1=r["margem_t1"],
                margem_t2=r["margem_t2"],
                candidatos=[],
            )
        regioes[chave].candidatos.append(VotoCandidatoRegiao.model_validate(r))
    return list(regioes.values())


@votos.get("/variacao-finalistas", response_model=VariacaoFinalistas)
def variacao_finalistas(con: Con, uf: UFParam = None) -> VariacaoFinalistas:
    """Como cada finalista variou do 1º para o 2º turno em cada UF (ou em cada
    município da UF): diferença de votos e de share dos válidos, em quantas
    regiões cresceu ou caiu e em quantas ganhou mais votos que o outro."""
    chave = ("variacao", uf) if recorte_existe(con, uf) else None
    return calculo_limitado(chave, lambda: _variacao_finalistas(con, uf))


def _variacao_finalistas(con: duckdb.DuckDBPyConnection, uf: str | None) -> VariacaoFinalistas:
    regioes = _votos_regioes(con, uf)
    fins = con.execute(
        "SELECT nr_votavel, coalesce(nm_urna, nm_votavel), sg_partido FROM dim_votavel "
        "WHERE finalista AND nr_turno = 1 ORDER BY qt_votos_total DESC"
    ).fetchall()
    nrs = [int(f[0]) for f in fins]
    filtro = "WHERE sg_uf = ?" if uf else ""
    tot = {
        (int(t), int(nr)): (int(v), int(val))
        for t, nr, v, val in con.execute(
            f"""SELECT nr_turno, nr_votavel, sum(qt_votos)::BIGINT,
                       (SELECT sum(qt_validos) FROM (SELECT DISTINCT nr_turno AS t, sg_uf,
                        cd_municipio, qt_validos FROM mart_votos_municipio {filtro}) x
                        WHERE x.t = m.nr_turno)::BIGINT
                FROM mart_votos_municipio m {filtro} GROUP BY ALL""",
            [uf, uf] if uf else [],
        ).fetchall()
    }

    def nome_regiao(r: VotosRegiao) -> str:
        if uf:
            return r.nm_municipio or str(r.cd_municipio)
        return "Exterior" if r.sg_uf == "ZZ" else r.sg_uf

    linhas: list[RegiaoVariacao] = []
    for r in regioes:
        por_nr = {c.nr_votavel: c for c in r.candidatos}
        fr = [
            VariacaoFinalistaRegiao(
                nr_votavel=nr,
                votos_t1=por_nr[nr].votos_t1,
                votos_t2=por_nr[nr].votos_t2,
                delta_votos=por_nr[nr].delta_votos,
                share_t1=por_nr[nr].share_t1,
                share_t2=por_nr[nr].share_t2,
                delta_share=por_nr[nr].delta_share,
            )
            for nr in nrs
            if nr in por_nr
        ]
        com_delta = [f for f in fr if f.delta_votos is not None]
        maior = max(com_delta, key=lambda f: f.delta_votos or 0) if com_delta else None
        empate = len({f.delta_votos for f in com_delta}) < len(com_delta)
        linhas.append(
            RegiaoVariacao(
                sg_uf=r.sg_uf,
                cd_municipio=r.cd_municipio,
                nm_municipio=r.nm_municipio,
                finalistas=fr,
                maior_ganho_votos=None if maior is None or empate else maior.nr_votavel,
            )
        )

    resumo = []
    for nr, nome, sigla in fins:
        nr = int(nr)
        dados = [
            (nome_regiao(r), next(f for f in lr.finalistas if f.nr_votavel == nr))
            for r, lr in zip(regioes, linhas, strict=True)
            if any(f.nr_votavel == nr for f in lr.finalistas)
        ]
        v1, val1 = tot.get((1, nr), (0, 0))
        v2, val2 = tot.get((2, nr), (0, 0))
        s1 = v1 / val1 if val1 else None
        s2 = v2 / val2 if val2 else None
        resumo.append(
            ResumoFinalista(
                nr_votavel=nr,
                nm_votavel=str(nome),
                sg_partido=sigla,
                votos_t1=v1,
                votos_t2=v2,
                delta_votos=v2 - v1,
                share_t1=s1,
                share_t2=s2,
                delta_share=s2 - s1 if s1 is not None and s2 is not None else None,
                regioes_cresceu_votos=sum((f.delta_votos or 0) > 0 for _, f in dados),
                regioes_caiu_votos=sum((f.delta_votos or 0) < 0 for _, f in dados),
                regioes_cresceu_share=sum((f.delta_share or 0) > 0 for _, f in dados),
                regioes_caiu_share=sum((f.delta_share or 0) < 0 for _, f in dados),
                regioes_maior_ganho_votos=sum(lr.maior_ganho_votos == nr for lr in linhas),
                caiu_votos_em=[n for n, f in dados if (f.delta_votos or 0) < 0],
                caiu_share_em=[n for n, f in dados if (f.delta_share or 0) < 0],
            )
        )
    return VariacaoFinalistas(
        nivel="municipio" if uf else "uf",
        n_regioes=len(linhas),
        finalistas=resumo,
        regioes=linhas,
    )


# ------------------------------------------------------- comparativo por seção
comparativo = APIRouter(prefix="/comparativo", tags=["votos e comparativo"])

_METRICAS = ("aptos", "comparecimento", "abstencoes", "validos", "brancos", "nulos")


def _candidatos(con: duckdb.DuckDBPyConnection) -> list[tuple[int, bool]]:
    """(número, finalista) dos candidatos do 1º turno, do mais votado ao menos."""
    return [
        (int(r[0]), bool(r[1]))
        for r in con.execute(
            "SELECT nr_votavel, finalista FROM dim_votavel "
            "WHERE nr_turno = 1 AND tipo = 'candidato' ORDER BY qt_votos_total DESC"
        ).fetchall()
    ]


def _filtros(
    uf: str | None, municipio: int | None, zona: int | None, situacao: str | None
) -> Filtros:
    return (
        Filtros()
        .igual("sg_uf", uf)
        .igual("cd_municipio", municipio)
        .igual("nr_zona", zona)
        .igual("situacao_reconciliacao", situacao)
    )


def _ordem(ordenar: str, direcao: str, candidatos: list[int]) -> str:
    chave = "sg_uf, cd_municipio, nr_zona, nr_secao"
    if ordenar == "secao":
        if direcao == "desc":
            return "sg_uf DESC, cd_municipio DESC, nr_zona DESC, nr_secao DESC"
        return chave
    if ordenar in _METRICAS:
        coluna = f"delta_{ordenar}"
    elif ordenar.isdigit() and int(ordenar) in candidatos:
        coluna = f"delta_{int(ordenar)}"
    else:
        validos = ", ".join(["secao", *_METRICAS, *map(str, candidatos)])
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"ordenar deve ser um de: {validos}.",
        )
    expr = f"abs({coluna}) DESC" if direcao == "abs" else f"{coluna} {direcao.upper()}"
    return f"{expr} NULLS LAST, {chave}"


@comparativo.get("/secoes", response_model=Pagina[ComparativoSecao])
def comparativo_secoes(
    con: Con,
    uf: UFParam = None,
    municipio: int | None = None,
    zona: int | None = None,
    situacao: Situacao | None = None,
    ordenar: str = Query("secao", description="secao, uma métrica ou o número de um finalista"),
    direcao: Literal["desc", "asc", "abs"] = Query(
        "abs", description="abs = maior diferença absoluta primeiro"
    ),
    limite: Annotated[int, Query(ge=1, le=500)] = 50,
    cursor: str | None = None,
) -> Pagina[ComparativoSecao]:
    """Uma linha por seção: 1º turno, 2º turno e diferença (2º − 1º) de
    aptos, comparecimento, abstenções, válidos, brancos, nulos e votos de
    cada candidato (quem não foi ao 2º turno tem 0 nele). Seções ausentes em
    um turno têm o lado ausente nulo."""
    exigir_tabela(con, "mart_comparativo_secao")
    cands = _candidatos(con)
    ordem = _ordem(ordenar, direcao, [nr for nr, _ in cands])
    f = _filtros(uf, municipio, zona, situacao)

    def pagina() -> tuple[list[dict[str, Any]], int, str | None]:
        return paginar(con, "*", "mart_comparativo_secao", f, ordem, limite, cursor)

    # Ordenar por uma métrica ordena a tabela inteira: entra no teto de cálculo.
    itens, total, prox = pagina() if ordenar == "secao" else calculo_limitado(None, pagina)
    return Pagina[ComparativoSecao](
        itens=[_secao(i, cands) for i in itens], total=total, proximo_cursor=prox
    )


def _secao(r: dict[str, Any], cands: list[tuple[int, bool]]) -> ComparativoSecao:
    return ComparativoSecao.model_validate(
        {
            **r,
            "candidatos": [
                {
                    "nr_votavel": nr,
                    "finalista": finalista,
                    "votos_t1": r.get(f"votos_{nr}_t1"),
                    "votos_t2": r.get(f"votos_{nr}_t2"),
                    "delta": r.get(f"delta_{nr}"),
                }
                for nr, finalista in cands
            ],
        }
    )


def _dif(t1: int | None, t2: int | None) -> int:
    return (t2 or 0) - (t1 or 0)


def _totais(t1: int | None, t2: int | None, comp: int | None) -> TotaisTurnos:
    return TotaisTurnos(t1=t1, t2=t2, delta=_dif(t1, t2), delta_comparaveis=comp)


@comparativo.get("/resumo", response_model=ResumoComparativo)
def comparativo_resumo(
    con: Con,
    uf: UFParam = None,
    municipio: int | None = None,
    zona: int | None = None,
    situacao: Situacao | None = None,
) -> ResumoComparativo:
    """Totais do recorte nos dois turnos, sobre todas as seções (batem com os
    totais oficiais): `delta` = total do 2º − total do 1º. `delta_comparaveis`
    soma só as seções presentes nos dois turnos."""
    exigir_tabela(con, "mart_comparativo_secao")
    cands = _candidatos(con)
    f = _filtros(uf, municipio, zona, situacao)
    comparavel = "qt_comparecimento_t1 IS NOT NULL AND qt_comparecimento_t2 IS NOT NULL"
    partes = [
        "count(*) AS n_secoes",
        f"count(*) FILTER (WHERE {comparavel}) AS n_secoes_comparaveis",
        "sum(votos_outros_t1)::BIGINT AS votos_outros_t1",
    ]
    for m in _METRICAS:
        partes += [
            f"sum(qt_{m}_t1)::BIGINT AS {m}_t1",
            f"sum(qt_{m}_t2)::BIGINT AS {m}_t2",
            f"sum(delta_{m}) FILTER (WHERE {comparavel})::BIGINT AS {m}_delta_comp",
        ]
    for nr, _ in cands:
        partes += [
            f"sum(votos_{nr}_t1)::BIGINT AS v{nr}_t1",
            f"sum(votos_{nr}_t2)::BIGINT AS v{nr}_t2",
            f"sum(delta_{nr}) FILTER (WHERE {comparavel})::BIGINT AS v{nr}_delta_comp",
        ]
    sql = f"SELECT {', '.join(partes)} FROM mart_comparativo_secao {f.where}"
    conhecido = recorte_existe(con, uf, municipio, zona)
    (r,) = calculo_limitado(
        ("resumo", uf, municipio, zona, situacao) if conhecido else None,
        lambda: linhas(con, sql, f.params),
    )
    return ResumoComparativo(
        n_secoes=r["n_secoes"],
        n_secoes_comparaveis=r["n_secoes_comparaveis"],
        votos_outros_t1=r["votos_outros_t1"],
        **{m: _totais(r[f"{m}_t1"], r[f"{m}_t2"], r[f"{m}_delta_comp"]) for m in _METRICAS},
        candidatos=[
            VotoCandidatoSecao(
                nr_votavel=nr,
                finalista=finalista,
                votos_t1=r[f"v{nr}_t1"],
                votos_t2=r[f"v{nr}_t2"],
                delta=_dif(r[f"v{nr}_t1"], r[f"v{nr}_t2"]),
                delta_comparaveis=r[f"v{nr}_delta_comp"],
            )
            for nr, finalista in cands
        ],
    )


@comparativo.get("/origem-votos", response_model=ComparativoTurnos)
def comparativo_origem(
    con: Con,
    uf: UFParam = None,
    municipio: int | None = None,
    zona: int | None = None,
) -> ComparativoTurnos:
    """De onde vieram os votos acrescidos no 2º turno: balanço exato das fontes
    (demais candidatos, abstenções, brancos, nulos, aptos) e a divisão estimada
    de cada fonte entre os finalistas (regressão ecológica; ver metodologia)."""
    exigir_tabela(con, "mart_comparativo_secao")
    f = _filtros(uf, municipio, zona, None)
    where = " AND ".join(f.clausulas) if f.clausulas else "TRUE"
    conhecido = recorte_existe(con, uf, municipio, zona)
    return calculo_limitado(
        ("origem", uf, municipio, zona) if conhecido else None,
        lambda: comparar_turnos(con, where, f.params),
    )


def _rotulo(nr: int, nome: str | None, partido: str | None) -> str:
    base = nome or f"nº {nr}"
    texto = f"{base} ({partido})" if partido else base
    # Vira nome de coluna entre aspas e cabeçalho do CSV: sem aspas, sem
    # caracteres de controle e sem começar como fórmula de planilha.
    texto = "".join(c for c in texto.replace('"', "'") if c >= " ")
    return "'" + texto if texto[:1] in ("=", "+", "-", "@") else texto


def _texto_seguro(coluna: str) -> str:
    """Expressão SQL que prefixa ' em textos que começam como fórmula."""
    return (
        f"CASE WHEN regexp_matches({coluna}, '^[=+@\\-\\t\\r]') "
        f"THEN '''' || {coluna} ELSE {coluna} END"
    )


@comparativo.get(
    "/secoes.csv",
    response_class=FileResponse,
    dependencies=[Depends(limitar_concorrencia("csv", 2))],
)
def comparativo_csv(
    con: Con,
    tarefas: BackgroundTasks,
    uf: UFParam = None,
    municipio: int | None = None,
    zona: int | None = None,
    situacao: Situacao | None = None,
    ordenar: str = "secao",
    direcao: Literal["desc", "asc", "abs"] = "abs",
) -> FileResponse:
    """O mesmo recorte de `/comparativo/secoes`, completo, em CSV (`;`, UTF-8)."""
    exigir_tabela(con, "mart_comparativo_secao")
    cands = [nr for nr, _ in _candidatos(con)]
    nomes = {
        int(nr): _rotulo(int(nr), nm, sg)
        for nr, nm, sg in con.execute(
            "SELECT nr_votavel, coalesce(nm_urna, nm_votavel), sg_partido FROM dim_votavel "
            "WHERE tipo = 'candidato' AND nr_turno = 1"
        ).fetchall()
    }
    cols = [
        'sg_uf AS "UF"',
        'cd_municipio AS "Código do município (TSE)"',
        # Célula começando com = + - @ vira fórmula na planilha: prefixo ' neutraliza.
        f'{_texto_seguro("nm_municipio")} AS "Município"',
        'nr_zona AS "Zona"',
        'nr_secao AS "Seção"',
        'nr_local_votacao AS "Local de votação"',
        'situacao_reconciliacao AS "Situação"',
    ]
    rotulos = {
        "aptos": "Aptos",
        "comparecimento": "Comparecimento",
        "abstencoes": "Abstenções",
        "validos": "Válidos",
        "brancos": "Brancos",
        "nulos": "Nulos",
    }
    for m, rot in rotulos.items():
        cols += [
            f'qt_{m}_t1 AS "{rot} 1º turno"',
            f'qt_{m}_t2 AS "{rot} 2º turno"',
            f'delta_{m} AS "{rot} diferença"',
        ]
    for nr in cands:
        rot = nomes.get(nr, f"nº {nr}")
        cols += [
            f'votos_{nr}_t1 AS "{rot} 1º turno"',
            f'votos_{nr}_t2 AS "{rot} 2º turno"',
            f'delta_{nr} AS "{rot} diferença"',
        ]
    cols += [
        'votos_outros_t1 AS "Demais candidatos 1º turno"',
        'ganho_finalistas AS "Ganho conjunto dos finalistas"',
        'fonte_outros_t1 AS "Fonte: demais candidatos do 1º turno"',
        'fonte_abstencoes AS "Fonte: queda das abstenções"',
        'fonte_brancos AS "Fonte: queda dos brancos"',
        'fonte_nulos AS "Fonte: queda dos nulos"',
        'fonte_aptos AS "Fonte: variação de aptos"',
        'residuo_balanco AS "Resíduo do balanço"',
    ]
    f = _filtros(uf, municipio, zona, situacao)
    sql = (
        f"SELECT {', '.join(cols)} FROM mart_comparativo_secao {f.where} "
        f"ORDER BY {_ordem(ordenar, direcao, cands)}"
    )
    # O descritor do temporário é fechado na hora; os dois arquivos são
    # apagados em qualquer caminho de erro (cada pedido não pode deixar nada
    # aberto nem no disco, ou o processo esgota os descritores).
    with tempfile.NamedTemporaryFile(prefix="comparativo_", suffix=".csv", delete=False) as tmp:
        bruto = Path(tmp.name)
    destino = bruto.with_name(bruto.stem + "_bom.csv")
    try:
        caminho = str(bruto).replace("'", "''")
        con.execute(f"COPY ({sql}) TO '{caminho}' (HEADER, DELIMITER ';')", f.params)
        # BOM para o Excel reconhecer UTF-8 (acentos nos nomes)
        with bruto.open("rb") as src, destino.open("wb") as dst:
            dst.write(b"\xef\xbb\xbf")
            shutil.copyfileobj(src, dst, 1 << 20)
    except BaseException:
        destino.unlink(missing_ok=True)
        raise
    finally:
        bruto.unlink(missing_ok=True)
    tarefas.add_task(destino.unlink, missing_ok=True)
    nome = "_".join(str(p) for p in ("comparativo", uf, municipio, zona) if p is not None)
    # Os dados só mudam a cada execução do motor: a Cloudflare pode guardar uma hora.
    return FileResponse(
        destino,
        media_type="text/csv; charset=utf-8",
        filename=f"{nome}.csv",
        headers={"cache-control": "public, max-age=3600"},
    )


# ------------------------------------------------------- repetições nacionais
nacionais = APIRouter(prefix="/repeticoes-nacionais", tags=["repetições nacionais"])
TurnoObrig = Annotated[int, Query(ge=1, le=2)]


@nacionais.get("", response_model=Pagina[RepeticaoNacionalItem])
def listar_nacionais(
    con: Con,
    turno: Annotated[int | None, Query(ge=1, le=2)] = None,
    candidato: int | None = None,
    apenas_anomalias: bool = False,
    limite: Annotated[int, Query(ge=1, le=500)] = 50,
    cursor: str | None = None,
) -> Pagina[RepeticaoNacionalItem]:
    """Valores de votos testados no Brasil, dos mais raros aos mais comuns.
    Um alarme é um número exato de votos que aparece em mais seções do país
    do que os valores vizinhos permitem esperar."""
    exigir_tabela(con, "res_repeticoes_nacionais")
    f = Filtros().igual("nr_turno", turno).igual("nr_votavel", candidato).condicao("testado")
    if apenas_anomalias:
        f.condicao("anomalia")
    itens, total, prox = paginar(
        con,
        "*",
        "res_repeticoes_nacionais",
        f,
        "anomalia DESC, p_value NULLS LAST, nr_turno, nr_votavel, qt_votos",
        limite,
        cursor,
    )
    return Pagina[RepeticaoNacionalItem](
        itens=[RepeticaoNacionalItem.model_validate(i) for i in itens],
        total=total,
        proximo_cursor=prox,
    )


@nacionais.get("/histograma", response_model=list[RepeticaoNacionalItem])
def histograma_nacional(con: Con, turno: TurnoObrig, candidato: int) -> list[dict[str, object]]:
    """Histograma completo: seções do Brasil por número exato de votos do
    candidato no turno, com o esperado e o teste de cada valor testado."""
    exigir_tabela(con, "res_repeticoes_nacionais")
    return linhas(
        con,
        "SELECT * FROM res_repeticoes_nacionais WHERE nr_turno = ? AND nr_votavel = ? "
        "ORDER BY qt_votos",
        [turno, candidato],
    )


@nacionais.get("/secoes", response_model=Pagina[SecaoComValor])
def secoes_com_valor(
    con: Con,
    turno: TurnoObrig,
    candidato: int,
    valor: Annotated[int, Query(ge=0)],
    uf: UFParam = None,
    limite: Annotated[int, Query(ge=1, le=500)] = 100,
    cursor: str | None = None,
) -> Pagina[SecaoComValor]:
    """Seções em que o candidato teve exatamente `valor` votos no turno."""
    f = (
        Filtros()
        .igual("v.nr_turno", turno)
        .igual("v.nr_votavel", candidato)
        .igual("v.qt_votos", valor)
        .igual("v.sg_uf", uf)
    )
    # Junta fact_votos inteira e ordena: entra no teto de cálculo.
    itens, total, prox = calculo_limitado(
        None,
        lambda: paginar(
            con,
            "v.sg_uf, v.cd_municipio, d.nm_municipio, v.nr_zona, v.nr_secao, v.qt_votos",
            "fact_votos v JOIN dim_secao d USING (sg_uf, cd_municipio, nr_zona, nr_secao)",
            f,
            "v.sg_uf, d.nm_municipio, v.nr_zona, v.nr_secao",
            limite,
            cursor,
        ),
    )
    return Pagina[SecaoComValor](
        itens=[SecaoComValor.model_validate(i) for i in itens], total=total, proximo_cursor=prox
    )


for r in (votos, comparativo, nacionais):
    router.include_router(r)
