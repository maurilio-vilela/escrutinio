import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

// Proxy do site: corpo limitado antes de ler e identidade do visitante só de
// cabeçalho escrito por salto confiável (achados da auditoria run-1).

const ctx = (caminho: string[]) => ({ params: Promise.resolve({ caminho }) });

async function carregar(env: Record<string, string> = {}) {
  vi.resetModules();
  for (const [k, v] of Object.entries(env)) vi.stubEnv(k, v);
  return import("./route");
}

function corpoEmPedacos(
  bytes: number,
  pedaco = 1024,
): ReadableStream<Uint8Array> {
  let enviados = 0;
  return new ReadableStream({
    pull(c) {
      if (enviados >= bytes) return c.close();
      enviados += pedaco;
      c.enqueue(new Uint8Array(pedaco).fill(97));
    },
  });
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ ok: true }, { status: 200 })),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("corpo do POST", () => {
  it("recusa corpo grande sem content-length lendo só até o limite", async () => {
    const { POST } = await carregar();
    const corpo = corpoEmPedacos(1024 * 1024);
    let lidos = 0;
    const contado = corpo.pipeThrough(
      new TransformStream<Uint8Array, Uint8Array>({
        transform(p, c) {
          lidos += p.byteLength;
          c.enqueue(p);
        },
      }),
    );
    const req = new NextRequest("http://localhost/api/laudos", {
      method: "POST",
      body: contado,
      headers: { "content-type": "application/json" },
      duplex: "half",
    });
    const r = await POST(req, ctx(["laudos"]));
    expect(r.status).toBe(413);
    expect(lidos).toBeLessThanOrEqual(8 * 1024);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("repassa corpo pequeno", async () => {
    const { POST } = await carregar();
    const req = new NextRequest("http://localhost/api/laudos", {
      method: "POST",
      body: JSON.stringify({ nivel: "brasil" }),
      headers: { "content-type": "application/json" },
    });
    expect((await POST(req, ctx(["laudos"]))).status).toBe(200);
  });
});

describe("escrita só do próprio site (auditoria run-2)", () => {
  const pedir = (url: string, cab: Record<string, string>) =>
    new NextRequest(url, {
      method: "POST",
      body: JSON.stringify({ nivel: "uf", uf: "RR" }),
      headers: cab,
    });

  it("recusa POST de outro site sem content-type (CSRF simples)", async () => {
    const { POST } = await carregar();
    const r = await POST(
      pedir("http://localhost:3000/api/laudos", {
        origin: "https://evil.example",
        "sec-fetch-site": "cross-site",
      }),
      ctx(["laudos"]),
    );
    expect(r.status).toBe(403);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("recusa POST sem content-type JSON mesmo do próprio site", async () => {
    const { POST } = await carregar();
    const r = await POST(
      pedir("http://localhost:3000/api/laudos", {
        "sec-fetch-site": "same-origin",
      }),
      ctx(["laudos"]),
    );
    expect(r.status).toBe(415);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("recusa Host desconhecido (DNS rebinding)", async () => {
    const { POST } = await carregar();
    const r = await POST(
      pedir("http://rebind.evil.example:3000/api/laudos", {
        "content-type": "application/json",
        "sec-fetch-site": "same-origin",
        origin: "http://rebind.evil.example:3000",
      }),
      ctx(["laudos"]),
    );
    expect(r.status).toBe(403);
  });

  it("aceita o domínio configurado", async () => {
    const { POST } = await carregar({
      PROXY_HOSTS_PERMITIDOS: "escrutiniobrasil.com.br",
    });
    const r = await POST(
      pedir("https://escrutiniobrasil.com.br/api/laudos", {
        "content-type": "application/json",
        "sec-fetch-site": "same-origin",
        origin: "https://escrutiniobrasil.com.br",
      }),
      ctx(["laudos"]),
    );
    expect(r.status).toBe(200);
  });
});

describe("limite por visitante", () => {
  const pedir = (
    GET: (r: NextRequest, c: ReturnType<typeof ctx>) => Promise<Response>,
    cab: Record<string, string>,
  ) =>
    GET(
      new NextRequest("http://site/api/health", { headers: cab }),
      ctx(["health"]),
    );

  it("sem salto confiável, cabeçalho forjado não derruba outro visitante", async () => {
    const { GET } = await carregar({ PROXY_LIMITE_POR_MINUTO: "5" });
    for (let i = 0; i < 10; i++)
      await pedir(GET, { "cf-connecting-ip": "192.0.2.10" });
    expect(
      (await pedir(GET, { "cf-connecting-ip": "192.0.2.10" })).status,
    ).toBe(200);
  });

  it("atrás da Cloudflare, limita pelo CF-Connecting-IP", async () => {
    const { GET } = await carregar({
      PROXY_LIMITE_POR_MINUTO: "5",
      PROXY_CONFIA_CLOUDFLARE: "1",
    });
    for (let i = 0; i < 5; i++)
      expect(
        (await pedir(GET, { "cf-connecting-ip": "192.0.2.20" })).status,
      ).toBe(200);
    expect(
      (await pedir(GET, { "cf-connecting-ip": "192.0.2.20" })).status,
    ).toBe(429);
    expect(
      (await pedir(GET, { "cf-connecting-ip": "192.0.2.21" })).status,
    ).toBe(200);
  });

  it("limite inválido no ambiente não desliga o teto", async () => {
    const { GET } = await carregar({
      PROXY_LIMITE_POR_MINUTO: "abc",
      PROXY_LIMITE_GLOBAL_POR_MINUTO: "3",
    });
    const status = [];
    for (let i = 0; i < 5; i++) status.push((await pedir(GET, {})).status);
    expect(status).toEqual([200, 200, 200, 429, 429]);
  });

  it("recusa rotas fora da lista e escrita fora de laudos", async () => {
    const { GET, POST } = await carregar();
    expect(
      (await GET(new NextRequest("http://site/api/jobs"), ctx(["jobs"])))
        .status,
    ).toBe(404);
    expect(
      (
        await POST(
          new NextRequest("http://site/api/meta", { method: "POST" }),
          ctx(["meta"]),
        )
      ).status,
    ).toBe(404);
    expect(
      (
        await GET(
          new NextRequest("http://site/api/secoes"),
          ctx(["secoes", "..", "jobs"]),
        )
      ).status,
    ).toBe(404);
  });
});
