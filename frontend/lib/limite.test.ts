import { afterEach, describe, expect, it, vi } from "vitest";

import { criarLimitador, limiteDoAmbiente } from "./limite";

afterEach(() => vi.unstubAllEnvs());

const cab = (ip: string) =>
  new Headers({ "cf-connecting-ip": ip }) as unknown as {
    get(n: string): string | null;
  };

describe("limite por visitante", () => {
  it("lê o limite do ambiente sem deixar NaN desligar o teto", () => {
    expect(limiteDoAmbiente(undefined, 60)).toBe(60);
    expect(limiteDoAmbiente("abc", 60)).toBe(60);
    expect(limiteDoAmbiente("-1", 60)).toBe(60);
    expect(limiteDoAmbiente("10", 60)).toBe(10);
    expect(limiteDoAmbiente("0", 60)).toBe(0);
  });

  it("separa visitantes atrás da Cloudflare", () => {
    vi.stubEnv("PROXY_CONFIA_CLOUDFLARE", "1");
    const bloqueado = criarLimitador();
    for (let i = 0; i < 3; i++)
      expect(bloqueado(cab("192.0.2.1"), "p", 3, 0)).toBe(false);
    expect(bloqueado(cab("192.0.2.1"), "p", 3, 0)).toBe(true);
    expect(bloqueado(cab("192.0.2.2"), "p", 3, 0)).toBe(false);
  });

  it("sem salto confiável vale o teto global", () => {
    const bloqueado = criarLimitador();
    expect(bloqueado(cab("192.0.2.1"), "p", 3, 0)).toBe(false);
    expect(bloqueado(cab("192.0.2.1"), "p", 3, 1)).toBe(false);
    expect(bloqueado(cab("192.0.2.9"), "p", 3, 1)).toBe(true);
  });
});
