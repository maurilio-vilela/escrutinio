"""Modelos de resposta das rotas de consulta (T14)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Pagina[T](BaseModel):
    itens: list[T]
    total: int
    proximo_cursor: str | None = None


# ---------------------------------------------------------------- filtros
class Candidato(BaseModel):
    nr_turno: int
    nr_votavel: int
    nm_votavel: str
    tipo: str
    qt_votos_total: int
    share_validos: float | None
    finalista: bool
    nm_urna: str | None = None
    nr_partido: int | None = None
    sg_partido: str | None = None
    nm_partido: str | None = None
    ds_coligacao: str | None = None


class UF(BaseModel):
    sg_uf: str
    n_municipios: int
    n_zonas: int
    n_secoes: int


class Municipio(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str | None
    n_zonas: int
    n_secoes: int


class Zona(BaseModel):
    sg_uf: str
    nr_zona: int
    municipio_principal: str | None
    n_municipios: int
    n_secoes: int


# ---------------------------------------------------------------- módulos
class BenfordItem(BaseModel):
    nivel: str
    nr_turno: int
    sg_uf: str
    cd_municipio: int | None
    nm_municipio: str | None
    nr_votavel: int
    nm_votavel: str | None
    teste: str
    digitos: list[int]
    contagens: list[int]
    freq_obs: list[float]
    freq_esp: list[float]
    n_obs: int
    chi2: float | None
    p_value: float | None
    q_value: float | None
    mad: float
    mad_acaso: float
    classificacao_mad: str
    digito_maior_desvio: int
    desvio_maior: float
    media_digito: float | None
    z_media: float | None
    aplicabilidade: str
    anomalia: bool


class RepeticaoItem(BaseModel):
    id: str
    nr_turno: int
    nr_votavel: int
    nm_votavel: str
    sg_uf: str
    nr_zona: int
    cd_municipio_principal: int | None
    nm_municipio_principal: str | None
    n_municipios_zona: int | None
    qt_votos: int
    obs: int
    n_secoes_zona: int
    share_zona: float
    esperado_local: float
    z_local: float | None
    q_local: float
    esperado_vizinhanca: float
    z_vizinhanca: float | None
    q_vizinhanca: float
    esperado_brasil: float
    z_brasil: float | None
    k_brasil: int
    densidade: float
    p_combinado: float
    anomalia: bool


class SecaoComVotos(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str | None
    nr_zona: int
    nr_secao: int
    nr_local_votacao: int | None
    nm_local_votacao: str | None
    qt_votos: int
    qt_validos: int
    qt_aptos: int | None


class RepeticaoDetalhe(RepeticaoItem):
    secoes: list[SecaoComVotos]


class DeltaItem(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str | None
    nr_zona: int
    nr_secao: int
    metrica: str
    tipo: str
    valor_t1: float | None
    valor_t2: float | None
    delta: float | None
    grupo_referencia: str | None
    n_grupo: int | None
    mediana_grupo: float | None
    mad_grupo: float | None
    z_robusto: float | None
    z_classico: float | None
    p_value: float | None
    q_value: float | None
    situacao_reconciliacao: str
    flag_aptos_divergentes: bool
    anomalia: bool
    # Contagens por trás da taxa (T29): numerador e base nos dois turnos.
    contagem_t1: int | None = None
    contagem_t2: int | None = None
    rotulo_contagem: str | None = None
    base_t1: int | None = None
    base_t2: int | None = None
    rotulo_base: str | None = None


class MetricaDelta(BaseModel):
    metrica: str
    descricao: str
    unidade: str
    n_anomalias: int
    graus_liberdade_nulo: float | None
    escala_nulo: float | None


class Agregacao(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str | None
    nr_zona: int
    nr_secao: int
    nr_local_votacao: int | None
    situacao_reconciliacao: str
    qt_aptos_t1: int | None
    qt_aptos_t2: int | None
    qt_comparecimento_t1: int | None
    qt_comparecimento_t2: int | None


# ------------------------------------------------------------------- seção
class SecaoTurno(BaseModel):
    nr_turno: int
    qt_aptos: int | None
    qt_comparecimento: int
    qt_abstencoes: int | None
    qt_validos: int
    qt_brancos: int
    qt_nulos: int
    taxa_abstencao: float | None
    taxa_brancos_nulos: float | None
    st_secao_instalada: str | None
    ds_origem_voto: str | None
    ds_modelo_urna: str | None
    dt_recebimento_bu: datetime | None


class VotoSecao(BaseModel):
    nr_turno: int
    nr_votavel: int
    nm_votavel: str
    tipo: str
    qt_votos: int


class FichaSecao(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str | None
    nr_zona: int
    nr_secao: int
    nr_local_votacao: int | None
    nm_local_votacao: str | None
    situacao_reconciliacao: str
    exterior: bool
    turnos: list[SecaoTurno]
    votos: list[VotoSecao]
    deltas: list[DeltaItem]
    repeticoes: list[RepeticaoItem]


# -------------------------------------------------------------------- mapa
class ContagemRegiao(BaseModel):
    sg_uf: str
    cd_municipio: int | None = None
    nm_municipio: str | None = None
    n_secoes: int
    anomalias_digitos: int
    anomalias_repeticoes: int
    anomalias_deltas: int
    secoes_com_anomalia_delta: int
    max_z_delta: float | None
    total_anomalias: int


# ------------------------------------------------- votos e comparativo (T26)
class VotoCandidatoRegiao(BaseModel):
    nr_votavel: int
    votos_t1: int | None
    votos_t2: int | None
    share_t1: float | None
    share_t2: float | None
    delta_votos: int | None
    delta_share: float | None


class VotosRegiao(BaseModel):
    sg_uf: str
    cd_municipio: int | None = None
    nm_municipio: str | None = None
    n_secoes: int
    validos_t1: int | None
    validos_t2: int | None
    vencedor_t1: int | None
    vencedor_t2: int | None
    margem_t1: float | None
    margem_t2: float | None
    candidatos: list[VotoCandidatoRegiao]


class VotoCandidatoSecao(BaseModel):
    nr_votavel: int
    finalista: bool
    votos_t1: int | None
    votos_t2: int | None
    delta: int | None
    delta_comparaveis: int | None = None


class ComparativoSecao(BaseModel):
    sg_uf: str
    cd_municipio: int
    nr_zona: int
    nr_secao: int
    nm_municipio: str | None
    nr_local_votacao: int | None
    situacao_reconciliacao: str
    qt_aptos_t1: int | None
    qt_aptos_t2: int | None
    delta_aptos: int | None
    qt_comparecimento_t1: int | None
    qt_comparecimento_t2: int | None
    delta_comparecimento: int | None
    qt_abstencoes_t1: int | None
    qt_abstencoes_t2: int | None
    delta_abstencoes: int | None
    qt_validos_t1: int | None
    qt_validos_t2: int | None
    delta_validos: int | None
    qt_brancos_t1: int | None
    qt_brancos_t2: int | None
    delta_brancos: int | None
    qt_nulos_t1: int | None
    qt_nulos_t2: int | None
    delta_nulos: int | None
    votos_outros_t1: int | None
    ganho_finalistas: int | None
    fonte_outros_t1: int | None
    fonte_abstencoes: int | None
    fonte_brancos: int | None
    fonte_nulos: int | None
    fonte_aptos: int | None
    residuo_balanco: int | None
    candidatos: list[VotoCandidatoSecao]


class TotaisTurnos(BaseModel):
    t1: int | None
    t2: int | None
    delta: int | None
    delta_comparaveis: int | None = None


class ResumoComparativo(BaseModel):
    n_secoes: int
    n_secoes_comparaveis: int
    aptos: TotaisTurnos
    comparecimento: TotaisTurnos
    abstencoes: TotaisTurnos
    validos: TotaisTurnos
    brancos: TotaisTurnos
    nulos: TotaisTurnos
    votos_outros_t1: int | None
    candidatos: list[VotoCandidatoSecao]


class RepeticaoNacionalItem(BaseModel):
    nr_turno: int
    nr_votavel: int
    nm_votavel: str | None
    sg_partido: str | None
    qt_votos: int
    secoes: int
    esperado: float | None
    excesso: float | None
    z: float | None
    p_value: float | None
    q_value: float | None
    testado: bool
    anomalia: bool
    n_ufs: int | None
    n_municipios: int | None
    n_zonas: int | None
    zona_mais_frequente: str | None
    secoes_na_zona_mais_frequente: int | None


class SecaoComValor(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str | None
    nr_zona: int
    nr_secao: int
    qt_votos: int


class VariacaoFinalistaRegiao(BaseModel):
    nr_votavel: int
    votos_t1: int | None
    votos_t2: int | None
    delta_votos: int | None
    share_t1: float | None
    share_t2: float | None
    delta_share: float | None


class RegiaoVariacao(BaseModel):
    sg_uf: str
    cd_municipio: int | None = None
    nm_municipio: str | None = None
    finalistas: list[VariacaoFinalistaRegiao]
    maior_ganho_votos: int | None


class ResumoFinalista(BaseModel):
    nr_votavel: int
    nm_votavel: str
    sg_partido: str | None
    votos_t1: int
    votos_t2: int
    delta_votos: int
    share_t1: float | None
    share_t2: float | None
    delta_share: float | None
    regioes_cresceu_votos: int
    regioes_caiu_votos: int
    regioes_cresceu_share: int
    regioes_caiu_share: int
    regioes_maior_ganho_votos: int
    caiu_votos_em: list[str]
    caiu_share_em: list[str]


class VariacaoFinalistas(BaseModel):
    nivel: str
    n_regioes: int
    finalistas: list[ResumoFinalista]
    regioes: list[RegiaoVariacao]


# ------------------------------------------------- eleitores e população (T41)
ClassePopulacao = Literal["acima", "proximo", "parecido", "abaixo", "sem_populacao"]


class FinalistaMunicipio(BaseModel):
    nr_votavel: int
    nome: str
    sg_partido: str | None
    votos: int
    share: float | None


class MunicipioPopulacao(BaseModel):
    sg_uf: str
    cd_municipio: int
    nm_municipio: str
    cd_ibge: str | None
    pop_censo_2022: int | None
    pop_estimada_2026: int | None
    aptos_t2: int | None
    votantes_t1: int | None
    votantes_t2: int | None
    validos_t2: int | None
    razao_censo: float | None
    razao_estimativa: float | None
    razao_aptos: float | None
    razao_max: float | None
    classe: ClassePopulacao
    finalistas: list[FinalistaMunicipio]


class UfPopulacao(BaseModel):
    sg_uf: str
    municipios: int
    acima: int
    proximo: int
    parecido: int
    maior_razao: float | None
    votantes_t2: int
    pop_censo_2022: int | None
    pop_estimada_2026: int | None


class ResumoPopulacao(BaseModel):
    municipios: int
    acima: int
    proximo: int
    parecido: int
    sem_populacao: int
    mediana_razao_censo: float | None
    mediana_razao_estimativa: float | None
    fonte: str | None
    ufs: list[UfPopulacao]
