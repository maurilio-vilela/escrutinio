import { describe, expect, it } from "vitest";
import {
  chavePartido,
  classeDisputa,
  corRampa,
  classeGanho,
  classeShare,
  corDisputa,
  rotuloCandidato,
} from "./votos";

describe("votos", () => {
  it("rotula com nome de urna e partido", () => {
    expect(
      rotuloCandidato({
        nr_votavel: 13,
        nm_votavel: "LUIZ INÁCIO LULA DA SILVA",
        nm_urna: "LULA",
        sg_partido: "PT",
      }),
    ).toBe("Lula (PT)");
    expect(
      rotuloCandidato({
        nr_votavel: 28,
        nm_votavel: "FULANO",
        sg_partido: null,
      }),
    ).toBe("Fulano (nº 28)");
  });

  it("classifica a disputa pelo lado e pela margem", () => {
    expect(classeDisputa(0.52, 0.48)).toEqual({ lado: "a", nivel: 1 });
    expect(classeDisputa(0.3, 0.6)).toEqual({ lado: "b", nivel: 4 });
    expect(classeDisputa(0.45, 0.35)).toEqual({ lado: "a", nivel: 2 });
    expect(classeDisputa(null, 0.5)).toBeNull();
    expect(corDisputa({ lado: "b", nivel: 3 }, "PL", "PT")).toBe(
      "var(--rampa-pt-3)",
    );
    expect(corDisputa({ lado: "a", nivel: 1 }, "PL", "PT")).toBe(
      "var(--rampa-pl-1)",
    );
    expect(corDisputa(null, "PL", "PT")).toBe("var(--seq-0)");
  });

  it("azul para PL, vermelho para PT, ardósia para os demais", () => {
    expect(chavePartido("PL")).toBe("pl");
    expect(chavePartido("pt")).toBe("pt");
    expect(chavePartido("NOVO")).toBe("outro");
    expect(chavePartido(null)).toBe("outro");
    expect(corRampa("PT", 0)).toBe("var(--seq-0)");
    expect(corRampa("PL", 4)).toBe("var(--rampa-pl-4)");
  });

  it("faixas de share e de ganho", () => {
    expect(classeShare(0.05)).toBe(0);
    expect(classeShare(0.55)).toBe(3);
    expect(classeShare(0.9)).toBe(4);
    expect(classeGanho(-0.01)).toBe(0);
    expect(classeGanho(0.01)).toBe(1);
    expect(classeGanho(0.03)).toBe(2);
    expect(classeGanho(0.25)).toBe(4);
  });
});
