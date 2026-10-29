/**
 * Limite de pedidos por visitante, usado pelo proxy da API (/api/*) e pelo
 * proxy das páginas (proxy.ts). A identidade só vem de um cabeçalho quando um
 * salto confiável o escreveu: CF-Connecting-IP com PROXY_CONFIA_CLOUDFLARE=1
 * (stack.tunnel.yml); X-Forwarded-For com PROXY_CONFIA_XFF=1, atrás de um
 * proxy que o reescreve (o Next 16 preserva o valor enviado pelo cliente). Sem
 * isso não há como identificar o visitante: vale só o teto global opcional,
 * nunca um balde escolhido pelo cliente.
 */

const JANELA_MS = 60_000;
const CHAVES_MAX = 50_000;
/** Balde comum de quem chega com o mapa cheio: conta junto, não escapa. */
const TRANSBORDO = "transbordo";

/** Número de pedidos por minuto lido do ambiente; valor inválido usa o padrão
 * (um NaN desligaria o limite em silêncio). */
export function limiteDoAmbiente(
  valor: string | undefined,
  padrao: number,
): number {
  if (valor === undefined || valor.trim() === "") return padrao;
  const n = Number(valor);
  return Number.isFinite(n) && n >= 0 ? Math.floor(n) : padrao;
}

type Cabecalhos = { get(nome: string): string | null };

export function visitante(headers: Cabecalhos): string | null {
  if (process.env.PROXY_CONFIA_CLOUDFLARE === "1") {
    const cf = headers.get("cf-connecting-ip")?.trim();
    if (cf) return `ip:${cf.slice(0, 64)}`;
  }
  if (process.env.PROXY_CONFIA_XFF === "1") {
    const xff = headers.get("x-forwarded-for")?.split(",").at(-1)?.trim();
    if (xff) return `ip:${xff.slice(0, 64)}`;
  }
  return null;
}

export function criarLimitador() {
  const contagem = new Map<string, { inicio: number; n: number }>();

  function excedeu(chave: string, limite: number): boolean {
    const agora = Date.now();
    let c = contagem.get(chave);
    if (c && agora - c.inicio > JANELA_MS) {
      contagem.delete(chave);
      c = undefined;
    }
    if (!c) {
      if (contagem.size >= CHAVES_MAX) {
        for (const [k, v] of contagem)
          if (agora - v.inicio > JANELA_MS) contagem.delete(k);
      }
      if (contagem.size >= CHAVES_MAX && chave !== TRANSBORDO)
        return excedeu(TRANSBORDO, limite);
      contagem.set(chave, { inicio: agora, n: 1 });
      return false;
    }
    c.n += 1;
    return c.n > limite;
  }

  /** Aplica o limite do visitante (ou o global, sem identidade). Limite 0
   * desliga aquele teto. */
  return function bloqueado(
    headers: Cabecalhos,
    prefixo: string,
    porVisitante: number,
    global: number,
  ): boolean {
    const quem = visitante(headers);
    if (quem !== null)
      return porVisitante > 0 && excedeu(`${prefixo}:${quem}`, porVisitante);
    return global > 0 && excedeu(`${prefixo}:global`, global);
  };
}
