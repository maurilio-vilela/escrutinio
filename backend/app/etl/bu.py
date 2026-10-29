"""Carga do Boletim de Urna (BU na Web) do TSE (T33).

O BU traz, por seção, dados que os arquivos de votação não têm: horário de
abertura e de encerramento da urna, eleitores com biometria que não foram
habilitados por ela (liberados de outra forma), seções agregadas à urna e a
emissão do boletim.

Os CSVs são grandes (SP no 1º turno passa de 10 GB descompactado, por ter
todos os cargos). Cada zip é extraído para um temporário, filtrado no DuckDB
(só Presidente, uma linha por seção) e o temporário é apagado em seguida.

Horário: o BU registra a hora local da urna. Desde 2022 a votação no Brasil
segue o horário de Brasília (8h às 17h); no exterior, o horário local. O fuso
de cada município é deduzido dos próprios dados: a diferença entre 8h e a
hora mediana de abertura das urnas do município (no exterior, zero).
"""

from __future__ import annotations

import logging
import tempfile
import zipfile
from pathlib import Path

import duckdb

from app.etl.carga_raw import _col, _fonte_csv, conferir_tamanho, validar_cabecalho

log = logging.getLogger(__name__)

BU_OBRIGATORIAS = frozenset(
    {
        "NR_TURNO",
        "SG_UF",
        "CD_MUNICIPIO",
        "NR_ZONA",
        "NR_SECAO",
        "CD_CARGO_PERGUNTA",
        "QT_APTOS",
        "QT_COMPARECIMENTO",
        "QT_VOTOS",
        "NR_VOTAVEL",
        "DT_ABERTURA",
        "DT_ENCERRAMENTO",
        "QT_ELEI_BIOM_SEM_HABILITACAO",
    }
)

_DDL_VOTOS = """
CREATE TABLE IF NOT EXISTS raw_bu_votos (
    nr_turno TINYINT, sg_uf VARCHAR, cd_municipio INTEGER, nr_zona INTEGER,
    nr_secao INTEGER, nr_votavel INTEGER, qt_votos INTEGER
)
"""

_DDL = """
CREATE TABLE IF NOT EXISTS raw_bu_secao (
    nr_turno TINYINT, sg_uf VARCHAR, cd_municipio INTEGER, nr_zona INTEGER,
    nr_secao INTEGER, nr_local_votacao INTEGER, ds_tipo_urna VARCHAR,
    dt_abertura TIMESTAMP, dt_encerramento TIMESTAMP, dt_emissao_bu TIMESTAMP,
    dt_bu_recebido TIMESTAMP, qt_biom_sem_hab INTEGER, ds_secoes_agregadas VARCHAR,
    qt_aptos INTEGER, qt_comparecimento INTEGER, qt_votos_presidente INTEGER,
    arquivo VARCHAR
)
"""


def _ts(cab: list[str], nome: str, alias: str) -> str:
    """O BU usa 'AAAA-MM-DD hh:mm:ss'."""
    if nome not in cab:
        return f"CAST(NULL AS TIMESTAMP) AS {alias}"
    return f"TRY_CAST(any_value({nome}) AS TIMESTAMP) AS {alias}"


def carregar_bu_csv(con: duckdb.DuckDBPyConnection, csv_path: Path, arquivo: str) -> int:
    """Uma linha por (turno, seção) de Presidente; devolve quantas seções."""
    cab = validar_cabecalho(csv_path, BU_OBRIGATORIAS)
    fonte = _fonte_csv(csv_path)

    def unico(nome: str, tipo: str, alias: str) -> str:
        expr = _col(cab, nome, tipo, alias).rsplit(" AS ", 1)[0]
        return f"any_value({expr}) AS {alias}"

    con.execute(_DDL)
    antes = con.execute("SELECT count(*) FROM raw_bu_secao").fetchone()
    con.execute(
        f"""
        INSERT INTO raw_bu_secao
        SELECT TRY_CAST(NR_TURNO AS TINYINT), TRIM(SG_UF), TRY_CAST(CD_MUNICIPIO AS INTEGER),
               TRY_CAST(NR_ZONA AS INTEGER), TRY_CAST(NR_SECAO AS INTEGER),
               {unico("NR_LOCAL_VOTACAO", "INTEGER", "nr_local_votacao")},
               {unico("DS_TIPO_URNA", "VARCHAR", "ds_tipo_urna")},
               {_ts(cab, "DT_ABERTURA", "dt_abertura")},
               {_ts(cab, "DT_ENCERRAMENTO", "dt_encerramento")},
               {_ts(cab, "DT_EMISSAO_BU", "dt_emissao_bu")},
               {_ts(cab, "DT_BU_RECEBIDO", "dt_bu_recebido")},
               {unico("QT_ELEI_BIOM_SEM_HABILITACAO", "INTEGER", "qt_biom_sem_hab")},
               {unico("DS_SECOES_AGREGADAS", "VARCHAR", "ds_secoes_agregadas")},
               {unico("QT_APTOS", "INTEGER", "qt_aptos")},
               {unico("QT_COMPARECIMENTO", "INTEGER", "qt_comparecimento")},
               sum(TRY_CAST(QT_VOTOS AS INTEGER))::INTEGER,
               ?
        FROM {fonte}
        WHERE TRY_CAST(CD_CARGO_PERGUNTA AS INTEGER) = 1
        GROUP BY 1, 2, 3, 4, 5
        """,
        [arquivo],
    )
    # Votos de cada votável no BU, para conferir com o arquivo de votação.
    con.execute(_DDL_VOTOS)
    con.execute(
        f"""
        INSERT INTO raw_bu_votos
        SELECT TRY_CAST(NR_TURNO AS TINYINT), TRIM(SG_UF), TRY_CAST(CD_MUNICIPIO AS INTEGER),
               TRY_CAST(NR_ZONA AS INTEGER), TRY_CAST(NR_SECAO AS INTEGER),
               TRY_CAST(NR_VOTAVEL AS INTEGER), sum(TRY_CAST(QT_VOTOS AS INTEGER))::INTEGER
        FROM {fonte}
        WHERE TRY_CAST(CD_CARGO_PERGUNTA AS INTEGER) = 1
        GROUP BY 1, 2, 3, 4, 5, 6
        """
    )
    depois = con.execute("SELECT count(*) FROM raw_bu_secao").fetchone()
    return int((depois or (0,))[0]) - int((antes or (0,))[0])


def carregar_bu(con: duckdb.DuckDBPyConnection, pasta: Path) -> dict[str, int]:
    """Carrega todos os zips de `pasta` (bweb_*.zip). Recria a tabela."""
    con.execute("DROP TABLE IF EXISTS raw_bu_secao")
    con.execute("DROP TABLE IF EXISTS raw_bu_votos")
    con.execute(_DDL)
    con.execute(_DDL_VOTOS)
    zips = sorted(pasta.glob("bweb_*.zip"))
    if not zips:
        log.warning("Nenhum Boletim de Urna em %s", pasta)
        return {}
    contagem: dict[str, int] = {}
    with tempfile.TemporaryDirectory(dir=pasta) as tmp:
        for z in zips:
            with zipfile.ZipFile(z) as arq:
                membros = [i for i in arq.infolist() if i.filename.lower().endswith(".csv")]
                for m in membros:
                    conferir_tamanho(m, z.name)
                    alvo = Path(arq.extract(m, tmp))
                    try:
                        n = carregar_bu_csv(con, alvo, z.name)
                    finally:
                        alvo.unlink(missing_ok=True)
                    contagem[z.name] = contagem.get(z.name, 0) + n
            log.info("%s: %s seções de Presidente", z.name, f"{contagem.get(z.name, 0):,}")
    return contagem
