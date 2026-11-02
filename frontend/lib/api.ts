/**
 * Cliente da API FastAPI.
 *
 * No servidor Next, as chamadas vão direto para `API_URL` (lida em tempo de
 * execução). No navegador, passam pelo proxy same-origin `/api/...`
 * (app/api/[...caminho]/route.ts), o que dispensa CORS.
 */
import type {
  BenfordItem,
  BiometriaSecao,
  Checagem,
  Candidato,
  ComparativoSecao,
  ComparativoTurnos,
  ContagemRegiao,
  DeltaItem,
  Agregacao,
  FichaSecao,
  Laudo,
  LaudoResumo,
  MalhaGeo,
  Meta,
  MetricaDelta,
  Municipio,
  Pagina,
  RepeticaoDetalhe,
  RepeticaoItem,
  RepeticaoNacionalItem,
  ResumoComparativo,
  SecaoComValor,
  UF,
  UrnasResumo,
  ResumoVerificacao,
  VerificacaoAlarme,
  VariacaoFinalistas,
  VotosRegiao,
  ZonaItem,
  ZonasResumo,
  FichaZona,
  GrupoTotalZonas,
  MunicipioPopulacao,
  ResumoPopulacao,
} from "./tipos";

export const API_URL =
  process.env.API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000";

export type Params = Record<
  string,
  string | number | boolean | undefined | null
>;

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function buildUrl(
  path: string,
  params?: Params,
  base: string = API_URL,
): string {
  const url = new URL(
    path.replace(/^\//, ""),
    base.endsWith("/") ? base : `${base}/`,
  );
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  }
  return url.toString();
}

function baseAtual(): string {
  return typeof window === "undefined"
    ? API_URL
    : `${window.location.origin}/api/`;
}

async function lerErro(resp: Response): Promise<string> {
  try {
    const corpo = (await resp.json()) as { detail?: unknown };
    if (typeof corpo.detail === "string") return corpo.detail;
    if (Array.isArray(corpo.detail)) return "Parâmetros inválidos.";
  } catch {
    /* corpo não é JSON */
  }
  return `A API respondeu ${resp.status}.`;
}

/** Sem resposta da API em 30 s, a página mostra erro em vez de esperar para sempre. */
const TEMPO_MAX_MS = 30_000;

export async function apiGet<T>(path: string, params?: Params): Promise<T> {
  const resp = await fetch(buildUrl(path, params, baseAtual()), {
    cache: "no-store",
    signal: AbortSignal.timeout(TEMPO_MAX_MS),
  });
  if (!resp.ok) throw new ApiError(resp.status, await lerErro(resp));
  return (await resp.json()) as T;
}

export async function apiPost<T>(path: string, corpo: unknown): Promise<T> {
  const resp = await fetch(buildUrl(path, undefined, baseAtual()), {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(corpo),
    cache: "no-store",
  });
  if (!resp.ok) throw new ApiError(resp.status, await lerErro(resp));
  return (await resp.json()) as T;
}

/** Resultado que não derruba a página: erro vira mensagem exibível. */
export type Resultado<T> =
  { ok: true; dados: T } | { ok: false; erro: string; status: number };

/** Mensagem para quem usa o dashboard; o detalhe técnico fica na API e no log. */
export const MSG_INDISPONIVEL =
  "Não foi possível carregar os dados agora. Tente novamente em instantes.";

/**
 * Mensagem exibível de um erro da API. Erros de servidor (5xx) e de dados
 * ainda não processados (409) trazem detalhes de operação (comandos, chaves)
 * que não interessam ao usuário final: viram uma mensagem genérica.
 */
export function mensagemUsuario(status: number, detalhe: string): string {
  return status === 0 || status === 409 || status >= 500
    ? MSG_INDISPONIVEL
    : detalhe;
}

export async function tentar<T>(p: Promise<T>): Promise<Resultado<T>> {
  try {
    return { ok: true, dados: await p };
  } catch (e) {
    if (e instanceof ApiError) {
      if (e.status >= 500 || e.status === 409)
        console.error(`API ${e.status}: ${e.message}`);
      return {
        ok: false,
        erro: mensagemUsuario(e.status, e.message),
        status: e.status,
      };
    }
    console.error("API inacessível", e);
    return { ok: false, erro: MSG_INDISPONIVEL, status: 0 };
  }
}

export const api = {
  meta: () => apiGet<Meta>("meta"),
  candidatos: (turno?: number) =>
    apiGet<Candidato[]>("filtros/candidatos", { turno }),
  ufs: () => apiGet<UF[]>("filtros/ufs"),
  municipios: (uf?: string) =>
    apiGet<Municipio[]>("filtros/municipios", { uf }),
  benford: (p: Params) => apiGet<Pagina<BenfordItem>>("benford", p),
  repeticoes: (p: Params) => apiGet<Pagina<RepeticaoItem>>("repeticoes", p),
  repeticao: (id: string) =>
    apiGet<RepeticaoDetalhe>(`repeticoes/${encodeURIComponent(id)}`),
  deltas: (p: Params) => apiGet<Pagina<DeltaItem>>("deltas", p),
  metricas: () => apiGet<MetricaDelta[]>("deltas/metricas"),
  agregacoes: (p: Params) => apiGet<Pagina<Agregacao>>("agregacoes", p),
  secao: (uf: string, mun: number, zona: number, secao: number) =>
    apiGet<FichaSecao>(
      `secoes/${encodeURIComponent(uf)}/${mun}/${zona}/${secao}`,
    ),
  mapaUfs: () => apiGet<ContagemRegiao[]>("mapa/ufs"),
  mapaMunicipios: (uf?: string) =>
    apiGet<ContagemRegiao[]>("mapa/municipios", { uf }),
  geoUfs: () => apiGet<MalhaGeo>("geo/ufs"),
  geoMunicipios: (uf: string) => apiGet<MalhaGeo>("geo/municipios", { uf }),
  laudos: () => apiGet<LaudoResumo[]>("laudos"),
  laudo: (id: string) => apiGet<Laudo>(`laudos/${encodeURIComponent(id)}`),
  votosRegioes: (uf?: string) => apiGet<VotosRegiao[]>("votos/regioes", { uf }),
  populacaoResumo: () => apiGet<ResumoPopulacao>("populacao/resumo"),
  populacaoMunicipios: (uf?: string) =>
    apiGet<MunicipioPopulacao[]>("populacao/municipios", { uf }),
  urnasResumo: () => apiGet<UrnasResumo>("urnas/resumo"),
  zonasResumo: () => apiGet<ZonasResumo>("zonas/resumo"),
  zonas: (p: Params) => apiGet<Pagina<ZonaItem>>("zonas", p),
  zona: (uf: string, zona: number) =>
    apiGet<FichaZona>(`zonas/${encodeURIComponent(uf)}/${zona}`),
  zonasTotaisGrupos: (p: Params) =>
    apiGet<Pagina<GrupoTotalZonas>>("zonas/totais/grupos", p),
  verificacoes: (p: Params) =>
    apiGet<Pagina<VerificacaoAlarme>>("verificacoes", p),
  verificacoesResumo: () =>
    apiGet<{ modulo: string; resumo: ResumoVerificacao; alarmes: number }[]>(
      "verificacoes/resumo",
    ),
  verificacoesSecao: (uf: string, mun: number, zona: number, secao: number) =>
    apiGet<{ resumo: ResumoVerificacao; checagens: Checagem[] }>(
      `verificacoes/secao/${encodeURIComponent(uf)}/${mun}/${zona}/${secao}`,
    ),
  biometriaSecoes: (p: Params) =>
    apiGet<Pagina<BiometriaSecao>>("urnas/biometria/secoes", p),
  variacaoFinalistas: (uf?: string) =>
    apiGet<VariacaoFinalistas>("votos/variacao-finalistas", { uf }),
  comparativoSecoes: (p: Params) =>
    apiGet<Pagina<ComparativoSecao>>("comparativo/secoes", p),
  comparativoResumo: (p: Params) =>
    apiGet<ResumoComparativo>("comparativo/resumo", p),
  origemVotos: (p: Params) =>
    apiGet<ComparativoTurnos>("comparativo/origem-votos", p),
  nacionais: (p: Params) =>
    apiGet<Pagina<RepeticaoNacionalItem>>("repeticoes-nacionais", p),
  histogramaNacional: (turno: number, candidato: number) =>
    apiGet<RepeticaoNacionalItem[]>("repeticoes-nacionais/histograma", {
      turno,
      candidato,
    }),
  secoesComValor: (p: Params) =>
    apiGet<Pagina<SecaoComValor>>("repeticoes-nacionais/secoes", p),
};
