/**
 * Tipos espelhados dos schemas Pydantic do back-end
 * (backend/app/schemas/api.py, meta.py, relatorio.py e routers/laudos.py, jobs.py).
 */

export interface Pagina<T> {
  itens: T[];
  total: number;
  proximo_cursor: string | null;
}

export interface Health {
  status: string;
  versao: string;
}

export interface CargaInfo {
  tabela: string;
  fonte: string;
  arquivo_zip: string;
  sha256_zip: string;
  linhas_carregadas: number;
  carregado_em: string;
}

export interface ExecucaoInfo {
  id: string;
  fonte: string;
  concluida_em: string;
  parametros: Record<string, unknown>;
  anomalias: Record<string, number>;
  tempos_s: Record<string, number>;
}

export interface Meta {
  versao: string;
  ambiente: string;
  banco_disponivel: boolean;
  fonte_dados: "tse" | "sintetico" | null;
  ano: number;
  secoes: number | null;
  cargas: CargaInfo[];
  ultima_execucao: ExecucaoInfo | null;
  reconciliacao: Record<string, number>;
  ressalva: string;
  geracao_laudo_aberta: boolean;
}

export interface Candidato {
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string;
  tipo: "candidato" | "branco" | "nulo";
  qt_votos_total: number;
  share_validos: number | null;
  finalista: boolean;
  nm_urna?: string | null;
  nr_partido?: number | null;
  sg_partido?: string | null;
  nm_partido?: string | null;
  ds_coligacao?: string | null;
}

export interface UF {
  sg_uf: string;
  n_municipios: number;
  n_zonas: number;
  n_secoes: number;
}

export interface Municipio {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string | null;
  n_zonas: number;
  n_secoes: number;
}

export type Teste = "1bl" | "2bl" | "ultimo_digito";

export interface BenfordItem {
  nivel: "municipio" | "uf";
  nr_turno: number;
  sg_uf: string;
  cd_municipio: number | null;
  nm_municipio: string | null;
  nr_votavel: number;
  nm_votavel: string | null;
  teste: Teste;
  digitos: number[];
  contagens: number[];
  freq_obs: number[];
  freq_esp: number[];
  n_obs: number;
  chi2: number | null;
  p_value: number | null;
  q_value: number | null;
  mad: number;
  mad_acaso: number;
  classificacao_mad: string;
  digito_maior_desvio: number;
  desvio_maior: number;
  media_digito: number | null;
  z_media: number | null;
  aplicabilidade:
    "adequada" | "limitada" | "informativa" | "amostra_insuficiente";
  anomalia: boolean;
}

export interface RepeticaoItem {
  id: string;
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string;
  sg_uf: string;
  nr_zona: number;
  cd_municipio_principal: number | null;
  nm_municipio_principal: string | null;
  n_municipios_zona: number | null;
  qt_votos: number;
  obs: number;
  n_secoes_zona: number;
  share_zona: number;
  esperado_local: number;
  z_local: number | null;
  q_local: number;
  esperado_vizinhanca: number;
  z_vizinhanca: number | null;
  q_vizinhanca: number;
  esperado_brasil: number;
  z_brasil: number | null;
  k_brasil: number;
  densidade: number;
  p_combinado: number;
  anomalia: boolean;
}

export interface SecaoComVotos {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string | null;
  nr_zona: number;
  nr_secao: number;
  nr_local_votacao: number | null;
  nm_local_votacao: string | null;
  qt_votos: number;
  qt_validos: number;
  qt_aptos: number | null;
}

export interface RepeticaoDetalhe extends RepeticaoItem {
  secoes: SecaoComVotos[];
}

export type TipoDelta = "delta_extremo" | "salto_zero" | "salto_zero_candidato";

export interface DeltaItem {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string | null;
  nr_zona: number;
  nr_secao: number;
  metrica: string;
  tipo: TipoDelta;
  valor_t1: number | null;
  valor_t2: number | null;
  delta: number | null;
  grupo_referencia: string | null;
  n_grupo: number | null;
  mediana_grupo: number | null;
  mad_grupo: number | null;
  z_robusto: number | null;
  z_classico: number | null;
  p_value: number | null;
  q_value: number | null;
  situacao_reconciliacao: string;
  flag_aptos_divergentes: boolean;
  anomalia: boolean;
  contagem_t1?: number | null;
  contagem_t2?: number | null;
  rotulo_contagem?: string | null;
  base_t1?: number | null;
  base_t2?: number | null;
  rotulo_base?: string | null;
}

export interface MetricaDelta {
  metrica: string;
  descricao: string;
  unidade: "%" | "votos" | "eleitores";
  n_anomalias: number;
  graus_liberdade_nulo: number | null;
  escala_nulo: number | null;
}

export interface Agregacao {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string | null;
  nr_zona: number;
  nr_secao: number;
  nr_local_votacao: number | null;
  situacao_reconciliacao: string;
  qt_aptos_t1: number | null;
  qt_aptos_t2: number | null;
  qt_comparecimento_t1: number | null;
  qt_comparecimento_t2: number | null;
}

export interface SecaoTurno {
  nr_turno: number;
  qt_aptos: number | null;
  qt_comparecimento: number;
  qt_abstencoes: number | null;
  qt_validos: number;
  qt_brancos: number;
  qt_nulos: number;
  taxa_abstencao: number | null;
  taxa_brancos_nulos: number | null;
  st_secao_instalada: string | null;
  ds_origem_voto: string | null;
  ds_modelo_urna: string | null;
  dt_recebimento_bu: string | null;
}

export interface VotoSecao {
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string;
  tipo: string;
  qt_votos: number;
}

export interface FichaSecao {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string | null;
  nr_zona: number;
  nr_secao: number;
  nr_local_votacao: number | null;
  nm_local_votacao: string | null;
  situacao_reconciliacao: string;
  exterior: boolean;
  turnos: SecaoTurno[];
  votos: VotoSecao[];
  deltas: DeltaItem[];
  repeticoes: RepeticaoItem[];
}

export interface ContagemRegiao {
  sg_uf: string;
  cd_municipio: number | null;
  nm_municipio: string | null;
  n_secoes: number;
  anomalias_digitos: number;
  anomalias_repeticoes: number;
  anomalias_deltas: number;
  secoes_com_anomalia_delta: number;
  max_z_delta: number | null;
  total_anomalias: number;
}

export interface Grounding {
  aprovado: boolean;
  numeros_verificados: number;
  numeros_sem_lastro: string[];
  frases_conclusivas: string[];
}

export interface Escopo {
  nivel: "brasil" | "uf" | "municipio" | "zona";
  sg_uf: string | null;
  cd_municipio: number | null;
  nr_zona: number | null;
  descricao?: string;
}

export interface LaudoResumo {
  id: string;
  status: "gerando" | "concluido" | "erro";
  criado_em: string;
  concluido_em: string | null;
  escopo: Escopo;
  escopo_descricao: string;
  execucao_id: string;
  fonte: string;
  modelo: string;
  esforco: string;
  grounding: Grounding | null;
  tentativas: number | null;
  tokens_entrada: number | null;
  tokens_saida: number | null;
  erro: string | null;
}

export interface Laudo extends LaudoResumo {
  texto: string | null;
  json_entrada: Record<string, unknown> & { ressalvas: string[] };
}

export interface FeicaoGeo {
  type: "Feature";
  properties: {
    cd_ibge: string;
    nm: string | null;
    sg_uf: string | null;
    cd_municipio_tse?: number | null;
  };
  geometry: GeoJSON.Geometry;
}

export interface MalhaGeo {
  type: "FeatureCollection";
  features: FeicaoGeo[];
  correspondencia?: {
    municipios_ibge: number;
    municipios_tse: number;
    casados: number;
    tse_sem_par: string[];
  };
}

// ------------------------------------------------- votos e comparativo (T26)
export interface VotoCandidatoRegiao {
  nr_votavel: number;
  votos_t1: number | null;
  votos_t2: number | null;
  share_t1: number | null;
  share_t2: number | null;
  delta_votos: number | null;
  delta_share: number | null;
}

export interface VotosRegiao {
  sg_uf: string;
  cd_municipio: number | null;
  nm_municipio: string | null;
  n_secoes: number;
  validos_t1: number | null;
  validos_t2: number | null;
  vencedor_t1: number | null;
  vencedor_t2: number | null;
  margem_t1: number | null;
  margem_t2: number | null;
  candidatos: VotoCandidatoRegiao[];
}

export interface VotoCandidatoSecao {
  nr_votavel: number;
  finalista: boolean;
  votos_t1: number | null;
  votos_t2: number | null;
  delta: number | null;
  delta_comparaveis?: number | null;
}

export interface ComparativoSecao {
  sg_uf: string;
  cd_municipio: number;
  nr_zona: number;
  nr_secao: number;
  nm_municipio: string | null;
  nr_local_votacao: number | null;
  situacao_reconciliacao: string;
  qt_aptos_t1: number | null;
  qt_aptos_t2: number | null;
  delta_aptos: number | null;
  qt_comparecimento_t1: number | null;
  qt_comparecimento_t2: number | null;
  delta_comparecimento: number | null;
  qt_abstencoes_t1: number | null;
  qt_abstencoes_t2: number | null;
  delta_abstencoes: number | null;
  qt_validos_t1: number | null;
  qt_validos_t2: number | null;
  delta_validos: number | null;
  qt_brancos_t1: number | null;
  qt_brancos_t2: number | null;
  delta_brancos: number | null;
  qt_nulos_t1: number | null;
  qt_nulos_t2: number | null;
  delta_nulos: number | null;
  votos_outros_t1: number | null;
  ganho_finalistas: number | null;
  fonte_outros_t1: number | null;
  fonte_abstencoes: number | null;
  fonte_brancos: number | null;
  fonte_nulos: number | null;
  fonte_aptos: number | null;
  residuo_balanco: number | null;
  candidatos: VotoCandidatoSecao[];
}

export interface TotaisTurnos {
  t1: number | null;
  t2: number | null;
  delta: number | null;
  delta_comparaveis?: number | null;
}

export interface ResumoComparativo {
  n_secoes: number;
  n_secoes_comparaveis: number;
  aptos: TotaisTurnos;
  comparecimento: TotaisTurnos;
  abstencoes: TotaisTurnos;
  validos: TotaisTurnos;
  brancos: TotaisTurnos;
  nulos: TotaisTurnos;
  votos_outros_t1: number | null;
  candidatos: VotoCandidatoSecao[];
}

export interface TransferenciaEstimada {
  fonte: "outros_t1" | "comparecimento" | "brancos" | "nulos";
  descricao: string;
  votos_fonte: number;
  pct_para_candidato: number;
  ic95_inferior_pct: number;
  ic95_superior_pct: number;
  votos_estimados: number;
  plausivel: boolean;
  pct_limitada_0_100: number;
  votos_estimados_limitada: number;
}

export interface FinalistaComparativo {
  nr_votavel: number;
  nm_votavel: string;
  sg_partido: string | null;
  votos_t1: number;
  votos_t2: number;
  ganho_votos: number;
  r2_modelo: number | null;
  transferencias: TransferenciaEstimada[];
}

export interface FonteVotos {
  fonte: "outros_t1" | "abstencoes" | "brancos" | "nulos" | "aptos" | "residuo";
  descricao: string;
  votos: number;
}

export interface TotalTurnos {
  t1: number;
  t2: number;
  diferenca: number;
}

export interface ComparativoTurnos {
  secoes_no_escopo: number;
  secoes_comparaveis: number;
  aptos: TotalTurnos;
  comparecimento: TotalTurnos;
  abstencoes: TotalTurnos;
  brancos: TotalTurnos;
  nulos: TotalTurnos;
  votos_demais_candidatos_t1: number;
  ganho_conjunto_finalistas: number;
  fontes: FonteVotos[];
  finalistas: FinalistaComparativo[];
  estimativa_disponivel: boolean;
  ressalvas: string[];
}

export interface RepeticaoNacionalItem {
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string | null;
  sg_partido: string | null;
  qt_votos: number;
  secoes: number;
  esperado: number | null;
  excesso: number | null;
  z: number | null;
  p_value: number | null;
  q_value: number | null;
  testado: boolean;
  anomalia: boolean;
  n_ufs: number | null;
  n_municipios: number | null;
  n_zonas: number | null;
  zona_mais_frequente: string | null;
  secoes_na_zona_mais_frequente: number | null;
}

export interface SecaoComValor {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string | null;
  nr_zona: number;
  nr_secao: number;
  qt_votos: number;
}

export interface VariacaoFinalistaRegiao {
  nr_votavel: number;
  votos_t1: number | null;
  votos_t2: number | null;
  delta_votos: number | null;
  share_t1: number | null;
  share_t2: number | null;
  delta_share: number | null;
}

export interface RegiaoVariacao {
  sg_uf: string;
  cd_municipio: number | null;
  nm_municipio: string | null;
  finalistas: VariacaoFinalistaRegiao[];
  maior_ganho_votos: number | null;
}

export interface ResumoFinalista {
  nr_votavel: number;
  nm_votavel: string;
  sg_partido: string | null;
  votos_t1: number;
  votos_t2: number;
  delta_votos: number;
  share_t1: number | null;
  share_t2: number | null;
  delta_share: number | null;
  regioes_cresceu_votos: number;
  regioes_caiu_votos: number;
  regioes_cresceu_share: number;
  regioes_caiu_share: number;
  regioes_maior_ganho_votos: number;
  caiu_votos_em: string[];
  caiu_share_em: string[];
}

export interface VariacaoFinalistas {
  nivel: "uf" | "municipio";
  n_regioes: number;
  finalistas: ResumoFinalista[];
  regioes: RegiaoVariacao[];
}

// ------------------------------------------------------ Boletim de Urna (T33)
export interface FaixaEncerramento {
  nr_turno: number;
  abrangencia: "BR" | "ZZ";
  faixa_encerramento: string;
  ordem: number;
  n_secoes: number;
  aptos: number;
  comparecimento: number;
  validos: number;
  [votosOuShare: string]: number | string;
}

export interface EfeitoEncerramento {
  metrica: string;
  componente: "nivel_1t" | "mudanca_1t_2t";
  ingenuo: number | null;
  estimativa: number | null;
  ic_inf: number | null;
  ic_sup: number | null;
  p_value: number | null;
  n_tardias: number;
  n_grupos: number;
  n_secoes_tardias_total: number;
  tardia_min: number;
}

export interface BiometriaResumo {
  nr_turno: number;
  sg_uf: string | null;
  n_secoes: number;
  biom_sem_hab: number;
  comparecimento: number;
  taxa: number | null;
}

export interface BiometriaAssociacao {
  nr_votavel: number;
  componente: "nivel_2t" | "mudanca_1t_2t";
  pp_por_10pp: number | null;
  ic_inf: number | null;
  ic_sup: number | null;
  p_value: number | null;
  pearson: number | null;
  spearman: number | null;
  n_secoes: number;
  n_zonas: number;
}

export interface Extremos {
  nr_votavel: number;
  nm_votavel: string;
  sg_partido: string | null;
  sg_uf: string | null;
  secoes_90: number;
  secoes_100: number;
  ja_fortes_1t: number;
  saltaram: number;
  secoes: number;
}

export interface UrnasResumo {
  disponivel: boolean;
  finalistas?: {
    nr_votavel: number;
    nome: string;
    sg_partido: string | null;
  }[];
  faixas?: FaixaEncerramento[];
  efeito?: EfeitoEncerramento[];
  alarmes_variacao_tardias?: {
    tardia: boolean;
    secoes: number;
    secoes_com_alarme_de_variacao: number;
  }[];
  fuso?: { fuso_h: number; municipios: number }[];
  biometria_resumo?: BiometriaResumo[];
  biometria_associacao?: BiometriaAssociacao[];
  biometria_n_anomalias?: number;
  extremos?: Extremos[];
  agregacao?: {
    agregadas_1t: number;
    agregadas_2t: number;
    agregadas_ausentes_da_base: number;
    agregadas_com_situacao_especial: number;
    agregadas_vistas_como_normais: number;
  };
}

export interface BiometriaSecao {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string | null;
  nr_zona: number;
  nr_secao: number;
  qt_biom_sem_hab: number;
  qt_comparecimento_bu: number;
  taxa: number;
  taxa_t1: number | null;
  grupo: string;
  mediana_grupo: number;
  z: number;
  p_value: number;
  q_value: number;
}

// ------------------------------------------------ verificações automáticas (T34)
export type StatusChecagem = "confere" | "explica" | "atencao" | "manual";
export type ResumoVerificacao =
  "atencao" | "possivel_explicacao" | "sem_explicacao_nos_dados";

export interface Checagem {
  codigo: string;
  titulo: string;
  status: StatusChecagem;
  detalhe: string;
}

export interface VerificacaoAlarme {
  modulo: "variacao" | "salto_zero" | "biometria" | "repeticao" | "digitos";
  alarme_id: string;
  sg_uf: string;
  cd_municipio: number | null;
  nm_municipio: string | null;
  nr_zona: number | null;
  nr_secao: number | null;
  resumo: ResumoVerificacao;
  checagens: Checagem[];
}

// ---------------------------------------------------------------- zonas (T36)
export interface Finalista {
  nr_votavel: number;
  nome: string;
  sg_partido: string | null;
}

export interface TesteZonaResumo {
  criterio: "candidato" | "resultado";
  nr_votavel: number | null;
  testes: number;
  pares_obs: number;
  pares_esp: number;
  alarmes: number;
}

export interface TotalZonas {
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string;
  zonas: number;
  pares_obs: number;
  pares_esp: number;
  p_value: number;
}

export interface ZonasResumo {
  disponivel: boolean;
  finalistas?: Finalista[];
  contagens?: {
    zonas: number;
    zonas_com_alarme: number;
    zonas_empate: number;
    zonas_resultado: number;
    zonas_repeticao: number;
    zonas_concentracao: number;
    secoes: number;
  };
  testes?: TesteZonaResumo[];
  totais?: TotalZonas[];
}

export interface ZonaItem {
  prioridade: number;
  sg_uf: string;
  nr_zona: number;
  cd_municipio_principal: number;
  nm_municipio_principal: string;
  n_municipios: number;
  n_secoes: number;
  aptos: number | null;
  comparecimento_t1: number | null;
  comparecimento_t2: number | null;
  validos_t1: number | null;
  validos_t2: number | null;
  votos_a_t1: number | null;
  votos_a_t2: number | null;
  votos_b_t1: number | null;
  votos_b_t2: number | null;
  nr_votavel_a: number;
  nr_votavel_b: number;
  alarmes_empate: number;
  alarmes_resultado: number;
  alarmes_repeticao: number;
  alarmes_variacao: number;
  alarmes_biometria: number;
  secoes_com_alarme: number;
  verificacoes_atencao: number;
  alarmes_esperados: number;
  p_concentracao: number;
  q_concentracao: number;
  concentracao: boolean;
  alarmes_zona: number;
  menor_q: number;
}

export interface ValorRepetidoZona {
  votos: number[];
  secoes: number;
}

export interface TesteZona {
  nr_turno: number;
  criterio: "candidato" | "resultado";
  nr_votavel: number | null;
  nm_votavel: string | null;
  n_secoes: number;
  pares_obs: number;
  pares_esp: number;
  z: number;
  p_value: number;
  q_value: number;
  anomalia: boolean;
  valores: ValorRepetidoZona[];
}

export interface SecaoZona {
  cd_municipio: number;
  nm_municipio: string;
  nr_secao: number;
  nm_local_votacao: string | null;
  aptos_t1: number | null;
  aptos_t2: number | null;
  comparecimento_t1: number | null;
  comparecimento_t2: number | null;
  votos_a_t1: number | null;
  votos_a_t2: number | null;
  votos_b_t1: number | null;
  votos_b_t2: number | null;
  iguais_a_t1: number | null;
  iguais_a_t2: number | null;
  iguais_b_t1: number | null;
  iguais_b_t2: number | null;
  iguais_resultado_t1: number | null;
  iguais_resultado_t2: number | null;
  alarme_variacao: boolean;
}

export interface RepeticaoDaZona {
  id: string;
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string;
  qt_votos: number;
  obs: number;
  p_combinado: number;
  anomalia: boolean;
}

export interface FichaZona {
  zona: ZonaItem;
  finalistas: Finalista[];
  testes: TesteZona[];
  repeticoes: RepeticaoDaZona[];
  secoes: SecaoZona[];
}

export interface GrupoTotalZonas {
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string;
  total: number;
  n_zonas: number;
  zonas: { sg_uf: string; nr_zona: number }[];
}

// ------------------------------------------------- eleitores e população (T41)
export type ClassePopulacao =
  "acima" | "proximo" | "parecido" | "abaixo" | "sem_populacao";

export interface MunicipioPopulacao {
  sg_uf: string;
  cd_municipio: number;
  nm_municipio: string;
  cd_ibge: string | null;
  pop_censo_2022: number | null;
  pop_estimada_2026: number | null;
  aptos_t2: number | null;
  votantes_t1: number | null;
  votantes_t2: number | null;
  validos_t2: number | null;
  razao_censo: number | null;
  razao_estimativa: number | null;
  razao_aptos: number | null;
  razao_max: number | null;
  classe: ClassePopulacao;
  finalistas: {
    nr_votavel: number;
    nome: string;
    sg_partido: string | null;
    votos: number;
    share: number | null;
  }[];
}

export interface UfPopulacao {
  sg_uf: string;
  municipios: number;
  acima: number;
  proximo: number;
  parecido: number;
  maior_razao: number | null;
  votantes_t2: number;
  pop_censo_2022: number | null;
  pop_estimada_2026: number | null;
}

export interface ResumoPopulacao {
  municipios: number;
  acima: number;
  proximo: number;
  parecido: number;
  sem_populacao: number;
  mediana_razao_censo: number | null;
  mediana_razao_estimativa: number | null;
  fonte: string | null;
  ufs: UfPopulacao[];
}
