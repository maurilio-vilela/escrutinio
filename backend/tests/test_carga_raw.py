"""Testes da carga raw (T06)."""

import json
import zipfile
from pathlib import Path

import duckdb
import pytest

from app.etl.carga_raw import ErroLayout, carregar_raw, validar_cabecalho
from app.etl.layout import VOTACAO_OBRIGATORIAS


@pytest.fixture(scope="module")
def con_raw(dir_fixtures: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    carregar_raw(con, dir_fixtures, 2026, "sintetico")
    return con


def test_filtra_presidente_e_conta(con_raw: duckdb.DuckDBPyConnection) -> None:
    linhas, outros = con_raw.execute(
        "SELECT linhas_carregadas, linhas_outros_cargos FROM meta_carga "
        "WHERE tabela = 'raw_votacao_secao'"
    ).fetchone() or (0, 0)
    assert outros == 50
    assert con_raw.execute("SELECT count(*) FROM raw_votacao_secao").fetchone() == (linhas,)
    assert con_raw.execute(
        "SELECT count(*) FROM raw_votacao_secao WHERE nm_votavel LIKE 'GOVERNADOR%'"
    ).fetchone() == (0,)


def test_tipos_e_chaves(con_raw: duckdb.DuckDBPyConnection) -> None:
    tipos = {r[0]: r[1] for r in con_raw.execute("DESCRIBE raw_votacao_secao").fetchall()}
    assert tipos["qt_votos"] == "INTEGER"
    assert tipos["nr_turno"] == "TINYINT"
    nulos = con_raw.execute(
        "SELECT count(*) FROM raw_votacao_secao WHERE sg_uf IS NULL OR cd_municipio IS NULL "
        "OR nr_zona IS NULL OR nr_secao IS NULL OR qt_votos IS NULL"
    ).fetchone()
    assert nulos == (0,)


def test_detalhe_tem_colunas_2026(con_raw: duckdb.DuckDBPyConnection) -> None:
    r = con_raw.execute(
        "SELECT count(*), count(dt_recebimento_bu), count(cd_modelo_urna) "
        "FROM raw_detalhe_votacao_secao"
    ).fetchone()
    assert r is not None and r[0] > 0 and r[0] == r[1] == r[2]


def test_soma_votos_bate_com_detalhe(con_raw: duckdb.DuckDBPyConnection) -> None:
    dif = con_raw.execute(
        """
        WITH v AS (SELECT nr_turno, sum(qt_votos) s FROM raw_votacao_secao GROUP BY 1),
             d AS (SELECT nr_turno, sum(qt_comparecimento) s FROM raw_detalhe_votacao_secao
                   GROUP BY 1)
        SELECT count(*) FROM v JOIN d USING (nr_turno) WHERE v.s <> d.s
        """
    ).fetchone()
    assert dif == (0,)


def test_meta_carga_registra_fonte_e_hash(con_raw: duckdb.DuckDBPyConnection) -> None:
    rows = con_raw.execute("SELECT fonte, length(sha256_zip) FROM meta_carga").fetchall()
    assert rows == [("sintetico", 64), ("sintetico", 64)]


def test_layout_invalido_falha_com_mensagem(tmp_path: Path) -> None:
    csv = tmp_path / "x.csv"
    csv.write_text('"SG_UF";"QT_VOTOS"\n"RR";1\n', encoding="latin-1")
    with pytest.raises(ErroLayout, match="NR_SECAO"):
        validar_cabecalho(csv, VOTACAO_OBRIGATORIAS)


def test_zip_ausente(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        carregar_raw(duckdb.connect(), tmp_path, 2026, "tse")


def test_manifesto_existe(dir_fixtures: Path) -> None:
    m = json.loads((dir_fixtures / "manifesto_fixtures.json").read_text(encoding="utf-8"))
    assert m["fonte"] == "sintetico"
    with zipfile.ZipFile(dir_fixtures / "votacao_secao_2026_BR.zip") as z:
        assert z.namelist() == ["votacao_secao_2026_BR.csv"]


def test_extracao_refaz_quando_zip_e_mais_novo_mesmo_tamanho(tmp_path: Path) -> None:
    """Regressão: republicação com o mesmo tamanho em bytes não pode usar o CSV antigo."""
    import os
    import time

    from app.etl.carga_raw import extrair_csv

    zp = tmp_path / "x.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("a.csv", "v\n120\n")
    out = tmp_path / "out"
    assert extrair_csv(zp, "a.csv", out).read_text() == "v\n120\n"
    passado = time.time() - 60
    os.utime(out / "a.csv", (passado, passado))
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("a.csv", "v\n392\n")  # mesmo tamanho
    assert extrair_csv(zp, "a.csv", out).read_text() == "v\n392\n"
