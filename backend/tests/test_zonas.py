"""Análise por zona (T36): empates, resultado idêntico, concentração e laudo."""

from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.stats.zonas import _nome, _pares, _teste_candidato, _teste_resultado


def _zonas_sinteticas(n_zonas: int, seed: int) -> pd.DataFrame:
    """Seções sem nenhuma cópia: votos de dois finalistas correlacionados."""
    rng = np.random.default_rng(seed)
    partes = []
    for z in range(n_zonas):
        n = int(rng.integers(60, 400))
        total = rng.normal(250, 60, n).clip(40, 450)
        share = rng.beta(8, 6, n)
        a = rng.binomial(total.astype(int), share)
        b = total.astype(int) - a - rng.binomial(total.astype(int), 0.05)
        partes.append(
            pd.DataFrame({"nr_turno": 2, "sg_uf": "XX", "nr_zona": z, "a": a, "b": b.clip(0)})
        )
    return pd.concat(partes, ignore_index=True)


def test_esperado_sem_vies_e_calibrado() -> None:
    d = _zonas_sinteticas(600, 7)
    d = d[(d["a"] >= 5) & (d["b"] >= 5)]
    t, _ = _pares(d, ["a"])
    # sem cópias, o total de pares observado bate com o esperado pelos vizinhos
    assert abs(t["pares_obs"].sum() / t["esp_viz"].sum() - 1) < 0.03
    um = _teste_candidato(d, "a")
    assert (um["p_value"] < 0.01).mean() < 0.03
    ambos = _teste_resultado(d)
    assert (ambos["p_value"] < 0.01).mean() < 0.02


def test_copias_aparecem_no_resultado_identico() -> None:
    d = _zonas_sinteticas(300, 11)
    d = d[(d["a"] >= 5) & (d["b"] >= 5)].reset_index(drop=True)
    alvo = d.index[d["nr_zona"] == 0][:16]
    # 8 seções copiam o resultado de outras 8 da mesma zona
    d.loc[alvo[8:], ["a", "b"]] = d.loc[alvo[:8], ["a", "b"]].to_numpy()
    r = _teste_resultado(d)
    p0 = float(r.xs(0, level="nr_zona")["p_value"].iloc[0])
    assert p0 < 1e-5
    assert (r["p_value"] < p0).sum() == 0


def test_fixtures(db_completo: Path, manifesto: dict[str, Any]) -> None:
    con = duckdb.connect(str(db_completo), read_only=True)
    alarmes = {
        (c, t, uf, z)
        for c, t, uf, z in con.execute(
            "SELECT criterio, nr_turno, sg_uf, nr_zona FROM res_zonas_empates WHERE anomalia"
        ).fetchall()
    }
    # A9: cópias do resultado dos dois finalistas na zona 8 do AC, 2º turno
    assert ("resultado", 2, "AC", 8) in alarmes
    # ... que o teste valor a valor não vê
    (n,) = con.execute(
        "SELECT count(*) FROM res_repeticoes WHERE anomalia AND sg_uf = 'AC' AND nr_zona = 8"
    ).fetchall()[0]
    assert n == 0
    # A1: 15 seções com 114 votos em Mucajaí (RR, zona 6), 1º turno
    assert ("candidato", 1, "RR", 6) in alarmes
    # Fora das plantas, só o efeito colateral conhecido de A6 (Cantá, zona 4 de RR)
    plantadas = {("RR", 6), ("AC", 8), ("RR", 4)}
    assert {(uf, z) for _, _, uf, z in alarmes} <= plantadas
    # Concentração: A8 (biometria, RR 7) e A3 (abstenção, Feijó: AC 5)
    conc = set(con.execute("SELECT sg_uf, nr_zona FROM res_zonas WHERE concentracao").fetchall())
    assert conc == {("RR", 7), ("AC", 5)}
    # Todas as zonas com planta vêm antes da primeira zona sem nada
    ordem = [
        tuple(r)
        for r in con.execute(
            "SELECT sg_uf, nr_zona FROM res_zonas ORDER BY prioridade LIMIT 6"
        ).fetchall()
    ]
    assert set(ordem) == {("RR", 4), ("RR", 6), ("RR", 7), ("AC", 5), ("AC", 9), ("AC", 8)}
    assert any(a["id"] == "A9" for a in manifesto["anomalias"])


def test_api(client: TestClient) -> None:
    r = client.get("/zonas/resumo").json()
    assert r["disponivel"] and r["contagens"]["zonas"] == 18
    assert r["contagens"]["zonas_resultado"] == 2
    lista = client.get("/zonas", params={"limite": 2}).json()
    assert lista["total"] == 18 and lista["itens"][0]["prioridade"] == 1
    assert lista["proximo_cursor"]
    so = client.get("/zonas", params={"apenas_alarmes": True, "uf": "AC"}).json()
    assert all(i["sg_uf"] == "AC" for i in so["itens"]) and so["total"] >= 3
    por_uf = client.get("/zonas", params={"ordem": "uf", "limite": 500}).json()["itens"]
    chaves = [(i["sg_uf"], i["nr_zona"]) for i in por_uf]
    assert chaves == sorted(chaves)
    ficha = client.get("/zonas/AC/8").json()
    assert ficha["zona"]["alarmes_resultado"] == 1
    assert len(ficha["secoes"]) == ficha["zona"]["n_secoes"]
    copiadas = [s for s in ficha["secoes"] if s["iguais_resultado_t2"] > 0]
    assert len(copiadas) >= 16
    resultado_t2 = next(
        t for t in ficha["testes"] if t["criterio"] == "resultado" and t["nr_turno"] == 2
    )
    assert resultado_t2["anomalia"] and resultado_t2["valores"][0]["secoes"] >= 2
    assert client.get("/zonas/AC/99").status_code == 404
    assert client.get("/zonas/totais/grupos").status_code == 200


def test_laudo_comeca_pela_zona(client: TestClient) -> None:
    rel = client.get("/relatorio").json()
    z = rel["zonas"]
    assert z["zonas_no_escopo"] == 18 and z["zonas_com_alarme"] == 6
    assert z["prioritarias"][0]["local"] == "Cantá/RR, zona 4 (e mais 2 municípios)"
    ac8 = next(p for p in z["prioritarias"] if p["sg_uf"] == "AC" and p["nr_zona"] == 8)
    assert any(a["alarme"] and a["criterio"].startswith("resultado") for a in ac8["achados"])
    assert len(z["totais_iguais_brasil"]) == 4
    limiar = z["mais_proxima_do_limiar"]
    assert limiar and not limiar["achado"]["alarme"]
    assert _nome("SÃO SEBASTIÃO DO PASSÉ") == "São Sebastião do Passé"
    assert ac8["secoes_com_alarme"] == 0 and "secoes_com_alarme_esperadas_pelo_tamanho" in ac8
    uf = client.get("/relatorio", params={"nivel": "uf", "uf": "AC"}).json()["zonas"]
    assert uf["zonas_no_escopo"] == 10
    assert all(p["sg_uf"] == "AC" for p in uf["prioritarias"])


@pytest.mark.parametrize("rota", ["/zonas", "/zonas/resumo"])
def test_sem_tabelas(rota: str, client: TestClient) -> None:
    assert client.get(rota).status_code == 200
