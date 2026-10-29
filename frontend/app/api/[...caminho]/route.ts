/**
 * Proxy same-origin para a API FastAPI. O navegador chama /api/<rota> e o
 * servidor Next repassa para API_URL, sem depender de CORS ou da porta.
 */
import { type NextRequest } from "next/server";

const API =
  process.env.API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000";
const PERMITIDAS =
  /^(meta|health|filtros|benford|repeticoes|repeticoes-nacionais|deltas|agregacoes|secoes|mapa|relatorio|laudos|jobs|geo|votos|comparativo|urnas|verificacoes|zonas)(\/|$)/;

async function repassar(
  req: NextRequest,
  caminho: string[],
): Promise<Response> {
  const rota = caminho.map(encodeURIComponent).join("/");
  if (!PERMITIDAS.test(rota)) {
    return Response.json(
      { detail: "Rota não permitida pelo proxy." },
      { status: 404 },
    );
  }
  const destino = `${API.replace(/\/$/, "")}/${rota}${req.nextUrl.search}`;
  try {
    const resp = await fetch(destino, {
      method: req.method,
      headers: {
        "content-type": req.headers.get("content-type") ?? "application/json",
      },
      body: req.method === "GET" ? undefined : await req.text(),
      cache: "no-store",
    });
    const headers: Record<string, string> = {
      "content-type": resp.headers.get("content-type") ?? "application/json",
    };
    const anexo = resp.headers.get("content-disposition");
    if (anexo) headers["content-disposition"] = anexo; // CSV do comparativo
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
