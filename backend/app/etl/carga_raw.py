"""Carga dos CSVs do TSE para a camada raw do DuckDB (T06).

Etapas: extrair o CSV do .zip, validar o cabeçalho, ler tudo como texto,
filtrar Presidente (CD_CARGO = 1), tipar e gravar `raw_votacao_secao` e
`raw_detalhe_votacao_secao`. As candidaturas (`raw_candidatura`, T26) são
opcionais: sem o arquivo, a análise segue e o partido aparece como o número.
Cada arquivo carregado é registrado em
`meta_carga` com hash, contagens e origem (tse ou sintetico).
"""

from __future__ import annotations

import hashlib
import logging
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from app.etl.layout import (
    CANDIDATOS_OBRIGATORIAS,
    CD_CARGO_PRESIDENTE,
    CSV_DELIM,
    CSV_ENCODING,
    DETALHE_OBRIGATORIAS,
    VOTACAO_OBRIGATORIAS,
    membro_csv_candidatos,
    membro_csv_detalhe,
    membro_csv_votacao,
    nome_zip_candidatos,
    nome_zip_detalhe,
    nome_zip_votacao,
)

log = logging.getLogger(__name__)


class ErroLayout(ValueError):
    """O arquivo não tem as colunas obrigatórias esperadas."""


@dataclass(frozen=True)
class ResultadoCarga:
    tabela: str
    arquivo: str
    linhas_arquivo: int
    linhas_carregadas: int
    linhas_outros_cargos: int


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


# Maior CSV aceito ao descompactar (o maior do TSE, SP no BU, passa de 10 GB):
# protege o disco de um zip adulterado que se expande sem fim.
TAMANHO_MAX_MEMBRO = 40 * 1024**3


def conferir_tamanho(info: zipfile.ZipInfo, zip_nome: str) -> None:
    if info.file_size > TAMANHO_MAX_MEMBRO:
        raise ValueError(
            f"{zip_nome}: {info.filename} descompactado teria {info.file_size} bytes, "
            f"acima do limite de {TAMANHO_MAX_MEMBRO}"
        )


def extrair_csv(zip_path: Path, membro: str, destino: Path) -> Path:
    """Extrai `membro` do zip para `destino`, reaproveitando se já extraído.

    Só reaproveita se o CSV tiver o tamanho esperado **e** for mais novo que o
    zip. Tamanho igual não basta: uma republicação com correções pontuais pode
    manter o mesmo número de bytes.
    """
    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / membro
    with zipfile.ZipFile(zip_path) as z:
        info = z.getinfo(membro)
        if (
            alvo.exists()
            and alvo.stat().st_size == info.file_size
            and alvo.stat().st_mtime >= zip_path.stat().st_mtime
        ):
            return alvo
        conferir_tamanho(info, zip_path.name)
        log.info("Extraindo %s de %s", membro, zip_path.name)
        z.extract(info, destino)
    alvo.touch()  # zipfile preserva a data do membro; marca a extração como recente
    return alvo


def ler_cabecalho(csv_path: Path) -> list[str]:
    with csv_path.open("r", encoding=CSV_ENCODING) as f:
        primeira = f.readline().strip()
    return [c.strip().strip('"') for c in primeira.split(CSV_DELIM)]


def validar_cabecalho(csv_path: Path, obrigatorias: frozenset[str]) -> list[str]:
    cabecalho = ler_cabecalho(csv_path)
    faltando = sorted(obrigatorias - set(cabecalho))
    if faltando:
        raise ErroLayout(f"{csv_path.name}: colunas obrigatórias ausentes: {', '.join(faltando)}")
    return cabecalho


def _fonte_csv(csv_path: Path) -> str:
    caminho = str(csv_path).replace("'", "''")
    return (
        f"read_csv('{caminho}', delim='{CSV_DELIM}', encoding='{CSV_ENCODING}', "
        "header=true, all_varchar=true, quote='\"')"
    )


def _col(cabecalho: list[str], nome: str, tipo: str, alias: str | None = None) -> str:
    """Expressão SQL tipada; coluna ausente vira NULL do tipo pedido."""
    alias = alias or nome.lower()
    if nome not in cabecalho:
        return f"CAST(NULL AS {tipo}) AS {alias}"
    if tipo == "VARCHAR":
        return (
            f"CASE WHEN TRIM({nome}) IN ('#NULO#', '#NULO', '#NE#', '#NE', '') "
            f"THEN NULL ELSE TRIM({nome}) END AS {alias}"
        )
    if tipo == "TIMESTAMP":
        return f"TRY_STRPTIME({nome}, '%d/%m/%Y %H:%M:%S') AS {alias}"
    return f"TRY_CAST({nome} AS {tipo}) AS {alias}"


def carregar_votacao(con: duckdb.DuckDBPyConnection, csv_path: Path) -> ResultadoCarga:
    cab = validar_cabecalho(csv_path, VOTACAO_OBRIGATORIAS)
    fonte = _fonte_csv(csv_path)
    colunas = ",\n  ".join(
        [
            _col(cab, "ANO_ELEICAO", "SMALLINT", "ano"),
            _col(cab, "NR_TURNO", "TINYINT"),
            _col(cab, "SG_UF", "VARCHAR"),
            _col(cab, "CD_MUNICIPIO", "INTEGER"),
            _col(cab, "NM_MUNICIPIO", "VARCHAR"),
            _col(cab, "NR_ZONA", "INTEGER"),
            _col(cab, "NR_SECAO", "INTEGER"),
            _col(cab, "NR_LOCAL_VOTACAO", "INTEGER"),
            _col(cab, "NM_LOCAL_VOTACAO", "VARCHAR"),
            _col(cab, "NR_VOTAVEL", "INTEGER"),
            _col(cab, "NM_VOTAVEL", "VARCHAR"),
            _col(cab, "SQ_CANDIDATO", "BIGINT"),
            _col(cab, "QT_VOTOS", "INTEGER"),
        ]
    )
    con.execute(
        f"CREATE OR REPLACE TABLE raw_votacao_secao AS SELECT\n  {colunas}\n"
        f"FROM {fonte} WHERE TRY_CAST(CD_CARGO AS INTEGER) = {CD_CARGO_PRESIDENTE}"
    )
    return _resultado(con, "raw_votacao_secao", csv_path, fonte)


def carregar_detalhe(con: duckdb.DuckDBPyConnection, csv_path: Path) -> ResultadoCarga:
    cab = validar_cabecalho(csv_path, DETALHE_OBRIGATORIAS)
    fonte = _fonte_csv(csv_path)
    colunas = ",\n  ".join(
        [
            _col(cab, "ANO_ELEICAO", "SMALLINT", "ano"),
            _col(cab, "NR_TURNO", "TINYINT"),
            _col(cab, "SG_UF", "VARCHAR"),
            _col(cab, "CD_MUNICIPIO", "INTEGER"),
            _col(cab, "NM_MUNICIPIO", "VARCHAR"),
            _col(cab, "NR_ZONA", "INTEGER"),
            _col(cab, "NR_SECAO", "INTEGER"),
            _col(cab, "QT_APTOS", "INTEGER"),
            _col(cab, "QT_COMPARECIMENTO", "INTEGER"),
            _col(cab, "QT_ABSTENCOES", "INTEGER"),
            _col(cab, "QT_VOTOS_NOMINAIS", "INTEGER"),
            _col(cab, "QT_VOTOS_BRANCOS", "INTEGER"),
            _col(cab, "QT_VOTOS_NULOS", "INTEGER"),
            _col(cab, "QT_VOTOS_LEGENDA", "INTEGER"),
            _col(cab, "QT_VOTOS_ANULADOS_APU_SEP", "INTEGER"),
            _col(cab, "NR_LOCAL_VOTACAO", "INTEGER"),
            _col(cab, "NM_LOCAL_VOTACAO", "VARCHAR"),
            _col(cab, "DT_RECEBIMENTO_BU_HOR_TSE", "TIMESTAMP", "dt_recebimento_bu"),
            _col(cab, "DS_ORIGEM_VOTO", "VARCHAR"),
            _col(cab, "ST_SECAO_INSTALADA", "VARCHAR"),
            _col(cab, "ST_SECAO_ANULADA", "VARCHAR"),
            _col(cab, "CD_MODELO_URNA", "INTEGER"),
            _col(cab, "DS_MODELO_URNA", "VARCHAR"),
        ]
    )
    con.execute(
        f"CREATE OR REPLACE TABLE raw_detalhe_votacao_secao AS SELECT\n  {colunas}\n"
        f"FROM {fonte} WHERE TRY_CAST(CD_CARGO AS INTEGER) = {CD_CARGO_PRESIDENTE}"
    )
    return _resultado(con, "raw_detalhe_votacao_secao", csv_path, fonte)


def carregar_candidatos(con: duckdb.DuckDBPyConnection, csv_path: Path) -> ResultadoCarga:
    cab = validar_cabecalho(csv_path, CANDIDATOS_OBRIGATORIAS)
    fonte = _fonte_csv(csv_path)
    colunas = ",\n  ".join(
        [
            _col(cab, "NR_TURNO", "TINYINT"),
            _col(cab, "SQ_CANDIDATO", "BIGINT"),
            _col(cab, "NR_CANDIDATO", "INTEGER"),
            _col(cab, "NM_CANDIDATO", "VARCHAR"),
            _col(cab, "NM_URNA_CANDIDATO", "VARCHAR"),
            _col(cab, "DS_SITUACAO_CANDIDATURA", "VARCHAR"),
            _col(cab, "NR_PARTIDO", "INTEGER"),
            _col(cab, "SG_PARTIDO", "VARCHAR"),
            _col(cab, "NM_PARTIDO", "VARCHAR"),
            _col(cab, "NM_FEDERACAO", "VARCHAR"),
            _col(cab, "SG_FEDERACAO", "VARCHAR"),
            _col(cab, "NM_COLIGACAO", "VARCHAR"),
            _col(cab, "DS_COMPOSICAO_COLIGACAO", "VARCHAR"),
            _col(cab, "DS_SIT_TOT_TURNO", "VARCHAR"),
        ]
    )
    con.execute(
        f"CREATE OR REPLACE TABLE raw_candidatura AS SELECT\n  {colunas}\n"
        f"FROM {fonte} WHERE TRY_CAST(CD_CARGO AS INTEGER) = {CD_CARGO_PRESIDENTE}"
    )
    return _resultado(con, "raw_candidatura", csv_path, fonte)


def _resultado(
    con: duckdb.DuckDBPyConnection, tabela: str, csv_path: Path, fonte: str
) -> ResultadoCarga:
    total, presidente = con.execute(
        f"SELECT count(*), count(*) FILTER (WHERE TRY_CAST(CD_CARGO AS INTEGER) = "
        f"{CD_CARGO_PRESIDENTE}) FROM {fonte}"
    ).fetchone() or (0, 0)
    (carregadas,) = con.execute(f"SELECT count(*) FROM {tabela}").fetchone() or (0,)
    if carregadas != presidente:
        raise RuntimeError(
            f"{tabela}: {carregadas} linhas carregadas, "
            f"mas o arquivo tem {presidente} de Presidente"
        )
    return ResultadoCarga(tabela, csv_path.name, total, carregadas, total - presidente)


def registrar_carga(
    con: duckdb.DuckDBPyConnection, fonte: str, ano: int, zip_path: Path, r: ResultadoCarga
) -> None:
    con.execute(
        """CREATE TABLE IF NOT EXISTS meta_carga (
            tabela VARCHAR, fonte VARCHAR, ano SMALLINT, arquivo_zip VARCHAR,
            membro_csv VARCHAR, sha256_zip VARCHAR, linhas_arquivo BIGINT,
            linhas_carregadas BIGINT, linhas_outros_cargos BIGINT, carregado_em TIMESTAMP)"""
    )
    con.execute("DELETE FROM meta_carga WHERE tabela = ?", [r.tabela])
    con.execute(
        "INSERT INTO meta_carga VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            r.tabela,
            fonte,
            ano,
            zip_path.name,
            r.arquivo,
            sha256_arquivo(zip_path),
            r.linhas_arquivo,
            r.linhas_carregadas,
            r.linhas_outros_cargos,
            datetime.now(UTC).replace(tzinfo=None),
        ],
    )


def carregar_raw(
    con: duckdb.DuckDBPyConnection, origem_dir: Path, ano: int, fonte: str
) -> list[ResultadoCarga]:
    """Carrega votação, detalhe e (se houver) candidaturas a partir dos .zip em `origem_dir`."""
    extraidos = origem_dir / "csv"
    resultados = []
    for zip_nome, membro, carregar in (
        (nome_zip_votacao(ano), membro_csv_votacao(ano), carregar_votacao),
        (nome_zip_detalhe(ano), membro_csv_detalhe(ano), carregar_detalhe),
    ):
        zip_path = origem_dir / zip_nome
        if not zip_path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {zip_path}")
        csv_path = extrair_csv(zip_path, membro, extraidos)
        r = carregar(con, csv_path)
        registrar_carga(con, fonte, ano, zip_path, r)
        log.info("%s: %s linhas de Presidente carregadas", r.tabela, f"{r.linhas_carregadas:,}")
        resultados.append(r)

    zip_cand = origem_dir / nome_zip_candidatos(ano)
    if zip_cand.exists():
        csv_path = extrair_csv(zip_cand, membro_csv_candidatos(ano), extraidos)
        r = carregar_candidatos(con, csv_path)
        registrar_carga(con, fonte, ano, zip_cand, r)
        log.info("raw_candidatura: %s candidaturas a Presidente", r.linhas_carregadas)
        resultados.append(r)
    else:
        con.execute("DROP TABLE IF EXISTS raw_candidatura")
        log.warning("%s não encontrado: partidos aparecerão só pelo número", zip_cand.name)

    # Boletim de Urna (opcional, T33): horários, biometria e seções agregadas.
    from app.etl.bu import carregar_bu

    pasta_bu = origem_dir / "buweb"
    if pasta_bu.is_dir() and any(pasta_bu.glob("bweb_*.zip")):
        n = sum(carregar_bu(con, pasta_bu).values())
        log.info("raw_bu_secao: %s seções de Presidente (dois turnos)", f"{n:,}")
    else:
        con.execute("DROP TABLE IF EXISTS raw_bu_secao")
        con.execute("DROP TABLE IF EXISTS raw_bu_votos")
    return resultados
