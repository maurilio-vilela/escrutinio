"""Eleitores e votantes comparados à população dos municípios (T41)."""

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import duckdb
import httpx
import pytest
from fastapi.testclient import TestClient

from app.populacao import ErroPopulacao, baixar, carregar, ler_sidra_texto


def _sidra(valores: dict[str, str]) -> str:
    cab = {"D1C": "Município (Código)", "V": "Valor"}
    return json.dumps([cab] + [{"D1C": k, "V": v} for k, v in valores.items()])


def test_ler_sidra() -> None:
    assert ler_sidra_texto(_sidra({"2900108": "8000", "2900207": "..."})) == {"2900108": 8000}
    with pytest.raises(ErroPopulacao):
        ler_sidra_texto("<html>erro</html>")
    with pytest.raises(ErroPopulacao):
        ler_sidra_texto(_sidra({}))


def test_baixar_reaproveita_cache(tmp_path: Path) -> None:
    pedidos: list[str] = []

    def ibge(req: httpx.Request) -> httpx.Response:
        pedidos.append(str(req.url))
        return httpx.Response(200, text=_sidra({"1": "10"}))

    cliente = httpx.Client(transport=httpx.MockTransport(ibge))
    baixar(tmp_path, cliente)
    baixar(tmp_path, cliente)
    assert len(pedidos) == 2  # um por tabela, só na primeira vez


def _municipios(con: duckdb.DuckDBPyConnection) -> list[tuple[str, int, int]]:
    """(UF, código TSE, votantes no 2º turno) dos municípios das fixtures."""
    return [
        (str(uf), int(cd), int(v))
        for uf, cd, v in con.execute(
            "SELECT sg_uf, cd_municipio, sum(qt_comparecimento) FROM fact_secao_turno "
            "WHERE nr_turno = 2 AND sg_uf <> 'ZZ' GROUP BY ALL ORDER BY ALL"
        ).fetchall()
    ]


@pytest.fixture(scope="module")
def db_populacao(db_completo: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Banco completo com população inventada: o 1º município tem mais votantes
    que habitantes, o 2º fica em 96% no Censo, o 3º em 92%, os demais em 50%."""
    caminho = tmp_path_factory.mktemp("db_pop") / "pop.duckdb"
    shutil.copy(db_completo, caminho)
    con = duckdb.connect(str(caminho))
    muns = _municipios(con)
    fatores = [0.8, 1 / 0.96, 1 / 0.92]
    censo, estimativa, par = {}, {}, {}
    for i, (uf, cd, v) in enumerate(muns):
        ibge = f"{i:07d}"
        par[(uf, cd)] = ibge
        censo[ibge] = round(v * (fatores[i] if i < 3 else 2))
        estimativa[ibge] = round(censo[ibge] * 1.05)
    del censo[f"{len(muns) - 1:07d}"]  # último sem Censo: usa só a estimativa
    assert carregar(con, censo, estimativa, par, "teste") == len(muns)
    con.close()
    return caminho


@pytest.fixture()
def cliente_pop(db_populacao: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("ELEICOES_DUCKDB_PATH", str(db_populacao))
    monkeypatch.setenv("ELEICOES_DATA_DIR", str(db_populacao.parent / "data"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    yield TestClient(create_app())
    get_settings.cache_clear()


def test_faixas(db_populacao: Path) -> None:
    con = duckdb.connect(str(db_populacao), read_only=True)
    classes = [
        r[0]
        for r in con.execute(
            "SELECT classe FROM mart_eleitores_populacao ORDER BY sg_uf, cd_municipio"
        ).fetchall()
    ]
    assert classes[:3] == ["acima", "proximo", "parecido"]
    assert set(classes[3:]) == {"abaixo"}
    (razao,) = con.execute(
        "SELECT razao_max FROM mart_eleitores_populacao ORDER BY sg_uf DESC, cd_municipio DESC"
    ).fetchone() or (None,)
    assert razao is not None and 0.45 < razao < 0.5  # só a estimativa (Censo ausente)


def test_api_resumo_e_lista(cliente_pop: TestClient) -> None:
    r = cliente_pop.get("/populacao/resumo").json()
    assert (r["acima"], r["proximo"], r["parecido"]) == (1, 1, 1)
    assert sum(u["municipios"] for u in r["ufs"]) == r["municipios"]
    lista = cliente_pop.get("/populacao/municipios").json()
    assert [m["classe"] for m in lista] == ["acima", "proximo", "parecido"]
    assert lista[0]["razao_max"] > 1
    fin = lista[0]["finalistas"]
    assert len(fin) == 2 and fin[0]["votos"] >= fin[1]["votos"]
    uf = lista[0]["sg_uf"]
    todos = cliente_pop.get("/populacao/municipios", params={"uf": uf}).json()
    assert {m["sg_uf"] for m in todos} == {uf} and len(todos) >= 1
    abaixo = cliente_pop.get("/populacao/municipios", params={"classe": "abaixo"}).json()
    assert abaixo and {m["classe"] for m in abaixo} == {"abaixo"}


def test_api_csv(cliente_pop: TestClient) -> None:
    r = cliente_pop.get("/populacao/municipios.csv")
    assert r.status_code == 200
    texto = r.content.decode("utf-8-sig")
    cab, *linhas = texto.strip().splitlines()
    assert cab.startswith("UF;Município;Código IBGE")
    assert len(linhas) == 3 and "Mais votantes que habitantes" in linhas[0]


def test_api_sem_populacao(client: TestClient) -> None:
    assert client.get("/populacao/resumo").status_code == 409


def test_api_uf_invalida(cliente_pop: TestClient) -> None:
    assert cliente_pop.get("/populacao/municipios", params={"uf": "xx"}).status_code == 422
