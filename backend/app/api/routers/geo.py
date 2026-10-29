"""Rotas de malhas geográficas para o mapa (T20)."""

from __future__ import annotations

from typing import Annotated, Any

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_con
from app.core.config import get_settings
from app.geo import ErroGeo, FonteGeo

router = APIRouter(prefix="/geo", tags=["mapa e resumo"])


def obter_fonte_geo() -> FonteGeo:
    return FonteGeo(get_settings().data_dir / "geo")


Fonte = Annotated[FonteGeo, Depends(obter_fonte_geo)]


@router.get("/ufs")
def malha_ufs(fonte: Fonte) -> dict[str, Any]:
    """GeoJSON das UFs (IBGE, qualidade mínima)."""
    try:
        return fonte.ufs()
    except ErroGeo as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e


@router.get("/municipios")
def malha_municipios(
    fonte: Fonte,
    con: Annotated[duckdb.DuckDBPyConnection, Depends(get_con)],
    uf: str = Query(..., pattern="^[A-Z]{2}$"),
) -> dict[str, Any]:
    """GeoJSON dos municípios da UF com o código TSE correspondente em cada feição."""
    if uf == "ZZ":
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Exterior não tem malha municipal.")
    nomes = {
        int(cd): str(nm)
        for cd, nm in con.execute(
            "SELECT cd_municipio, any_value(nm_municipio) FROM dim_secao WHERE sg_uf = ? "
            "GROUP BY cd_municipio",
            [uf],
        ).fetchall()
    }
    if not nomes:  # UF fora da base: não busca nada no IBGE
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="UF não encontrada.")
    try:
        return fonte.municipios(uf, nomes)
    except ErroGeo as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e
