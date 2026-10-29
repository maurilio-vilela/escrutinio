import { describe, expect, it } from "vitest";
import {
  LIMITES_MUNICIPIO,
  LIMITES_UF,
  classe,
  projetar,
  rotulosClasse,
} from "./mapa";
import type { MalhaGeo } from "./tipos";

// Quadrado no sentido anti-horário (RFC 7946, como o IBGE publica).
const anti: GeoJSON.Polygon = {
  type: "Polygon",
  coordinates: [
    [
      [-50, -10],
      [-49, -10],
      [-49, -9],
      [-50, -9],
      [-50, -10],
    ],
  ],
};

describe("mapa", () => {
  it("reorienta anéis anti-horários e enquadra o polígono", () => {
    const malha: MalhaGeo = {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          properties: { cd_ibge: "1", nm: "A", sg_uf: "XX" },
          geometry: anti,
        },
      ],
    };
    const [area] = projetar(malha, (p) => p.sg_uf);
    const xs = [...area.d.matchAll(/[ML](-?[\d.]+),(-?[\d.]+)/g)].map((m) =>
      Number(m[1]),
    );
    // o quadrado preenche o enquadramento, sem a moldura do "globo inteiro"
    expect(Math.min(...xs)).toBeGreaterThanOrEqual(-0.5);
    expect(Math.max(...xs)).toBeLessThanOrEqual(800.5);
    // um polígono simples tem um só subcaminho (sem anel externo do globo)
    expect(area.d.match(/M/g)?.length).toBe(1);
    expect(xs.length).toBeLessThanOrEqual(6);
    expect(area.chave).toBe("XX");
  });

  it("classes da rampa", () => {
    expect([0, 1, 2, 3, 4, 9].map((v) => classe(v))).toEqual([
      0, 1, 2, 3, 3, 4,
    ]);
    expect([0, 4, 5, 12, 20].map((v) => classe(v, LIMITES_UF))).toEqual([
      0, 1, 2, 3, 4,
    ]);
    expect(rotulosClasse(LIMITES_UF)).toEqual([
      "nenhum",
      "1–4",
      "5–9",
      "10–14",
      "15 ou mais",
    ]);
    expect(rotulosClasse(LIMITES_MUNICIPIO)).toEqual([
      "nenhum",
      "1",
      "2",
      "3–4",
      "5 ou mais",
    ]);
  });
});
