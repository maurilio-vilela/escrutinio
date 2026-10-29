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

/**
 * Limite por visitante: `LIMITE` pedidos por `JANELA_MS`. A identidade só vem
 * de um cabeçalho quando um salto confiável o escreveu: CF-Connecting-IP com
 * PROXY_CONFIA_CLOUDFLARE=1 (stack.tunnel.yml); X-Forwarded-For com
 * PROXY_CONFIA_XFF=1, atrás de um proxy que o reescreve (o Next 16 preserva o
 * valor enviado pelo cliente). Sem isso não há como identificar o visitante:
 * vale só o teto global opcional PROXY_LIMITE_GLOBAL_POR_MINUTO, nunca um
 * balde escolhido pelo cliente.
 */
const JANELA_MS = 60_000;
const LIMITE = Number(process.env.PROXY_LIMITE_POR_MINUTO ?? 240);
const LIMITE_GLOBAL = Number(process.env.PROXY_LIMITE_GLOBAL_POR_MINUTO ?? 0);
const CONFIA_CF = process.env.PROXY_CONFIA_CLOUDFLARE === "1";
const CONFIA_XFF = process.env.PROXY_CONFIA_XFF === "1";
const CHAVES_MAX = 50_000;
const contagem = new Map<string, { inicio: number; n: number }>();

function visitante(req: NextRequest): string | null {
  if (CONFIA_CF) {
    const cf = req.headers.get("cf-connecting-ip")?.trim();
    if (cf) return `ip:${cf.slice(0, 64)}`;
  }
  if (CONFIA_XFF) {
    const xff = req.headers.get("x-forwarded-for")?.split(",").at(-1)?.trim();
    if (xff) return `ip:${xff.slice(0, 64)}`;
  }
  return null;
}

function excedeu(chave: string, limite: number): boolean {
  const agora = Date.now();
  const c = contagem.get(chave);
  if (!c || agora - c.inicio > JANELA_MS) {
    if (!c && contagem.size >= CHAVES_MAX) {
      // Mapa cheio: tira as janelas vencidas; se ainda estiver cheio, a
      // chave nova não entra (o mapa nunca cresce sem limite).
      for (const [k, v] of contagem)
        if (agora - v.inicio > JANELA_MS) contagem.delete(k);
      if (contagem.size >= CHAVES_MAX) return false;
    }
    contagem.set(chave, { inicio: agora, n: 1 });
    return false;
  }
  c.n += 1;
  return c.n > limite;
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
  const leitura = req.method === "GET";
  if (leitura ? !PERMITIDAS.test(rota) : rota !== POST_PERMITIDO)
    return recusar(404, "Rota não permitida.");
  const quem = visitante(req);
  const bloqueado =
    quem !== null
      ? excedeu(quem, LIMITE)
      : LIMITE_GLOBAL > 0 && excedeu("global", LIMITE_GLOBAL);
  if (bloqueado)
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
