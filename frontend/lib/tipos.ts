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
}

export interface Candidato {
  nr_turno: number;
  nr_votavel: number;
  nm_votavel: string;
  tipo: "candidato" | "branco" | "nulo";
  qt_votos_total: number;
  share_validos: number | null;
  finalista: boolean;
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
