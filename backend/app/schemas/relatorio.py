"""Contrato `RelatorioAnomalias`: a única entrada aceita pelo módulo de laudo (T12).

Todos os números são calculados pelo back-end. Valores já vêm arredondados e
acompanhados de textos prontos (p-value formatado, raridade "cerca de 1 em N"),
para que o LLM apenas redija.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

VERSAO_CONTRATO = "1.5"

NivelEscopo = Literal["brasil", "uf", "municipio", "zona"]


class Escopo(BaseModel):
    nivel: NivelEscopo = "brasil"
    # Validada aqui: filtro_escopo interpola a UF no SQL.
    sg_uf: str | None = Field(None, pattern="^[A-Z]{2}$")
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


class RepeticaoNacional(BaseModel):
    nr_turno: int
    nr_votavel: int
    nm_votavel: str
    sg_partido: str | None
    qt_votos_repetido: int
    secoes_com_esse_valor: int
    esperado_pela_vizinhanca: float = Field(
        description="seções esperadas pelos valores vizinhos (v±1..6) no Brasil"
    )
    excesso_secoes: float
    desvios: float = Field(description="(observado − esperado) / desvio")
    p_value: float
    q_value: float
    p_value_texto: str
    raridade: str
    n_ufs: int | None
    n_municipios: int | None
    n_zonas: int | None
    zona_mais_frequente: str | None
    secoes_na_zona_mais_frequente: int | None
    explicacoes_benignas: list[str]


class RepeticoesNacionais(BaseModel):
    """Mesmo número de votos em seções de todo o Brasil (não depende do escopo)."""

    abrangencia: str = "Brasil, todas as seções instaladas, 1º e 2º turnos"
    testes: int
    anomalias: int
    alarmes: list[RepeticaoNacional]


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


class TotalTurnos(BaseModel):
    t1: int
    t2: int
    diferenca: int


class FonteVotos(BaseModel):
    fonte: Literal["outros_t1", "abstencoes", "brancos", "nulos", "aptos", "residuo"]
    descricao: str
    votos: int = Field(description="positivo = a fonte cedeu votos aos finalistas")


class TransferenciaEstimada(BaseModel):
    fonte: Literal["outros_t1", "comparecimento", "brancos", "nulos"]
    descricao: str
    votos_fonte: int = Field(
        description="votos líquidos da fonte nas seções da estimativa (negativo = a fonte "
        "encolheu e tirou votos)"
    )
    pct_para_candidato: float = Field(description="% estimado da fonte que foi ao candidato")
    ic95_inferior_pct: float
    ic95_superior_pct: float
    votos_estimados: int
    plausivel: bool = Field(description="estimativa entre 0% e 100% (com folga de 5 pontos)")
    pct_limitada_0_100: float = Field(description="estimativa com a taxa limitada a 0–100%")
    votos_estimados_limitada: int


class FinalistaComparativo(BaseModel):
    nr_votavel: int
    nm_votavel: str
    sg_partido: str | None
    votos_t1: int
    votos_t2: int
    ganho_votos: int
    r2_modelo: float | None
    transferencias: list[TransferenciaEstimada]


class ComparativoTurnos(BaseModel):
    """1º x 2º turno no escopo: balanço exato e transferência estimada.

    Totais e balanço cobrem todas as seções do escopo (batem com os totais
    oficiais); a estimativa por candidato usa só as seções comparáveis."""

    secoes_no_escopo: int
    secoes_comparaveis: int
    aptos: TotalTurnos
    comparecimento: TotalTurnos
    abstencoes: TotalTurnos
    brancos: TotalTurnos
    nulos: TotalTurnos
    votos_demais_candidatos_t1: int
    ganho_conjunto_finalistas: int
    fontes: list[FonteVotos]
    finalistas: list[FinalistaComparativo]
    estimativa_disponivel: bool
    ressalvas: list[str]


class FaixaUrna(BaseModel):
    turno: int
    faixa_encerramento: str
    secoes: int
    comparecimento: int
    pct_por_finalista: dict[str, float] = Field(description="% dos válidos, por sigla")


class EfeitoUrna(BaseModel):
    indicador: str
    componente: Literal["diferenca_ja_no_1o_turno", "mudanca_do_1o_para_o_2o_turno"]
    comparacao_simples_pp: float
    comparacao_na_zona_pp: float | None
    ic95_inferior_pp: float | None
    ic95_superior_pp: float | None
    p_value_texto: str
    diferenca_detectavel: bool


class AssociacaoBiometria(BaseModel):
    finalista: str
    componente: Literal["nivel_no_2o_turno", "mudanca_do_1o_para_o_2o_turno"]
    pp_de_fatia_por_10pp_de_taxa: float | None
    ic95_inferior: float | None
    ic95_superior: float | None
    p_value_texto: str
    correlacao_simples: float | None


class UrnasRelatorio(BaseModel):
    """Boletim de Urna: horário de encerramento, biometria, seções extremas e
    agregação oficial. Vale para o Brasil inteiro, qualquer que seja o escopo."""

    abrangencia: str = "Brasil (seções do exterior fora da análise de horário)"
    contexto: str
    criterio_tardia: str
    secoes_tardias_2o_turno: int
    faixas: list[FaixaUrna]
    efeitos: list[EfeitoUrna]
    biometria_total_1o_turno: int
    biometria_pct_1o_turno: float
    biometria_total_2o_turno: int
    biometria_pct_2o_turno: float
    biometria_definicao: str
    biometria_secoes_fora_do_padrao: int
    biometria_associacao: list[AssociacaoBiometria]
    extremos: list[dict[str, Any]]
    secoes_agregadas_2o_turno: int
    ressalvas: list[str]


class Checagem(BaseModel):
    titulo: str
    status: Literal["confere", "explica", "atencao", "manual"]
    detalhe: str


class VerificacaoAlarme(BaseModel):
    """Checagens automáticas feitas num alarme com os dados do sistema."""

    modulo: str
    local: str
    resumo: Literal["atencao", "possivel_explicacao", "sem_explicacao_nos_dados"]
    checagens: list[Checagem]


class ValorRepetido(BaseModel):
    votos: list[int] = Field(description="Votos do candidato, ou dos dois finalistas")
    secoes: int


class AchadoZona(BaseModel):
    turno: int
    criterio: str = Field(description="'empates de <candidato>' ou 'resultado idêntico'")
    pares_observados: int
    pares_esperados: float
    p_value_texto: str
    q_value: float
    raridade: str
    alarme: bool
    valores_mais_repetidos: list[ValorRepetido]


class ZonaPrioritaria(BaseModel):
    prioridade: int
    local: str
    sg_uf: str
    nr_zona: int
    secoes: int
    com_alarme: bool
    alarmes_repeticao_por_valor: int
    secoes_com_alarme_de_variacao: int
    secoes_com_alarme_de_biometria: int
    secoes_com_alarme: int = Field(description="Variação ou biometria, sem repetir seção")
    secoes_com_alarme_esperadas_pelo_tamanho: float = Field(
        description="Esperado só para `secoes_com_alarme`; não se aplica às repetições"
    )
    concentracao_de_alarmes: bool
    achados: list[AchadoZona]


class TesteZonas(BaseModel):
    criterio: str
    zonas_testadas: int
    pares_observados: int
    pares_esperados: float
    alarmes: int


class TotalZonasIgual(BaseModel):
    turno: int
    candidato: str
    zonas: int
    pares_de_zonas_com_o_mesmo_total: int
    pares_esperados: float
    p_value_texto: str


class ZonaLimiar(BaseModel):
    """O teste de pares sem alarme com o menor q-value do escopo."""

    local: str
    sg_uf: str
    nr_zona: int
    achado: AchadoZona


class ZonasRelatorio(BaseModel):
    """Análise por zona (T36): a zona como unidade, antes da seção."""

    explicacao: str
    zonas_no_escopo: int
    zonas_com_alarme: int
    testes: list[TesteZonas]
    prioritarias: list[ZonaPrioritaria]
    mais_proxima_do_limiar: ZonaLimiar | None = None
    totais_iguais_brasil: list[TotalZonasIgual]


class RelatorioAnomalias(BaseModel):
    versao_contrato: str = VERSAO_CONTRATO
    gerado_em: datetime
    execucao: Execucao
    escopo: Escopo
    resumo: Resumo
    digitos: list[AnomaliaDigitos]
    repeticoes: list[AnomaliaRepeticao]
    deltas: list[AnomaliaDelta]
    repeticoes_nacionais: RepeticoesNacionais | None = None
    zonas: ZonasRelatorio | None = None
    urnas: UrnasRelatorio | None = None
    verificacoes: list[VerificacaoAlarme] | None = None
    integridade: str | None = None
    comparativo_turnos: ComparativoTurnos | None = None
    ressalvas: list[str]
    metodologia: dict[str, str]
