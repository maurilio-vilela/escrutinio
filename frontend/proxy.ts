/**
 * Limite por visitante também nas páginas. Cada página é renderizada no
 * servidor e chama a API direto (lib/api.ts), sem passar pelo /api/*: sem
 * este teto, recarregar páginas em sequência multiplicaria o trabalho da API
 * longe do limite do proxy (auditoria run-2).
 */
import { type NextRequest, NextResponse } from "next/server";

import { criarLimitador, limiteDoAmbiente } from "@/lib/limite";

const limitar = criarLimitador();
const LIMITE = limiteDoAmbiente(
  process.env.PROXY_LIMITE_PAGINAS_POR_MINUTO,
  60,
);
const LIMITE_GLOBAL = limiteDoAmbiente(
  process.env.PROXY_LIMITE_GLOBAL_PAGINAS_POR_MINUTO,
  0,
);

export function proxy(req: NextRequest) {
  if (limitar(req.headers, "pagina", LIMITE, LIMITE_GLOBAL))
    return new NextResponse(
      "Muitas páginas abertas em sequência. Aguarde um minuto e tente de novo.",
      {
        status: 429,
        headers: {
          "content-type": "text/plain; charset=utf-8",
          "retry-after": "60",
        },
      },
    );
  return NextResponse.next();
}

export const config = {
  // Só páginas: fora a API (que tem o próprio limite), os arquivos estáticos
  // e os pré-carregamentos de link, que não renderizam a página inteira.
  matcher: [
    {
      source:
        "/((?!api/|_next/static|_next/image|favicon.ico|icon.svg|logo.svg).*)",
      missing: [{ type: "header", key: "next-router-prefetch" }],
    },
  ],
};
