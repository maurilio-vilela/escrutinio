import Link from "next/link";
import { hrefCom } from "./filtros";

/** Alterna entre os mapas (alarmes, votos, eleitores e população), mantendo a UF. */
export function AbasMapa({
  atual,
  uf,
}: {
  atual: "alarmes" | "votos" | "populacao";
  uf?: string;
}) {
  const abas = [
    { id: "alarmes", rotulo: "Alarmes", href: hrefCom("/mapa", { uf }) },
    {
      id: "votos",
      rotulo: "Votos por candidato",
      href: hrefCom("/mapa/votos", { uf }),
    },
    {
      id: "populacao",
      rotulo: "Eleitores e população",
      href: hrefCom("/mapa/populacao", { uf }),
    },
  ] as const;
  return (
    <div
      role="tablist"
      aria-label="Tipo de mapa"
      className="border-linha mb-4 flex gap-4 border-b"
    >
      {abas.map((a) => (
        <Link
          key={a.id}
          role="tab"
          aria-selected={a.id === atual}
          href={a.href}
          className={`-mb-px border-b-2 px-1 pb-2 text-sm ${
            a.id === atual
              ? "border-tinta text-tinta font-medium"
              : "text-tinta-2 hover:text-tinta border-transparent"
          }`}
        >
          {a.rotulo}
        </Link>
      ))}
    </div>
  );
}

/** Grupo de opções em forma de chips (links que mudam a URL). */
export function Chips({
  rotulo,
  opcoes,
}: {
  rotulo: string;
  opcoes: { chave: string; rotulo: string; href: string; ativo: boolean }[];
}) {
  return (
    <div
      className="flex flex-wrap items-center gap-1.5 text-sm"
      role="group"
      aria-label={rotulo}
    >
      <span className="text-tinta-3 mr-1 text-xs">{rotulo}</span>
      {opcoes.map((o) => (
        <Link
          key={o.chave}
          href={o.href}
          aria-current={o.ativo ? "true" : undefined}
          className={`rounded border px-2.5 py-1 ${
            o.ativo
              ? "border-tinta bg-tinta text-plano"
              : "border-linha text-tinta-2 hover:text-tinta"
          }`}
        >
          {o.rotulo}
        </Link>
      ))}
    </div>
  );
}
