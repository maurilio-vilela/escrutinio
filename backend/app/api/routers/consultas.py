"""Rotas de consulta dos resultados do motor estatístico (T14)."""

from __future__ import annotations

from typing import Annotated, Literal

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.api.consulta import Filtros, linhas, paginar
from app.api.deps import (
    calculo_limitado,
    exigir_tabela,
    get_con,
    limitar_concorrencia,
    recorte_existe,
    tabela_existe,
)
from app.schemas.api import (
    UF,
    Agregacao,
    BenfordItem,
    Candidato,
    ContagemRegiao,
    DeltaItem,
    FichaSecao,
    MetricaDelta,
    Municipio,
    Pagina,
    RepeticaoDetalhe,
    RepeticaoItem,
    SecaoComVotos,
    SecaoTurno,
    VotoSecao,
    Zona,
)
from app.schemas.relatorio import Escopo, RelatorioAnomalias
from app.stats.runner import descrever_metrica, montar_relatorio

Con = Annotated[duckdb.DuckDBPyConnection, Depends(get_con)]
Limite = Annotated[int, Query(ge=1, le=500, description="itens por página")]
Cursor = Annotated[str | None, Query(description="cursor devolvido pela página anterior")]
UFParam = Annotated[str | None, Query(min_length=2, max_length=2, pattern="^[A-Z]{2}$")]
Turno = Annotated[int | None, Query(ge=1, le=2)]

router = APIRouter()

# ------------------------------------------------------------------ filtros
filtros = APIRouter(prefix="/filtros", tags=["filtros"])


@filtros.get("/candidatos", response_model=list[Candidato])
def candidatos(con: Con, turno: Turno = None) -> list[dict[str, object]]:
    f = Filtros().igual("nr_turno", turno)
    return linhas(
        con,
        f"SELECT * FROM dim_votavel {f.where} ORDER BY nr_turno, qt_votos_total DESC",
        f.params,
    )


@filtros.get("/ufs", response_model=list[UF])
def ufs(con: Con) -> list[dict[str, object]]:
    return linhas(
        con,
        "SELECT sg_uf, count(DISTINCT cd_municipio) AS n_municipios, "
        "count(DISTINCT nr_zona) AS n_zonas, count(*) AS n_secoes FROM dim_secao "
        "GROUP BY sg_uf ORDER BY sg_uf",
    )


@filtros.get("/municipios", response_model=list[Municipio])
def municipios(con: Con, uf: UFParam = None) -> list[dict[str, object]]:
    f = Filtros().igual("sg_uf", uf)
    return linhas(
        con,
        f"SELECT sg_uf, cd_municipio, any_value(nm_municipio) AS nm_municipio, "
        f"count(DISTINCT nr_zona) AS n_zonas, count(*) AS n_secoes FROM dim_secao {f.where} "
        f"GROUP BY sg_uf, cd_municipio ORDER BY sg_uf, nm_municipio",
        f.params,
    )


@filtros.get("/zonas", response_model=list[Zona])
def zonas(con: Con, uf: UFParam = None) -> list[dict[str, object]]:
    f = Filtros().igual("sg_uf", uf)
    return linhas(
        con,
        f"""WITH m AS (SELECT sg_uf, nr_zona, cd_municipio, any_value(nm_municipio) AS nm,
                              count(*) AS n FROM dim_secao {f.where} GROUP BY ALL)
            SELECT sg_uf, nr_zona, arg_max(nm, n) AS municipio_principal,
                   count(*) AS n_municipios, sum(n)::INTEGER AS n_secoes
            FROM m GROUP BY sg_uf, nr_zona ORDER BY sg_uf, nr_zona""",
        f.params,
    )


# ------------------------------------------------------------------ dígitos
benford = APIRouter(prefix="/benford", tags=["dígitos (Benford)"])


@benford.get("", response_model=Pagina[BenfordItem])
def listar_benford(
    con: Con,
    turno: Turno = None,
    nivel: Literal["municipio", "uf"] | None = None,
    teste: Literal["1bl", "2bl", "ultimo_digito"] | None = None,
    uf: UFParam = None,
    municipio: int | None = None,
    candidato: int | None = None,
    apenas_anomalias: bool = False,
    apenas_testaveis: bool = False,
    limite: Limite = 50,
    cursor: Cursor = None,
) -> Pagina[BenfordItem]:
    """Testes de dígitos por município/UF. A curva de Benford (1º e 2º dígitos) é
    informativa; só o último dígito gera anomalia (ver metodologia)."""
    exigir_tabela(con, "res_benford")
    f = (
        Filtros()
        .igual("nr_turno", turno)
        .igual("nivel", nivel)
        .igual("teste", teste)
        .igual("sg_uf", uf)
        .igual("cd_municipio", municipio)
        .igual("nr_votavel", candidato)
    )
    if apenas_anomalias:
        f.condicao("anomalia")
    if apenas_testaveis:
        f.condicao("amostra_suficiente")
    sel = "*, CASE WHEN teste = '1bl' THEN range(1, 10) ELSE range(0, 10) END AS digitos"
    itens, total, prox = paginar(
        con,
        sel,
        "res_benford",
        f,
        "anomalia DESC, p_value NULLS LAST, n_obs DESC, sg_uf, nm_municipio",
        limite,
        cursor,
    )
    return Pagina[BenfordItem](
        itens=[BenfordItem.model_validate(i) for i in itens], total=total, proximo_cursor=prox
    )


# --------------------------------------------------------------- repetições
repeticoes = APIRouter(prefix="/repeticoes", tags=["repetições"])

_SEL_REP = (
    "id, nr_turno, nr_votavel, nm_votavel, sg_uf, nr_zona, cd_municipio_principal, "
    "nm_municipio_principal, n_municipios_zona, qt_votos, obs, n_secoes_zona, share_zona, "
    "esperado_local, z_local, q_local, esperado_vizinhanca, z_vizinhanca, q_vizinhanca, "
    "esperado_brasil, z_brasil, k_brasil, densidade, p_combinado, anomalia"
)


@repeticoes.get("", response_model=Pagina[RepeticaoItem])
def listar_repeticoes(
    con: Con,
    turno: Turno = None,
    candidato: int | None = None,
    uf: UFParam = None,
    zona: int | None = None,
    municipio: int | None = Query(None, description="município principal da zona"),
    apenas_anomalias: bool = True,
    min_obs: int = Query(2, ge=2),
    limite: Limite = 50,
    cursor: Cursor = None,
) -> Pagina[RepeticaoItem]:
    """Clusters de seções com o mesmo número exato de votos, ranqueados por significância."""
    exigir_tabela(con, "res_repeticoes")
    f = (
        Filtros()
        .igual("nr_turno", turno)
        .igual("nr_votavel", candidato)
        .igual("sg_uf", uf)
        .igual("nr_zona", zona)
        .igual("cd_municipio_principal", municipio)
        .condicao("obs >= ?", min_obs)
    )
    if apenas_anomalias:
        f.condicao("anomalia")
    itens, total, prox = paginar(
        con, _SEL_REP, "res_repeticoes", f, "p_combinado, obs DESC", limite, cursor
    )
    return Pagina[RepeticaoItem](
        itens=[RepeticaoItem.model_validate(i) for i in itens], total=total, proximo_cursor=prox
    )


@repeticoes.get("/{id_cluster}", response_model=RepeticaoDetalhe)
def detalhe_repeticao(
    con: Con, id_cluster: Annotated[str, Path(pattern=r"^\d-\d+-[A-Z]{2}-\d+-\d+$")]
) -> RepeticaoDetalhe:
    """Um cluster e as seções que o compõem (com local de votação e válidos)."""
    exigir_tabela(con, "res_repeticoes")
    r = linhas(con, f"SELECT {_SEL_REP} FROM res_repeticoes WHERE id = ?", [id_cluster])
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Cluster não encontrado.")
    item = r[0]
    secoes = linhas(
        con,
        """SELECT fv.sg_uf, fv.cd_municipio, st.nm_municipio, fv.nr_zona, fv.nr_secao,
                  st.nr_local_votacao, st.nm_local_votacao, fv.qt_votos, st.qt_validos,
                  st.qt_aptos
           FROM fact_votos fv
           JOIN fact_secao_turno st USING (nr_turno, sg_uf, cd_municipio, nr_zona, nr_secao)
           WHERE fv.nr_turno = ? AND fv.nr_votavel = ? AND fv.sg_uf = ? AND fv.nr_zona = ?
             AND fv.qt_votos = ?
           ORDER BY st.nr_local_votacao, fv.nr_secao""",
        [item["nr_turno"], item["nr_votavel"], item["sg_uf"], item["nr_zona"], item["qt_votos"]],
    )
    return RepeticaoDetalhe(**item, secoes=[SecaoComVotos.model_validate(s) for s in secoes])


# ------------------------------------------------------------------- deltas
deltas = APIRouter(prefix="/deltas", tags=["deltas entre turnos"])


@deltas.get("", response_model=Pagina[DeltaItem])
def listar_deltas(
    con: Con,
    metrica: str | None = Query(None, pattern=r"^[a-z_0-9]+$"),
    tipo: Literal["delta_extremo", "salto_zero", "salto_zero_candidato"] | None = None,
    uf: UFParam = None,
    municipio: int | None = None,
    zona: int | None = None,
    apenas_anomalias: bool = True,
    min_abs_z: float | None = Query(None, ge=0),
    limite: Limite = 50,
    cursor: Cursor = None,
) -> Pagina[DeltaItem]:
    """Variações extremas entre 1º e 2º turno na mesma seção."""
    exigir_tabela(con, "res_deltas")
    f = (
        Filtros()
        .igual("metrica", metrica)
        .igual("tipo", tipo)
        .igual("sg_uf", uf)
        .igual("cd_municipio", municipio)
        .igual("nr_zona", zona)
    )
    if apenas_anomalias:
        f.condicao("anomalia")
    if min_abs_z is not None:
        f.condicao("abs(z_robusto) >= ?", min_abs_z)
    itens, total, prox = paginar(
        con,
        "*",
        "res_deltas",
        f,
        "(tipo <> 'delta_extremo') DESC, abs(z_robusto) DESC NULLS LAST",
        limite,
        cursor,
    )
    _anexar_contagens(con, itens)
    return Pagina[DeltaItem](
        itens=[DeltaItem.model_validate(i) for i in itens], total=total, proximo_cursor=prox
    )


# Métrica -> (expressão do numerador, rótulo, expressão da base, rótulo da base),
# com {t} = 1 ou 2, sobre mart_comparativo_secao.
_CONTAGENS: dict[str, tuple[str, str, str, str]] = {
    "taxa_abstencao": ("qt_abstencoes_t{t}", "abstenções", "qt_aptos_t{t}", "aptos"),
    "taxa_brancos_nulos": (
        "qt_brancos_t{t} + qt_nulos_t{t}",
        "votos brancos e nulos",
        "qt_comparecimento_t{t}",
        "comparecimento",
    ),
    "taxa_comparecimento": (
        "qt_comparecimento_t{t}",
        "comparecimento",
        "qt_aptos_t{t}",
        "aptos",
    ),
}


def _anexar_contagens(con: duckdb.DuckDBPyConnection, itens: list[dict[str, object]]) -> None:
    """Acrescenta a cada variação os números por trás da taxa (votos, abstenções)
    e a base sobre a qual ela foi calculada, lidos do comparativo por seção."""
    if not itens or not tabela_existe(con, "mart_comparativo_secao"):
        return
    colunas = {r[0] for r in con.execute("DESCRIBE mart_comparativo_secao").fetchall()}
    nomes = {
        int(nr): str(nm)
        for nr, nm in con.execute(
            "SELECT nr_votavel, coalesce(nm_urna, nm_votavel) FROM dim_votavel "
            "WHERE nr_turno = 1 AND tipo = 'candidato'"
        ).fetchall()
    }
    exprs: dict[str, tuple[str, str, str, str]] = dict(_CONTAGENS)
    for i in itens:
        m = str(i["metrica"])
        if m.startswith("share_") and m[6:].isdigit():
            nr = int(m[6:])
            if f"votos_{nr}_t1" in colunas:
                rot = f"votos de {nomes.get(nr, f'nº {nr}').title()}"
                exprs[m] = (f"votos_{nr}_t{{t}}", rot, "qt_validos_t{t}", "válidos")
    chaves = [(i["sg_uf"], i["cd_municipio"], i["nr_zona"], i["nr_secao"]) for i in itens]
    sel = ", ".join(
        f'{num.format(t=t)} AS "{m}|c{t}", {base.format(t=t)} AS "{m}|b{t}"'
        for m, (num, _, base, _) in exprs.items()
        for t in (1, 2)
    )
    marcadores = ", ".join(["(?, ?, ?, ?)"] * len(chaves))
    linhas_mart = linhas(
        con,
        f"SELECT sg_uf, cd_municipio, nr_zona, nr_secao, {sel} FROM mart_comparativo_secao "
        f"WHERE (sg_uf, cd_municipio, nr_zona, nr_secao) IN ({marcadores})",
        [v for k in chaves for v in k],
    )
    por_chave = {
        (r["sg_uf"], r["cd_municipio"], r["nr_zona"], r["nr_secao"]): r for r in linhas_mart
    }
    for i in itens:
        m = str(i["metrica"])
        r = por_chave.get((i["sg_uf"], i["cd_municipio"], i["nr_zona"], i["nr_secao"]))
        if r is None or m not in exprs:
            continue
        _, rot, _, rot_base = exprs[m]
        i.update(
            contagem_t1=r[f"{m}|c1"],
            contagem_t2=r[f"{m}|c2"],
            rotulo_contagem=rot,
            base_t1=r[f"{m}|b1"],
            base_t2=r[f"{m}|b2"],
            rotulo_base=rot_base,
        )


@deltas.get("/metricas", response_model=list[MetricaDelta])
def metricas_deltas(con: Con) -> list[MetricaDelta]:
    exigir_tabela(con, "res_deltas")
    nulos = {
        r[0]: (r[1], r[2])
        for r in con.execute(
            "SELECT metrica, graus_liberdade, escala FROM res_deltas_nulo"
        ).fetchall()
    }
    saida = []
    for metrica, n in con.execute(
        "SELECT metrica, count(*) FILTER (WHERE anomalia) FROM res_deltas GROUP BY 1 ORDER BY 1"
    ).fetchall():
        desc, unidade = descrever_metrica(con, metrica)
        gl, esc = nulos.get(metrica, (None, None))
        saida.append(
            MetricaDelta(
                metrica=metrica,
                descricao=desc,
                unidade=unidade,
                n_anomalias=n,
                graus_liberdade_nulo=gl,
                escala_nulo=esc,
            )
        )
    return saida


agregacoes = APIRouter(prefix="/agregacoes", tags=["deltas entre turnos"])


@agregacoes.get("", response_model=Pagina[Agregacao])
def listar_agregacoes(
    con: Con,
    uf: UFParam = None,
    municipio: int | None = None,
    limite: Limite = 50,
    cursor: Cursor = None,
) -> Pagina[Agregacao]:
    """Seções de provável agregação ou não instaladas (fora dos deltas)."""
    exigir_tabela(con, "res_agregacoes")
    f = Filtros().igual("sg_uf", uf).igual("cd_municipio", municipio)
    itens, total, prox = paginar(
        con, "*", "res_agregacoes", f, "sg_uf, cd_municipio, nr_zona, nr_secao", limite, cursor
    )
    return Pagina[Agregacao](
        itens=[Agregacao.model_validate(i) for i in itens], total=total, proximo_cursor=prox
    )


# -------------------------------------------------------------------- seção
secoes = APIRouter(prefix="/secoes", tags=["seções"])


@secoes.get("/{uf}/{municipio}/{zona}/{secao}", response_model=FichaSecao)
def ficha_secao(
    con: Con,
    uf: Annotated[str, Path(pattern="^[A-Z]{2}$")],
    municipio: int,
    zona: int,
    secao: int,
) -> FichaSecao:
    """Ficha completa de uma seção: dados dos dois turnos, votos e anomalias."""
    chave = [uf, municipio, zona, secao]
    cond = "sg_uf = ? AND cd_municipio = ? AND nr_zona = ? AND nr_secao = ?"
    base = linhas(
        con,
        f"SELECT sg_uf, cd_municipio, nm_municipio, nr_zona, nr_secao, nr_local_votacao, "
        f"situacao_reconciliacao, exterior FROM dim_secao WHERE {cond}",
        chave,
    )
    if not base:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Seção não encontrada.")
    turnos = linhas(
        con,
        f"SELECT nr_turno, qt_aptos, qt_comparecimento, qt_abstencoes, qt_validos, qt_brancos, "
        f"qt_nulos, taxa_abstencao, taxa_brancos_nulos, st_secao_instalada, ds_origem_voto, "
        f"ds_modelo_urna, dt_recebimento_bu, nm_local_votacao FROM fact_secao_turno "
        f"WHERE {cond} ORDER BY nr_turno",
        chave,
    )
    votos = linhas(
        con,
        f"SELECT fv.nr_turno, fv.nr_votavel, dv.nm_votavel, dv.tipo, fv.qt_votos "
        f"FROM fact_votos fv JOIN dim_votavel dv USING (nr_turno, nr_votavel) "
        f"WHERE {cond.replace('sg_uf', 'fv.sg_uf')} ORDER BY fv.nr_turno, fv.qt_votos DESC",
        chave,
    )
    lista_deltas: list[dict[str, object]] = []
    if _existe(con, "res_deltas"):
        lista_deltas = linhas(
            con, f"SELECT * FROM res_deltas WHERE {cond} ORDER BY anomalia DESC", chave
        )
    lista_rep: list[dict[str, object]] = []
    if _existe(con, "res_repeticoes"):
        lista_rep = linhas(
            con,
            f"""SELECT {", ".join("r." + c.strip() for c in _SEL_REP.split(","))}
                FROM res_repeticoes r JOIN fact_votos fv
                  ON fv.nr_turno = r.nr_turno AND fv.nr_votavel = r.nr_votavel
                 AND fv.sg_uf = r.sg_uf AND fv.nr_zona = r.nr_zona AND fv.qt_votos = r.qt_votos
                WHERE fv.sg_uf = ? AND fv.cd_municipio = ? AND fv.nr_zona = ?
                  AND fv.nr_secao = ? ORDER BY r.p_combinado""",
            chave,
        )
    nm_local = turnos[0].pop("nm_local_votacao") if turnos else None
    for t in turnos[1:]:
        t.pop("nm_local_votacao", None)
    return FichaSecao(
        **base[0],
        nm_local_votacao=nm_local,
        turnos=[SecaoTurno.model_validate(t) for t in turnos],
        votos=[VotoSecao.model_validate(v) for v in votos],
        deltas=[DeltaItem.model_validate(d) for d in lista_deltas],
        repeticoes=[RepeticaoItem.model_validate(r) for r in lista_rep],
    )


def _existe(con: duckdb.DuckDBPyConnection, tabela: str) -> bool:
    from app.api.deps import tabela_existe

    return tabela_existe(con, tabela)


# --------------------------------------------------------------------- mapa
mapa = APIRouter(prefix="/mapa", tags=["mapa e resumo"])

_SQL_MAPA = """
WITH sec AS (SELECT sg_uf, cd_municipio, any_value(nm_municipio) AS nm_municipio,
                    count(*) AS n_secoes FROM dim_secao {w} GROUP BY ALL),
dig AS (SELECT sg_uf, cd_municipio, count(*) AS n FROM res_benford
        WHERE anomalia AND nivel = 'municipio' GROUP BY ALL),
rep AS (SELECT sg_uf, cd_municipio_principal AS cd_municipio, count(*) AS n
        FROM res_repeticoes WHERE anomalia GROUP BY ALL),
del AS (SELECT sg_uf, cd_municipio, count(*) AS n,
               count(DISTINCT (nr_zona, nr_secao)) AS ns, max(abs(z_robusto)) AS zmax
        FROM res_deltas WHERE anomalia GROUP BY ALL),
m AS (
  SELECT sec.sg_uf, sec.cd_municipio, sec.nm_municipio, sec.n_secoes,
         coalesce(dig.n, 0) AS anomalias_digitos, coalesce(rep.n, 0) AS anomalias_repeticoes,
         coalesce(del.n, 0) AS anomalias_deltas, coalesce(del.ns, 0) AS secoes_com_anomalia_delta,
         del.zmax AS max_z_delta
  FROM sec LEFT JOIN dig USING (sg_uf, cd_municipio) LEFT JOIN rep USING (sg_uf, cd_municipio)
  LEFT JOIN del USING (sg_uf, cd_municipio)
)
"""


def _exigir_resultados(con: duckdb.DuckDBPyConnection) -> None:
    for t in ("res_benford", "res_repeticoes", "res_deltas"):
        exigir_tabela(con, t)


@mapa.get("/ufs", response_model=list[ContagemRegiao])
def mapa_ufs(con: Con) -> list[dict[str, object]]:
    """Anomalias por UF (para o mapa nacional e os cartões do painel)."""
    _exigir_resultados(con)
    sql = (
        _SQL_MAPA.format(w="")
        + """SELECT sg_uf, sum(n_secoes)::INTEGER AS n_secoes,
                    sum(anomalias_digitos)::INTEGER AS anomalias_digitos,
                    sum(anomalias_repeticoes)::INTEGER AS anomalias_repeticoes,
                    sum(anomalias_deltas)::INTEGER AS anomalias_deltas,
                    sum(secoes_com_anomalia_delta)::INTEGER AS secoes_com_anomalia_delta,
                    max(max_z_delta) AS max_z_delta,
                    (sum(anomalias_digitos) + sum(anomalias_repeticoes)
                     + sum(anomalias_deltas))::INTEGER AS total_anomalias
             FROM m GROUP BY sg_uf ORDER BY sg_uf"""
    )
    return calculo_limitado(("mapa_ufs",), lambda: linhas(con, sql))


@mapa.get("/municipios", response_model=list[ContagemRegiao])
def mapa_municipios(
    con: Con, uf: UFParam = None, apenas_com_anomalia: bool = False
) -> list[dict[str, object]]:
    """Anomalias por município (para o mapa de calor)."""
    _exigir_resultados(con)
    f = Filtros().igual("sg_uf", uf)
    extra = (
        "WHERE anomalias_digitos + anomalias_repeticoes + anomalias_deltas > 0"
        if (apenas_com_anomalia)
        else ""
    )
    sql = (
        _SQL_MAPA.format(w=f.where)
        + f"""SELECT *, (anomalias_digitos + anomalias_repeticoes
                        + anomalias_deltas)::INTEGER AS total_anomalias
              FROM m {extra} ORDER BY total_anomalias DESC, sg_uf, nm_municipio"""
    )
    chave = ("mapa_municipios", uf, apenas_com_anomalia) if recorte_existe(con, uf) else None
    return calculo_limitado(chave, lambda: linhas(con, sql, f.params))


# ---------------------------------------------------------------- relatório
relatorio = APIRouter(tags=["relatório"])


@relatorio.get(
    "/relatorio",
    response_model=RelatorioAnomalias,
    dependencies=[Depends(limitar_concorrencia("relatorio", 2))],
)
def obter_relatorio(
    con: Con,
    nivel: Literal["brasil", "uf", "municipio", "zona"] = "brasil",
    uf: UFParam = None,
    municipio: int | None = None,
    zona: int | None = None,
    top: int = Query(20, ge=1, le=100),
) -> RelatorioAnomalias:
    """Contrato `RelatorioAnomalias` do escopo pedido (a mesma entrada do laudo)."""
    _exigir_resultados(con)
    if nivel != "brasil" and not uf:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a UF.")
    if nivel == "municipio" and municipio is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe o município.")
    if nivel == "zona" and zona is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a zona.")
    escopo = Escopo(nivel=nivel, sg_uf=uf, cd_municipio=municipio, nr_zona=zona)
    return montar_relatorio(con, escopo, top_n=top)


for r in (filtros, benford, repeticoes, deltas, agregacoes, secoes, mapa, relatorio):
    router.include_router(r)
