"""Contrato `RelatorioAnomalias`: a única entrada aceita pelo módulo de laudo (T12).

Todos os números são calculados pelo back-end. Valores já vêm arredondados e
acompanhados de textos prontos (p-value formatado, raridade "cerca de 1 em N"),
para que o LLM apenas redija.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

VERSAO_CONTRATO = "1.0"

NivelEscopo = Literal["brasil", "uf", "municipio", "zona"]


class Escopo(BaseModel):
    nivel: NivelEscopo = "brasil"
    sg_uf: str | None = None
    cd_municipio: int | None = None
    nr_zona: int | None = None
    descricao: str = "Brasil"


class Execucao(BaseModel):
    id: str
    fonte: Literal["tse", "sintetico"]
    ano: int
    iniciada_em: datetime
    concluida_em: datetime
    versao_software: str
    parametros: dict[str, Any]
    sha256_arquivos: dict[str, str] = Field(default_factory=dict)


class SecaoRef(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str | None = None
    nr_zona: int
    nr_secao: int


class AnomaliaDigitos(BaseModel):
    """Teste do último dígito (o único teste de dígitos que gera anomalia)."""

    nivel: Literal["municipio", "uf"]
    sg_uf: str
    cd_municipio: int | None
    nm_municipio: str | None
    nr_turno: int
    nr_votavel: int
    nm_votavel: str
    teste: str
    n_secoes_com_voto: int
    digito_mais_desviante: int
    pct_observado_digito: float = Field(description="% das observações com esse dígito")
    pct_esperado_digito: float
    mad: float
    mad_esperado_acaso: float
    p_value: float
    q_value: float
    p_value_texto: str
    raridade: str
    explicacoes_benignas: list[str]


class AnomaliaRepeticao(BaseModel):
    id: str
    nr_turno: int
    nr_votavel: int
    nm_votavel: str
    sg_uf: str
    nr_zona: int
    municipio_principal: str | None
    qt_votos_repetido: int
    secoes_com_esse_valor: int
    secoes_na_zona: int
    esperado_modelo_zona: float
    esperado_valores_vizinhos: float
    esperado_padrao_brasil: float
    z_modelo_zona: float
    z_padrao_brasil: float
    densidade_pct: float = Field(description="% das seções da zona com esse valor exato")
    p_value: float
    q_value: float
    p_value_texto: str
    raridade: str
    secoes: list[SecaoRef]
    explicacoes_benignas: list[str]


class AnomaliaDelta(BaseModel):
    secao: SecaoRef
    tipo: Literal["delta_extremo", "salto_zero", "salto_zero_candidato"]
    metrica: str
    metrica_descricao: str
    valor_1turno: float
    valor_2turno: float
    unidade: Literal["%", "votos", "eleitores"]
    variacao: float
    grupo_referencia: str | None
    secoes_no_grupo: int | None
    variacao_mediana_grupo: float | None
    desvios_robustos: float | None = Field(description="z robusto (mediana/MAD)")
    p_value: float | None
    q_value: float | None
    p_value_texto: str | None
    raridade: str | None
    aptos_divergentes: bool
    explicacoes_benignas: list[str]


class ResumoModulo(BaseModel):
    testes_gravados: int
    anomalias: int
    exibidas: int


class Resumo(BaseModel):
    secoes_no_escopo: int
    digitos: ResumoModulo
    repeticoes: ResumoModulo
    deltas: ResumoModulo
    secoes_provavel_agregacao: int


class RelatorioAnomalias(BaseModel):
    versao_contrato: str = VERSAO_CONTRATO
    gerado_em: datetime
    execucao: Execucao
    escopo: Escopo
    resumo: Resumo
    digitos: list[AnomaliaDigitos]
    repeticoes: list[AnomaliaRepeticao]
    deltas: list[AnomaliaDelta]
    ressalvas: list[str]
    metodologia: dict[str, str]
