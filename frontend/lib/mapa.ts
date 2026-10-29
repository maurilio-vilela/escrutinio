/** Projeção da malha no servidor: o navegador recebe só os caminhos SVG. */
import { geoArea, geoMercator, geoPath } from "d3-geo";
import type { MalhaGeo } from "./tipos";

export const LARGURA = 800;
export const ALTURA = 640;

export interface Area {
  id: string;
  d: string;
  nome: string;
  chave: string | null;
}

/**
 * O d3-geo usa geometria esférica: um anel no sentido anti-horário (padrão do
 * GeoJSON/RFC 7946, usado pelo IBGE) vira "o globo menos o polígono".
 * Invertemos os anéis de polígonos cuja área ultrapassa meio globo.
 */
function reorientar(g: GeoJSON.Geometry): GeoJSON.Geometry {
  const inverter = (aneis: GeoJSON.Position[][]) =>
    aneis.map((a) => [...a].reverse());
  if (g.type === "Polygon") {
    const area = geoArea({ type: "Feature", properties: {}, geometry: g });
    return area > 2 * Math.PI
      ? { ...g, coordinates: inverter(g.coordinates) }
      : g;
  }
  if (g.type === "MultiPolygon") {
    return {
      ...g,
      coordinates: g.coordinates.map((poli) => {
        const area = geoArea({
          type: "Feature",
          properties: {},
          geometry: { type: "Polygon", coordinates: poli },
        });
        return area > 2 * Math.PI ? inverter(poli) : poli;
      }),
    };
  }
  return g;
}

export function projetar(
  malha: MalhaGeo,
  chave: (p: MalhaGeo["features"][number]["properties"]) => string | null,
): Area[] {
  const feicoes = malha.features.map((f) => ({
    ...f,
    geometry: reorientar(f.geometry),
  })) as unknown as GeoJSON.Feature[];
  const proj = geoMercator().fitSize([LARGURA, ALTURA], {
    type: "FeatureCollection",
    features: feicoes,
  });
  const caminho = geoPath(proj);
  return malha.features.map((f, i) => ({
    id: f.properties.cd_ibge,
    d: caminho(feicoes[i]) ?? "",
    nome: f.properties.nm ?? f.properties.cd_ibge,
    chave: chave(f.properties),
  }));
}

/** Limites inferiores das classes 1–4 (classe 0 = nenhum alarme). */
export type Limites = readonly [number, number, number, number];
export const LIMITES_MUNICIPIO: Limites = [1, 2, 3, 5];
export const LIMITES_UF: Limites = [1, 5, 10, 15];

/** Classe da rampa. Faixas fixas por nível, para leitura estável entre regiões. */
export function classe(
  valor: number,
  limites: Limites = LIMITES_MUNICIPIO,
): 0 | 1 | 2 | 3 | 4 {
  if (valor >= limites[3]) return 4;
  if (valor >= limites[2]) return 3;
  if (valor >= limites[1]) return 2;
  if (valor >= limites[0]) return 1;
  return 0;
}

export function rotulosClasse(l: Limites): string[] {
  const faixa = (a: number, b: number) =>
    b - 1 === a ? String(a) : `${a}–${b - 1}`;
  return [
    "nenhum",
    faixa(l[0], l[1]),
    faixa(l[1], l[2]),
    faixa(l[2], l[3]),
    `${l[3]} ou mais`,
  ];
}
