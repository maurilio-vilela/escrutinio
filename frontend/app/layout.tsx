import type { Metadata } from "next";
import {
  Archivo,
  IBM_Plex_Mono,
  IBM_Plex_Sans,
  Source_Serif_4,
} from "next/font/google";
import { Casca } from "@/components/casca";
import {
  DESCRICAO,
  NOME,
  PREVIA,
  PREVIA_TWITTER,
  SITE_URL,
} from "@/lib/metadados";
import "./globals.css";

const archivo = Archivo({
  variable: "--font-archivo",
  subsets: ["latin"],
  axes: ["wdth"],
});
const plexSans = IBM_Plex_Sans({
  variable: "--font-plex-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
});
const plexMono = IBM_Plex_Mono({
  variable: "--font-plex-mono",
  subsets: ["latin"],
  weight: ["400", "500"],
});
const sourceSerif = Source_Serif_4({
  variable: "--font-source-serif",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: NOME, template: `%s · ${NOME}` },
  applicationName: NOME,
  description: DESCRICAO,
  alternates: { canonical: "./" },
  openGraph: { ...PREVIA, title: NOME, description: DESCRICAO },
  twitter: { ...PREVIA_TWITTER, title: NOME, description: DESCRICAO },
};

// Aplica o tema salvo antes da pintura, para não piscar.
const temaInicial = `try{var t=localStorage.getItem("tema");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: temaInicial }} />
      </head>
      <body
        className={`${archivo.variable} ${plexSans.variable} ${plexMono.variable} ${sourceSerif.variable} antialiased`}
      >
        <Casca>{children}</Casca>
      </body>
    </html>
  );
}
