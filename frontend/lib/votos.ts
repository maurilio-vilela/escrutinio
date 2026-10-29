/**
 * Classes de cor dos mapas de votos. Só escolhe faixas de exibição para
 * números já calculados pela API (share, margem e diferença vêm prontos).
 */
import { nomeCurto } from "./formato";
import type { Candidato } from "./tipos";

export type Lado = "a" | "b";
export type Partido = "pl" | "pt" | "outro";

/** Cor por partido, a pedido do usuário: azul = PL, vermelho = PT. */
export function chavePartido(sigla: string | null | undefined): Partido {
  const s = (sigla ?? "").toUpperCase();
  return s === "PL" ? "pl" : s === "PT" ? "pt" : "outro";
}

export function corPartido(sigla: string | null | undefined): string {
  return `var(--part-${chavePartido(sigla)})`;
}

/** Classe 0 é neutra; 1–4 seguem a rampa do partido. */
export function corRampa(
  sigla: string | null | undefined,
  classe: number,
): string {
  return classe <= 0
    ? "var(--seq-0)"
    : `var(--rampa-${chavePartido(sigla)}-${classe})`;
}

/** Nome de urna em caixa de título, com o partido: "Lula (PT)". */
export function rotuloCandidato(
  c: Pick<Candidato, "nr_votavel" | "nm_votavel" | "nm_urna" | "sg_partido">,
): string {
  const nome = nomeCurto(c.nm_urna ?? c.nm_votavel);
  return c.sg_partido
    ? `${nome} (${c.sg_partido})`
    : `${nome} (nº ${c.nr_votavel})`;
}

/** Limites (em fração) das faixas 1–4 de cada escala. */
export const LIMITES_MARGEM = [0, 0.05, 0.15, 0.3] as const;
export const LIMITES_SHARE = [0.1, 0.3, 0.5, 0.7] as const;
export const LIMITES_GANHO = [0, 0.02, 0.05, 0.1] as const;

function faixa(v: number, limites: readonly number[]): 0 | 1 | 2 | 3 | 4 {
  let c = 0;
  for (const l of limites) if (v >= l) c++;
  return c as 0 | 1 | 2 | 3 | 4;
}

/**
 * Disputa entre os dois finalistas: lado de quem teve mais votos e faixa da
 * diferença de share entre eles (1 = até 5 pontos).
 */
export function classeDisputa(
  shareA: number | null,
  shareB: number | null,
): { lado: Lado; nivel: 1 | 2 | 3 | 4 } | null {
  if (shareA === null || shareB === null) return null;
  const d = shareA - shareB;
  const nivel = Math.max(1, faixa(Math.abs(d), LIMITES_MARGEM)) as
    1 | 2 | 3 | 4;
  return { lado: d >= 0 ? "a" : "b", nivel };
}

export function corDisputa(
  c: ReturnType<typeof classeDisputa>,
  siglaA: string | null | undefined,
  siglaB: string | null | undefined,
): string {
  if (!c) return "var(--seq-0)";
  return corRampa(c.lado === "a" ? siglaA : siglaB, c.nivel);
}

/** Share de válidos de um candidato: faixas 0–4 da rampa sequencial. */
export function classeShare(share: number | null): 0 | 1 | 2 | 3 | 4 {
  return share === null ? 0 : faixa(share, LIMITES_SHARE);
}

/** Ganho de share do 1º para o 2º turno: 0 = não ganhou. */
export function classeGanho(delta: number | null): 0 | 1 | 2 | 3 | 4 {
  if (delta === null || delta <= 0) return 0;
  return faixa(delta, LIMITES_GANHO);
}

export const ROTULOS_MARGEM = [
  "até 5 pontos",
  "5 a 15 pontos",
  "15 a 30 pontos",
  "30 pontos ou mais",
];
export const ROTULOS_SHARE = [
  "menos de 10%",
  "10% a 30%",
  "30% a 50%",
  "50% a 70%",
  "70% ou mais",
];
export const ROTULOS_GANHO = [
  "não ganhou",
  "até 2 pontos",
  "2 a 5 pontos",
  "5 a 10 pontos",
  "10 pontos ou mais",
];
