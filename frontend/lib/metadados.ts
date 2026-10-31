import type { Metadata } from "next";

/** Endereço público, usado para montar os links absolutos das prévias. */
export const SITE_URL =
  process.env.SITE_URL ?? "https://escrutiniobrasil.com.br";

export const NOME = "Escrutínio";

export const DESCRICAO =
  "Auditoria estatística da votação por seção das Eleições Presidenciais 2026, com os dados abertos do TSE: variações entre turnos, repetições, dígitos, horários e laudos por estado.";

/**
 * Metadados de uma página, com a prévia para redes sociais (Open Graph e
 * Twitter). O Next não herda o título da página na prévia: sem isto, todo
 * link compartilhado mostraria só "Escrutínio". A imagem é
 * `public/previa.png` (1200×630).
 */
export function pagina(titulo: string, descricao = DESCRICAO): Metadata {
  const completo = `${titulo} · ${NOME}`;
  return {
    title: titulo,
    description: descricao,
    openGraph: { ...PREVIA, title: completo, description: descricao },
    twitter: {
      ...PREVIA_TWITTER,
      title: completo,
      description: descricao,
    },
  };
}

const IMAGEM = {
  url: "/previa.png",
  width: 1200,
  height: 630,
  alt: "Escrutínio: auditoria estatística da votação seção por seção, Eleições Presidenciais 2026",
};

export const PREVIA = {
  type: "website" as const,
  locale: "pt_BR",
  siteName: NOME,
  images: [IMAGEM],
} satisfies Metadata["openGraph"];

export const PREVIA_TWITTER = {
  card: "summary_large_image" as const,
  images: [IMAGEM],
} satisfies Metadata["twitter"];
