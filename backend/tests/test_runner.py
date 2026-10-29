"""Testes do runner e do contrato RelatorioAnomalias (T12)."""

import json
from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.relatorio import Escopo, RelatorioAnomalias
from app.stats.runner import executar, filtro_escopo, montar_relatorio


@pytest.fixture(scope="module")
def con_exec(db_modelado: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(db_modelado))
    executar(con, Settings())
    return con


def test_execucao_registrada(con_exec: duckdb.DuckDBPyConnection) -> None:
    r = con_exec.execute(
        "SELECT fonte, parametros, anomalias FROM res_execucoes ORDER BY concluida_em DESC"
    ).fetchone()
    assert r is not None
    assert r[0] == "sintetico"
    assert json.loads(r[1])["repeticoes"]["alfa"] == 0.05
    contagens = json.loads(r[2])
    assert contagens["repeticoes"] > 0 and contagens["deltas"] > 0


def test_relatorio_nacional_valido(con_exec: duckdb.DuckDBPyConnection) -> None:
    rel = montar_relatorio(con_exec)
    # Ida e volta pelo JSON: o contrato é estável.
    copia = RelatorioAnomalias.model_validate_json(rel.model_dump_json())
    assert copia == rel
    assert "SINTÉTICOS" in rel.ressalvas[0]
    assert rel.resumo.repeticoes.anomalias == len(rel.repeticoes)
    assert rel.repeticoes[0].qt_votos_repetido == 114
    assert len(rel.repeticoes[0].secoes) == rel.repeticoes[0].secoes_com_esse_valor
    assert all(r.raridade.startswith(("cerca", "menor")) for r in rel.repeticoes)
    tipos = {d.tipo for d in rel.deltas}
    assert {"salto_zero", "delta_extremo"} <= tipos


def test_relatorio_por_escopo(con_exec: duckdb.DuckDBPyConnection) -> None:
    rel = montar_relatorio(con_exec, Escopo(nivel="uf", sg_uf="AC"))
    assert rel.escopo.descricao == "UF AC"
    assert all(d.secao.sg_uf == "AC" for d in rel.deltas)
    assert all(r.sg_uf == "AC" for r in rel.repeticoes)
    rr = montar_relatorio(con_exec, Escopo(nivel="zona", sg_uf="RR", nr_zona=6))
    assert [r.qt_votos_repetido for r in rr.repeticoes] == [114]
    assert rr.resumo.secoes_no_escopo == 110


def test_numeros_ja_arredondados(con_exec: duckdb.DuckDBPyConnection) -> None:
    rel = montar_relatorio(con_exec)
    for d in rel.deltas:
        if d.unidade == "%":
            assert d.valor_1turno == round(d.valor_1turno, 1)


def test_filtro_escopo_sanitiza() -> None:
    # A UF é validada no próprio Escopo...
    with pytest.raises(ValidationError):
        Escopo(nivel="uf", sg_uf="SP' OR 1=1 --")
    # ...e o filtro continua tirando aspas mesmo de um Escopo não validado.
    f = filtro_escopo(Escopo.model_construct(nivel="uf", sg_uf="SP' OR 1=1 --"))
    assert "'" not in f.split("= ", 1)[1].strip("'")


def test_sem_execucao_erro_claro() -> None:
    with pytest.raises(RuntimeError, match="make stats"):
        montar_relatorio(duckdb.connect())
