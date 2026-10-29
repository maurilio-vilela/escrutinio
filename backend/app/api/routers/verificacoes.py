"""Rotas das verificações automáticas dos alarmes (T34)."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.api.consulta import Filtros, linhas, paginar
from app.api.deps import exigir_tabela, get_con, tabela_existe
from app.etl.modelagem_bu import tem_bu
from app.schemas.api import Pagina
from app.stats.verificacoes import checagens_secao, resumo

Con = Annotated[duckdb.DuckDBPyConnection, Depends(get_con)]
router = APIRouter(prefix="/verificacoes", tags=["verificações"])

Modulo = Literal["variacao", "salto_zero", "biometria", "repeticao", "digitos"]
Resumo = Literal["atencao", "possivel_explicacao", "sem_explicacao_nos_dados"]


def _item(r: dict[str, Any]) -> dict[str, Any]:
    return {**r, "checagens": json.loads(r["checagens"])}


@router.get("/resumo")
def resumo_verificacoes(con: Con) -> list[dict[str, Any]]:
    """Quantos alarmes de cada módulo têm atenção, possível explicação ou
    nenhuma explicação nos dados."""
    if not tabela_existe(con, "res_verificacoes"):
        return []
    return linhas(
        con,
        "SELECT modulo, resumo, count(*) AS alarmes FROM res_verificacoes "
        "GROUP BY ALL ORDER BY modulo, resumo",
    )


@router.get("")
def listar_verificacoes(
    con: Con,
    modulo: Modulo | None = None,
    resumo_: Annotated[Resumo | None, Query(alias="resumo")] = None,
    uf: Annotated[str | None, Query(pattern="^[A-Z]{2}$")] = None,
    alarme_id: str | None = None,
    limite: Annotated[int, Query(ge=1, le=500)] = 50,
    cursor: str | None = None,
) -> Pagina[dict[str, Any]]:
    """Alarmes com as checagens automáticas feitas em cada um."""
    exigir_tabela(con, "res_verificacoes")
    f = (
        Filtros()
        .igual("modulo", modulo)
        .igual("resumo", resumo_)
        .igual("sg_uf", uf)
        .igual("alarme_id", alarme_id)
    )
    itens, total, prox = paginar(
        con,
        "*",
        "res_verificacoes",
        f,
        "CASE resumo WHEN 'atencao' THEN 0 WHEN 'sem_explicacao_nos_dados' THEN 1 ELSE 2 END, "
        "modulo, sg_uf, nm_municipio, nr_zona, nr_secao",
        limite,
        cursor,
    )
    return Pagina[dict[str, Any]](itens=[_item(i) for i in itens], total=total, proximo_cursor=prox)


@router.get("/secao/{uf}/{municipio}/{zona}/{secao}")
def verificacoes_secao(
    con: Con,
    uf: Annotated[str, Path(pattern="^[A-Z]{2}$")],
    municipio: int,
    zona: int,
    secao: int,
) -> dict[str, Any]:
    """Checagens de qualquer seção, tenha ou não alarme."""
    exigir_tabela(con, "mart_verif_secao")
    r = linhas(
        con,
        "SELECT * FROM mart_verif_secao WHERE sg_uf = ? AND cd_municipio = ? AND nr_zona = ? "
        "AND nr_secao = ?",
        [uf, municipio, zona, secao],
    )
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Seção não encontrada.")
    ch = checagens_secao(r[0], tem_bu(con))
    return {"resumo": resumo(ch), "checagens": ch}
