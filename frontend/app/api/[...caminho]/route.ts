/**
 * Proxy same-origin para a API FastAPI. O navegador chama /api/<rota> e o
 * servidor Next repassa para API_URL, sem depender de CORS ou da porta.
 */
import { type NextRequest } from "next/server";

import { criarLimitador, limiteDoAmbiente } from "@/lib/limite";

const API =
  process.env.API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000";
/** Rotas de leitura liberadas ao navegador (só GET). */
const PERMITIDAS =
  /^(meta|health|filtros|benford|repeticoes|repeticoes-nacionais|deltas|agregacoes|secoes|mapa|relatorio|laudos|geo|votos|comparativo|urnas|verificacoes|zonas|populacao)(\/|$)/;
/** Única rota de escrita: pedir um laudo (a API decide se está aberta ao público). */
const POST_PERMITIDO = "laudos";
const CORPO_MAX = 4 * 1024;

const limitar = criarLimitador();
const LIMITE = limiteDoAmbiente(process.env.PROXY_LIMITE_POR_MINUTO, 240);
const LIMITE_GLOBAL = limiteDoAmbiente(
  process.env.PROXY_LIMITE_GLOBAL_POR_MINUTO,
  0,
);
/**
 * Hosts aceitos num POST. Barra DNS rebinding: uma página de outro domínio
 * que aponte para este servidor chega com o Host dela. O padrão serve à
 * máquina local; a publicação define PROXY_HOSTS_PERMITIDOS (stack.yml).
 */
const HOSTS_POST = new Set(
  (process.env.PROXY_HOSTS_PERMITIDOS ?? "localhost,127.0.0.1,[::1]")
    .split(",")
    .map((h) => h.trim().toLowerCase())
    .filter(Boolean),
);

function semPorta(host: string): string {
  return host.toLowerCase().replace(/:\d+$/, "");
}

/**
 * Escrita só do próprio site: um POST de outra origem (CSRF a partir de uma
 * página qualquer aberta no navegador) é recusado, e o corpo precisa ser
 * declarado JSON (um pedido "simples" sem content-type não vira JSON aqui).
 */
function escritaRecusada(req: NextRequest): Response | null {
  const host = semPorta(req.headers.get("host") ?? req.nextUrl.host);
  if (!HOSTS_POST.has(host)) return recusar(403, "Origem não permitida.");
  const site = req.headers.get("sec-fetch-site");
  if (site !== null && site !== "same-origin" && site !== "none")
    return recusar(403, "Origem não permitida.");
  const origem = req.headers.get("origin");
  if (origem !== null) {
    let hostOrigem = "";
    try {
      hostOrigem = semPorta(new URL(origem).host);
    } catch {}
    if (hostOrigem !== host) return recusar(403, "Origem não permitida.");
  }
  const tipo = req.headers.get("content-type") ?? "";
  if (!/^application\/json\s*(;|$)/i.test(tipo))
    return recusar(415, "Envie o pedido como JSON.");
  return null;
}

/** Lê o corpo parando em `max + 1` bytes: nada maior entra na memória. */
async function lerLimitado(
  req: NextRequest,
  max: number,
): Promise<string | null> {
  const leitor = req.body?.getReader();
  if (!leitor) return "";
  const partes: Uint8Array[] = [];
  let total = 0;
  for (;;) {
    const { done, value } = await leitor.read();
    if (done) break;
    total += value.byteLength;
    if (total > max) {
      await leitor.cancel();
      return null;
    }
    partes.push(value);
  }
  const junto = new Uint8Array(total);
  let pos = 0;
  for (const p of partes) {
    junto.set(p, pos);
    pos += p.byteLength;
  }
  return new TextDecoder().decode(junto);
}

function recusar(status: number, detail: string): Response {
  return Response.json({ detail }, { status });
}

async function repassar(
  req: NextRequest,
  caminho: string[],
): Promise<Response> {
  if (caminho.some((p) => p === "." || p === ".." || p === ""))
    return recusar(404, "Rota não permitida.");
  const rota = caminho.map(encodeURIComponent).join("/");
  const leitura = req.method === "GET" || req.method === "HEAD";
  if (leitura ? !PERMITIDAS.test(rota) : rota !== POST_PERMITIDO)
    return recusar(404, "Rota não permitida.");
  if (!leitura) {
    const recusa = escritaRecusada(req);
    if (recusa) return recusa;
  }
  if (limitar(req.headers, "api", LIMITE, LIMITE_GLOBAL))
    return recusar(429, "Muitos pedidos seguidos. Aguarde um minuto.");
  let corpo: string | undefined;
  if (!leitura) {
    const tamanho = Number(req.headers.get("content-length") ?? 0);
    if (tamanho > CORPO_MAX) return recusar(413, "Pedido grande demais.");
    const lido = await lerLimitado(req, CORPO_MAX);
    if (lido === null) return recusar(413, "Pedido grande demais.");
    corpo = lido;
  }
  const destino = `${API.replace(/\/$/, "")}/${rota}${req.nextUrl.search}`;
  try {
    const resp = await fetch(destino, {
      method: req.method,
      headers: leitura
        ? {}
        : { "content-type": req.headers.get("content-type") ?? "" },
      body: corpo,
      cache: "no-store",
    });
    const headers: Record<string, string> = {
      "content-type": resp.headers.get("content-type") ?? "application/json",
    };
    const anexo = resp.headers.get("content-disposition");
    if (anexo) headers["content-disposition"] = anexo; // CSV do comparativo
    const cache = resp.headers.get("cache-control");
    if (cache) headers["cache-control"] = cache;
    return new Response(resp.body, { status: resp.status, headers });
  } catch {
    return Response.json(
      {
        detail:
          "Serviço temporariamente indisponível. Tente novamente em instantes.",
      },
      { status: 502 },
    );
  }
}

type Ctx = { params: Promise<{ caminho: string[] }> };

export async function GET(req: NextRequest, ctx: Ctx) {
  return repassar(req, (await ctx.params).caminho);
}

export async function POST(req: NextRequest, ctx: Ctx) {
  return repassar(req, (await ctx.params).caminho);
}
