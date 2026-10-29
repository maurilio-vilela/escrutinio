"""Testes das malhas e da correspondência TSE → IBGE (T20), com IBGE simulado."""

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routers.geo import obter_fonte_geo
from app.geo import ErroGeo, FonteGeo, normalizar

QUADRADO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}


def _ibge(req: httpx.Request) -> httpx.Response:
    p = req.url.path
    if p.endswith("/estados/RR/municipios"):
        return httpx.Response(
            200,
            json=[
                {"id": 1400100, "nome": "Boa Vista"},
                {"id": 1400159, "nome": "Cantá"},
                {"id": 1400209, "nome": "Caracaraí"},
            ],
        )
    if "/malhas/estados/RR" in p:
        feats = [
            {"type": "Feature", "properties": {"codarea": c}, "geometry": QUADRADO}
            for c in ("1400100", "1400159", "1400209")
        ]
        return httpx.Response(200, json={"type": "FeatureCollection", "features": feats})
    if p.endswith("/localidades/estados"):
        return httpx.Response(200, json=[{"id": 14, "sigla": "RR", "nome": "Roraima"}])
    if "/malhas/paises/BR" in p:
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "properties": {"codarea": "14"}, "geometry": QUADRADO}
                ],
            },
        )
    return httpx.Response(404)


def _fonte(tmp: Path) -> FonteGeo:
    return FonteGeo(tmp, httpx.Client(transport=httpx.MockTransport(_ibge)))


def test_normalizar() -> None:
    assert normalizar("São João d'Aliança") == normalizar("SAO JOAO D ALIANCA")
    assert normalizar("Embu-Guaçu") == "EMBU GUACU"


def test_correspondencia_por_nome(tmp_path: Path) -> None:
    malha = _fonte(tmp_path).municipios(
        "RR", {90010: "BOA VISTA", 90050: "CANTÁ", 99999: "INEXISTENTE"}
    )
    props = {f["properties"]["nm"]: f["properties"]["cd_municipio_tse"] for f in malha["features"]}
    assert props == {"Boa Vista": 90010, "Cantá": 90050, "Caracaraí": None}
    c = malha["correspondencia"]
    assert (c["casados"], c["tse_sem_par"]) == (2, ["INEXISTENTE"])
    assert (tmp_path / "municipios_RR.geojson").exists()  # cache


def test_cache_dispensa_rede(tmp_path: Path) -> None:
    _fonte(tmp_path).ufs()
    sem_rede = FonteGeo(
        tmp_path, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    )
    assert sem_rede.ufs()["features"][0]["properties"]["sg_uf"] == "RR"
    with pytest.raises(ErroGeo, match="indisponível"):
        sem_rede.municipios("SP", {})


def test_rotas(client: TestClient, tmp_path: Path) -> None:
    client.app.dependency_overrides[obter_fonte_geo] = lambda: _fonte(tmp_path)  # type: ignore[attr-defined]
    r = client.get("/geo/municipios", params={"uf": "RR"})
    assert r.status_code == 200
    body: dict[str, Any] = r.json()
    nomes = {f["properties"]["nm"] for f in body["features"] if f["properties"]["cd_municipio_tse"]}
    assert {"Boa Vista", "Cantá", "Caracaraí"} == nomes  # fixtures usam nomes reais de RR
    assert client.get("/geo/ufs").json()["features"][0]["properties"]["sg_uf"] == "RR"
    assert client.get("/geo/municipios", params={"uf": "ZZ"}).status_code == 404


def test_aliases_e_similaridade() -> None:
    from app.geo import _corresponder

    ibge = {
        "1": "São Luiz do Anauá",
        "2": "Alvorada D'Oeste",
        "3": "Januário Cicco",
        "4": "Boa Vista",
    }
    tse = {10: "SÃO LUIZ", 20: "ALVORADA DO OESTE", 30: "BOA SAÚDE", 40: "BOA VISTA"}
    assert _corresponder("RR", {10: tse[10]}, {"1": ibge["1"]}) == {"1": 10}
    assert _corresponder("RO", {20: tse[20], 40: tse[40]}, {"2": ibge["2"], "4": ibge["4"]}) == {
        "2": 20,
        "4": 40,
    }
    assert _corresponder("RN", {30: tse[30]}, {"3": ibge["3"]}) == {"3": 30}
    # nada parecido: fica sem par
    assert _corresponder("SP", {50: "XYZ"}, {"9": "Campinas"}) == {}
