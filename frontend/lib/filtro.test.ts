import { describe, expect, it } from "vitest";
import { comparar, contem, numerosDaCelula } from "./filtro";

describe("ordenação e filtro das tabelas", () => {
  it("lê números no formato brasileiro", () => {
    expect(numerosDaCelula("6.241.786 votos")).toEqual([6241786]);
    expect(numerosDaCelula("45,8% → 58,2%")).toEqual([45.8, 58.2]);
    expect(numerosDaCelula("▼ −15.092")).toEqual([-15092]);
  });

  it("ordena números como números, com vazios no fim", () => {
    const v = ["+8", "−15.092", "1.234", "—", "26"];
    expect([...v].sort((a, b) => comparar(a, b, true, "asc"))).toEqual([
      "−15.092",
      "+8",
      "26",
      "1.234",
      "—",
    ]);
    expect([...v].sort((a, b) => comparar(a, b, true, "desc"))[0]).toBe(
      "1.234",
    );
  });

  it("valor cru de data-filtro é número com ponto decimal", () => {
    expect(comparar(36.1, 5, true, "asc")).toBeGreaterThan(0);
    expect(comparar(0.707, 0.71, true, "asc")).toBeLessThan(0);
    expect(comparar(-18988, 7143, true, "asc")).toBeLessThan(0);
  });

  it("ordena texto de A a Z, sem acento e em ordem natural", () => {
    const v = ["Óbidos", "abaetetuba", "Belém", "seção 10", "seção 2"];
    expect([...v].sort((a, b) => comparar(a, b, false, "asc"))).toEqual([
      "abaetetuba",
      "Belém",
      "Óbidos",
      "seção 2",
      "seção 10",
    ]);
  });

  it("filtro de texto sem acento nem caixa", () => {
    expect(contem("São José do Norte", "sao jose")).toBe(true);
    expect(contem("Santos", "sao")).toBe(false);
    expect(contem("qualquer", "  ")).toBe(true);
  });
});
