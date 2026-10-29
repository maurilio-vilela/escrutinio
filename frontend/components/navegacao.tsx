"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AlternarTema } from "./alternar-tema";

const ITENS = [
  { href: "/", rotulo: "Visão geral" },
  { href: "/benford", rotulo: "Dígitos" },
  { href: "/repeticoes", rotulo: "Repetições" },
  { href: "/deltas", rotulo: "Variações entre turnos" },
  { href: "/comparativo", rotulo: "Comparativo entre turnos" },
  { href: "/mapa", rotulo: "Mapa" },
  { href: "/laudos", rotulo: "Laudos" },
];

export function Navegacao() {
  const atual = usePathname();
  const ativo = (href: string) =>
    href === "/" ? atual === "/" : atual.startsWith(href);
  return (
    <nav
      aria-label="Seções"
      className="border-linha bg-superficie sticky top-0 z-20 border-b md:h-screen md:border-r md:border-b-0"
    >
      <div className="flex items-center justify-between px-4 py-3 md:block md:px-5 md:py-6">
        <Link href="/" className="block">
          <span className="titulo block text-[1.35rem] leading-none font-bold">
            Auditoria 2026
          </span>
          <span className="text-tinta-3 mt-1 hidden text-xs md:block">
            Presidente · votação por seção
          </span>
        </Link>
        <div className="md:mt-3">
          <AlternarTema />
        </div>
      </div>
      <ul className="flex gap-1 overflow-x-auto px-3 pb-2 md:mt-2 md:flex-col md:gap-0.5 md:px-3 md:pb-0">
        {ITENS.map((i) => (
          <li key={i.href} className="shrink-0">
            <Link
              href={i.href}
              aria-current={ativo(i.href) ? "page" : undefined}
              className={`block rounded px-2.5 py-1.5 text-sm whitespace-nowrap transition-colors ${
                ativo(i.href)
                  ? "bg-superficie-2 text-tinta font-medium shadow-[inset_3px_0_0_var(--anomalia)]"
                  : "text-tinta-2 hover:bg-superficie-2 hover:text-tinta"
              }`}
            >
              {i.rotulo}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
