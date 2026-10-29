/**
 * Proxy same-origin para a API FastAPI. O navegador chama /api/<rota> e o
 * servidor Next repassa para API_URL, sem depender de CORS ou da porta.
 */
import { type NextRequest } from "next/server";

const API =
  process.env.API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000";
/** Rotas de leitura liberadas ao navegador (só GET). */
const PERMITIDAS =
  /^(meta|health|filtros|benford|repeticoes|repeticoes-nacionais|deltas|agregacoes|secoes|mapa|relatorio|laudos|geo|votos|comparativo|urnas|verificacoes|zonas)(\/|$)/;
/** Única rota de escrita: pedir um laudo (a API decide se está aberta ao público). */
const POST_PERMITIDO = "laudos";
const CORPO_MAX = 4 * 1024;

/** Limite simples por visitante: `LIMITE` pedidos por `JANELA_MS`. */
const JANELA_MS = 60_000;
const LIMITE = Number(process.env.PROXY_LIMITE_POR_MINUTO ?? 240);
const contagem = new Map<string, { inicio: number; n: number }>();

function visitante(req: NextRequest): string {
  // Atrás da Cloudflare, o IP real vem em CF-Connecting-IP.
  return (
    req.headers.get("cf-connecting-ip") ??
    req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ??
    "local"
  );
}

function excedeu(ip: string): boolean {
  const agora = Date.now();
  if (contagem.size > 10_000) {
    for (const [k, v] of contagem)
      if (agora - v.inicio > JANELA_MS) contagem.delete(k);
  }
  const c = contagem.get(ip);
  if (!c || agora - c.inicio > JANELA_MS) {
    contagem.set(ip, { inicio: agora, n: 1 });
    return false;
  }
  c.n += 1;
  return c.n > LIMITE;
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
  const leitura = req.method === "GET";
  if (leitura ? !PERMITIDAS.test(rota) : rota !== POST_PERMITIDO)
    return recusar(404, "Rota não permitida.");
  if (excedeu(visitante(req)))
    return recusar(429, "Muitos pedidos seguidos. Aguarde um minuto.");
  let corpo: string | undefined;
  if (!leitura) {
    const tamanho = Number(req.headers.get("content-length") ?? 0);
    if (tamanho > CORPO_MAX) return recusar(413, "Pedido grande demais.");
    corpo = await req.text();
    if (corpo.length > CORPO_MAX) return recusar(413, "Pedido grande demais.");
  }
  const destino = `${API.replace(/\/$/, "")}/${rota}${req.nextUrl.search}`;
  try {
    const resp = await fetch(destino, {
      method: req.method,
      headers: {
        "content-type": req.headers.get("content-type") ?? "application/json",
      },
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
