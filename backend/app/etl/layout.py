"""Layout dos arquivos de dados abertos do TSE (2026).

Cabeçalhos copiados dos arquivos publicados em 26/10/2026:
- votacao_secao/votacao_secao_2026_BR.zip  (Presidente, 1º e 2º turnos)
- detalhe_votacao_secao/detalhe_votacao_secao_2026.zip  (membro *_BR.csv)

Convenções: separador ';', strings entre aspas, codificação Latin-1.
Linhas com zero votos são omitidas pelo TSE no arquivo de votação.
"""

from typing import Final

CSV_DELIM: Final = ";"
CSV_ENCODING: Final = "latin-1"

CD_CARGO_PRESIDENTE: Final = 1
NR_VOTAVEL_BRANCO: Final = 95
NR_VOTAVEL_NULO: Final = 96

VOTACAO_COLUNAS: Final[tuple[str, ...]] = (
    "DT_GERACAO",
    "HH_GERACAO",
    "ANO_ELEICAO",
    "CD_TIPO_ELEICAO",
    "NM_TIPO_ELEICAO",
    "NR_TURNO",
    "CD_ELEICAO",
    "DS_ELEICAO",
    "DT_ELEICAO",
    "TP_ABRANGENCIA",
    "SG_UF",
    "SG_UE",
    "NM_UE",
    "CD_MUNICIPIO",
    "NM_MUNICIPIO",
    "NR_ZONA",
    "NR_SECAO",
    "CD_CARGO",
    "DS_CARGO",
    "NR_VOTAVEL",
    "NM_VOTAVEL",
    "QT_VOTOS",
    "NR_LOCAL_VOTACAO",
    "SQ_CANDIDATO",
    "NM_LOCAL_VOTACAO",
    "DS_LOCAL_VOTACAO_ENDERECO",
)

DETALHE_COLUNAS: Final[tuple[str, ...]] = (
    "DT_GERACAO",
    "HH_GERACAO",
    "ANO_ELEICAO",
    "CD_TIPO_ELEICAO",
    "NM_TIPO_ELEICAO",
    "NR_TURNO",
    "CD_ELEICAO",
    "DS_ELEICAO",
    "DT_ELEICAO",
    "TP_ABRANGENCIA",
    "SG_UF",
    "SG_UE",
    "NM_UE",
    "CD_MUNICIPIO",
    "NM_MUNICIPIO",
    "NR_ZONA",
    "NR_SECAO",
    "CD_CARGO",
    "DS_CARGO",
    "QT_APTOS",
    "QT_COMPARECIMENTO",
    "QT_ABSTENCOES",
    "QT_VOTOS_NOMINAIS",
    "QT_VOTOS_BRANCOS",
    "QT_VOTOS_NULOS",
    "QT_VOTOS_LEGENDA",
    "QT_VOTOS_ANULADOS_APU_SEP",
    "NR_LOCAL_VOTACAO",
    "NM_LOCAL_VOTACAO",
    "DS_LOCAL_VOTACAO_ENDERECO",
    "DT_RECEBIMENTO_BU_HOR_TSE",
    "DT_PRIM_TOT_PARCIAL_HOR_TSE",
    "DS_ORIGEM_VOTO",
    "ST_SECAO_INSTALADA",
    "ST_SECAO_ANULADA",
    "CD_MODELO_URNA",
    "DS_MODELO_URNA",
)

# Colunas obrigatórias para o ETL. As demais são opcionais (podem faltar em
# outros anos) e entram como nulas.
VOTACAO_OBRIGATORIAS: Final = frozenset(
    {
        "ANO_ELEICAO",
        "NR_TURNO",
        "SG_UF",
        "CD_MUNICIPIO",
        "NM_MUNICIPIO",
        "NR_ZONA",
        "NR_SECAO",
        "CD_CARGO",
        "NR_VOTAVEL",
        "NM_VOTAVEL",
        "QT_VOTOS",
    }
)
DETALHE_OBRIGATORIAS: Final = frozenset(
    {
        "ANO_ELEICAO",
        "NR_TURNO",
        "SG_UF",
        "CD_MUNICIPIO",
        "NR_ZONA",
        "NR_SECAO",
        "CD_CARGO",
        "QT_APTOS",
        "QT_COMPARECIMENTO",
        "QT_ABSTENCOES",
        "QT_VOTOS_NOMINAIS",
        "QT_VOTOS_BRANCOS",
        "QT_VOTOS_NULOS",
    }
)

URL_BASE_TSE: Final = "https://cdn.tse.jus.br/estatistica/sead/odsele"


def nome_zip_votacao(ano: int) -> str:
    return f"votacao_secao_{ano}_BR.zip"


def nome_zip_detalhe(ano: int) -> str:
    return f"detalhe_votacao_secao_{ano}.zip"


def membro_csv_votacao(ano: int) -> str:
    return f"votacao_secao_{ano}_BR.csv"


def membro_csv_detalhe(ano: int) -> str:
    return f"detalhe_votacao_secao_{ano}_BR.csv"


# Candidaturas (consulta_cand): dá partido, federação e nome de urna a cada
# número de candidato. Opcional: sem o arquivo, o partido aparece como o número.
CANDIDATOS_OBRIGATORIAS: Final = frozenset(
    {
        "NR_TURNO",
        "CD_CARGO",
        "SQ_CANDIDATO",
        "NR_CANDIDATO",
        "NM_URNA_CANDIDATO",
        "NR_PARTIDO",
        "SG_PARTIDO",
        "NM_PARTIDO",
    }
)
CANDIDATOS_COLUNAS: Final = (
    "ANO_ELEICAO",
    "NR_TURNO",
    "CD_CARGO",
    "DS_CARGO",
    "SQ_CANDIDATO",
    "NR_CANDIDATO",
    "NM_CANDIDATO",
    "NM_URNA_CANDIDATO",
    "DS_SITUACAO_CANDIDATURA",
    "NR_PARTIDO",
    "SG_PARTIDO",
    "NM_PARTIDO",
    "NM_FEDERACAO",
    "SG_FEDERACAO",
    "NM_COLIGACAO",
    "DS_COMPOSICAO_COLIGACAO",
    "DS_SIT_TOT_TURNO",
)


def nome_zip_candidatos(ano: int) -> str:
    return f"consulta_cand_{ano}.zip"


def membro_csv_candidatos(ano: int) -> str:
    return f"consulta_cand_{ano}_BR.csv"
