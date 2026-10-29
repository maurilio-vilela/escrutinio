"""Testes do gerador de dados sintéticos (T05)."""

import csv
import hashlib
import io
import zipfile
from pathlib import Path

from app.etl.fixtures import FINALISTAS, GeradorFixtures, escrever_fixtures
from app.etl.layout import CSV_ENCODING, DETALHE_COLUNAS, VOTACAO_COLUNAS


def _ler(zip_path: Path) -> list[dict[str, str]]:
    with zipfile.ZipFile(zip_path) as z:
        nome = z.namelist()[0]
        texto = z.read(nome).decode(CSV_ENCODING)
    return list(csv.DictReader(io.StringIO(texto), delimiter=";"))


def _sha(p: Path) -> str:
    with zipfile.ZipFile(p) as z:
        return hashlib.sha256(z.read(z.namelist()[0])).hexdigest()


def test_reprodutivel_por_seed(tmp_path: Path) -> None:
    escrever_fixtures(tmp_path / "a", seed=7)
    escrever_fixtures(tmp_path / "b", seed=7)
    escrever_fixtures(tmp_path / "c", seed=8)
    a, b, c = (tmp_path / x / "votacao_secao_2026_BR.zip" for x in "abc")
    assert _sha(a) == _sha(b)
    assert _sha(a) != _sha(c)


def test_layout_igual_ao_tse(tmp_path: Path) -> None:
    escrever_fixtures(tmp_path, escala=0.1)
    with zipfile.ZipFile(tmp_path / "votacao_secao_2026_BR.zip") as z:
        cab = z.read("votacao_secao_2026_BR.csv").decode(CSV_ENCODING).splitlines()[0]
    assert cab == ";".join(f'"{c}"' for c in VOTACAO_COLUNAS)
    det = _ler(tmp_path / "detalhe_votacao_secao_2026.zip")
    assert tuple(det[0].keys()) == DETALHE_COLUNAS


def test_consistencia_interna() -> None:
    g = GeradorFixtures(seed=1)
    g.gerar()
    for s in g.secoes:
        for turno, v in s.votos.items():
            aptos = s.aptos_t2 if (turno == 2 and s.aptos_t2) else s.aptos
            assert all(q >= 0 for q in v.values())
            assert sum(v.values()) <= aptos
        if 2 in s.votos:
            assert set(s.votos[2]) == {95, 96, *FINALISTAS}


def test_zeros_omitidos_e_outro_cargo_presente(tmp_path: Path) -> None:
    escrever_fixtures(tmp_path)
    linhas = _ler(tmp_path / "votacao_secao_2026_BR.zip")
    assert all(int(r["QT_VOTOS"]) > 0 for r in linhas)
    assert any(r["CD_CARGO"] == "3" for r in linhas)


def test_anomalias_plantadas_estao_nos_dados() -> None:
    g = GeradorFixtures(seed=2026)
    g.gerar()
    tipos = {a.tipo for a in g.anomalias}
    assert tipos == {
        "repeticao",
        "delta_abstencao",
        "salto_zero",
        "agregacao_benigna",
        "benford_2bl",
        "repeticao_nacional",
        "biometria",
        "resultado_identico",
    }
    idx = {(s.uf, s.cd_municipio, s.zona, s.secao): s for s in g.secoes}
    for a in g.anomalias:
        if a.tipo == "repeticao":
            assert len(a.secoes) >= 8
            for k in a.secoes:
                s = idx[(k["sg_uf"], k["cd_municipio"], k["nr_zona"], k["nr_secao"])]
                assert s.votos[1][a.detalhes["nr_votavel"]] == a.detalhes["qt_votos"]
        if a.tipo == "repeticao_nacional":
            assert len(a.secoes) >= 50 and a.detalhes["n_zonas"] >= 10
            for k in a.secoes:
                s = idx[(k["sg_uf"], k["cd_municipio"], k["nr_zona"], k["nr_secao"])]
                assert s.votos[2][a.detalhes["nr_votavel"]] == a.detalhes["qt_votos"]
        if a.tipo == "resultado_identico":
            assert a.detalhes["pares"] >= 6
            ss = [
                idx[(k["sg_uf"], k["cd_municipio"], k["nr_zona"], k["nr_secao"])] for k in a.secoes
            ]
            for origem, copia in zip(ss[::2], ss[1::2], strict=True):
                assert (origem.votos[2][10], origem.votos[2][20]) == (
                    copia.votos[2][10],
                    copia.votos[2][20],
                )
        if a.tipo == "salto_zero":
            for k in a.secoes:
                s = idx[(k["sg_uf"], k["cd_municipio"], k["nr_zona"], k["nr_secao"])]
                assert sum(s.votos[1].values()) == 0
                assert sum(s.votos[2].values()) > 0
        if a.tipo == "agregacao_benigna":
            for par in a.detalhes["pares"]:
                ag = par["agregada"]
                s = idx[(ag["sg_uf"], ag["cd_municipio"], ag["nr_zona"], ag["nr_secao"])]
                assert 2 not in s.votos
