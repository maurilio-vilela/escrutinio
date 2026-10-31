/** Formatação pt-BR para exibição. Nenhum cálculo estatístico aqui. */

const nf = (min: number, max: number) =>
  new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: min,
    maximumFractionDigits: max,
  });

export function numero(x: number | null | undefined, casas = 0): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return nf(casas, casas).format(x);
}

/** Fração 0–1 exibida como porcentagem. */
export function pct(x: number | null | undefined, casas = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return `${nf(casas, casas).format(x * 100)}%`;
}

/** Diferença de frações exibida em pontos percentuais, com sinal. */
export function pp(x: number | null | undefined, casas = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  const s = nf(casas, casas).format(Math.abs(x * 100));
  return `${x > 0 ? "+" : x < 0 ? "−" : ""}${s} p.p.`;
}

export function z(x: number | null | undefined): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return `${x < 0 ? "−" : ""}${nf(1, 1).format(Math.abs(x))}`;
}

/** p-value legível: 0,032 · 1,2 × 10⁻⁸ · < 10⁻³⁰⁰ (mesma convenção do back-end). */
export function pValor(p: number | null | undefined): string {
  if (p === null || p === undefined || Number.isNaN(p)) return "—";
  if (p < 1e-300) return "< 10⁻³⁰⁰";
  if (p >= 0.001) return nf(3, 3).format(p);
  const exp = Math.floor(Math.log10(p));
  const mant = p / 10 ** exp;
  return `${nf(1, 1).format(mant)} × 10${sobrescrito(exp)}`;
}

const SUP: Record<string, string> = {
  "-": "⁻",
  "0": "⁰",
  "1": "¹",
  "2": "²",
  "3": "³",
  "4": "⁴",
  "5": "⁵",
  "6": "⁶",
  "7": "⁷",
  "8": "⁸",
  "9": "⁹",
};
export function sobrescrito(n: number): string {
  return String(n)
    .split("")
    .map((c) => SUP[c] ?? c)
    .join("");
}

export function dataHora(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(d);
}

export function nomeCurto(nome: string | null | undefined): string {
  if (!nome) return "—";
  return nome
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .map((p) =>
      ["da", "de", "do", "dos", "das", "e"].includes(p)
        ? p
        : p[0]?.toUpperCase() + p.slice(1),
    )
    .join(" ");
}

export const NOMES_TESTE: Record<string, string> = {
  "1bl": "1º dígito (Benford)",
  "2bl": "2º dígito (Benford)",
  ultimo_digito: "Último dígito",
};

export const NOMES_SITUACAO: Record<string, string> = {
  normal: "Normal",
  aptos_divergentes: "Aptos divergentes",
  ausente_t1: "Ausente no 1º turno",
  ausente_t2: "Ausente no 2º turno",
  nao_instalada: "Não instalada",
  hospedeira_agregacao: "Hospedeira de agregação",
};

export const NOMES_TIPO_DELTA: Record<string, string> = {
  delta_extremo: "Variação extrema",
  salto_zero: "Salto a partir de zero",
  salto_zero_candidato: "Candidato de zero a muitos votos",
};

/** Rótulo curto de uma métrica de delta: "Válidos: Luiz Inácio Lula da Silva". */
export function rotuloMetrica(descricao: string): string {
  const prefixo = "Percentual dos votos válidos de ";
  return descricao.startsWith(prefixo)
    ? `Válidos: ${nomeCurto(descricao.slice(prefixo.length))}`
    : descricao;
}

export const NOME_UF: Record<string, string> = {
  AC: "Acre",
  AL: "Alagoas",
  AP: "Amapá",
  AM: "Amazonas",
  BA: "Bahia",
  CE: "Ceará",
  DF: "Distrito Federal",
  ES: "Espírito Santo",
  GO: "Goiás",
  MA: "Maranhão",
  MT: "Mato Grosso",
  MS: "Mato Grosso do Sul",
  MG: "Minas Gerais",
  PA: "Pará",
  PB: "Paraíba",
  PR: "Paraná",
  PE: "Pernambuco",
  PI: "Piauí",
  RJ: "Rio de Janeiro",
  RN: "Rio Grande do Norte",
  RS: "Rio Grande do Sul",
  RO: "Rondônia",
  RR: "Roraima",
  SC: "Santa Catarina",
  SP: "São Paulo",
  SE: "Sergipe",
  TO: "Tocantins",
};
