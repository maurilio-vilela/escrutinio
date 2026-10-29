import { describe, expect, it } from "vitest";
import { nomeCurto, pct, pp, pValor, z } from "./formato";

describe("formatação pt-BR", () => {
  it("formata p-values como o back-end", () => {
    expect(pValor(0.0321)).toBe("0,032");
    expect(pValor(1.2e-8)).toBe("1,2 × 10⁻⁸");
    expect(pValor(0)).toBe("< 10⁻³⁰⁰");
    expect(pValor(null)).toBe("—");
  });

  it("porcentagens e pontos percentuais", () => {
    expect(pct(0.208)).toBe("20,8%");
    expect(pp(-0.1843)).toBe("−18,4 p.p.");
    expect(pp(0.05)).toBe("+5,0 p.p.");
  });

  it("z com sinal tipográfico", () => {
    expect(z(-6.43)).toBe("−6,4");
    expect(z(13.28)).toBe("13,3");
  });

  it("nomes em caixa de título", () => {
    expect(nomeCurto("SÃO JOÃO DA BALIZA")).toBe("São João da Baliza");
    expect(nomeCurto("PROFA MARIA  ISABEL ")).toBe("Profa Maria Isabel");
  });
});
