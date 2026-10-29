/**
 * Ordenação e filtro das tabelas: lê o texto exibido nas células. Só decide
 * ordem e visibilidade de linhas; não calcula nada.
 */

export function normalizar(s: string): string {
  return s
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

/** "1.234,5" -> 1234.5; "−3" -> -3 (formato pt-BR). */
export function numeroBr(s: string): number {
  return Number(s.replace(/−/g, "-").replace(/\./g, "").replace(",", "."));
}

const RE_NUMEROS = /[-−]?\d{1,3}(?:\.\d{3})+(?:,\d+)?|[-−]?\d+(?:,\d+)?/g;

export function numerosDaCelula(texto: string): number[] {
  return (texto.match(RE_NUMEROS) ?? []).map(numeroBr).filter(Number.isFinite);
}

/** Filtro de texto: contém, sem diferenciar maiúsculas nem acentos. */
export function contem(textoCelula: string, busca: string): boolean {
  const b = normalizar(busca);
  return !b || normalizar(textoCelula).includes(b);
}

export type Direcao = "asc" | "desc";

/**
 * Número de uma célula. `number` vem cru do atributo `data-filtro` (ponto
 * decimal, sem separador de milhar); `string` é o texto exibido, em pt-BR.
 */
function valorNumerico(v: string | number): number | undefined {
  if (typeof v === "number") return Number.isFinite(v) ? v : undefined;
  return numerosDaCelula(v)[0];
}

/**
 * Compara duas células. Coluna numérica: pelo primeiro número do valor
 * principal (células sem número vão para o fim). Texto: ordem alfabética
 * natural em português ("seção 2" antes de "seção 10").
 */
export function comparar(
  a: string | number,
  b: string | number,
  numerica: boolean,
  direcao: Direcao,
): number {
  const sinal = direcao === "asc" ? 1 : -1;
  if (numerica) {
    const x = valorNumerico(a);
    const y = valorNumerico(b);
    if (x === undefined && y === undefined) return 0;
    if (x === undefined) return 1;
    if (y === undefined) return -1;
    return (x - y) * sinal;
  }
  return (
    String(a).trim().localeCompare(String(b).trim(), "pt-BR", {
      sensitivity: "base",
      numeric: true,
    }) * sinal
  );
}
