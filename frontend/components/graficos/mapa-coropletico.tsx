"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  ALTURA,
  LARGURA,
  LIMITES_MUNICIPIO,
  classe,
  rotulosClasse,
  type Area,
  type Limites,
} from "@/lib/mapa";

export interface ValorArea {
  valor: number;
  linhas: string[];
  href?: string;
  /** Cor própria (mapas de votos); sem ela, a classe da contagem decide. */
  cor?: string;
}

export interface ItemLegenda {
  cor: string;
  rotulo: string;
}

/**
 * Mapa coroplético em SVG. Cor = classe da contagem de alarmes (rampa azul
 * sequencial). Identidade nunca só por cor: a dica e a tabela ao lado trazem
 * os números.
 */
export function MapaCoropletico({
  areas,
  valores,
  rotuloMetrica,
  limites = LIMITES_MUNICIPIO,
  legenda,
  semDados = "Sem alarmes",
}: {
  areas: Area[];
  valores: Record<string, ValorArea>;
  rotuloMetrica: string;
  limites?: Limites;
  legenda?: ItemLegenda[] | React.ReactNode;
  semDados?: string;
}) {
  const router = useRouter();
  const [foco, setFoco] = useState<{ area: Area; x: number; y: number } | null>(
    null,
  );
  const info = foco?.area.chave ? valores[foco.area.chave] : undefined;

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${LARGURA} ${ALTURA}`}
        className="h-auto w-full"
        role="img"
        aria-label={`Mapa: ${rotuloMetrica}`}
        onMouseLeave={() => setFoco(null)}
      >
        {areas.map((a) => {
          const v = a.chave ? valores[a.chave] : undefined;
          const c = v?.cor ? 1 : classe(v?.valor ?? 0, limites);
          const clicavel = Boolean(v?.href);
          return (
            <path
              key={a.id}
              d={a.d}
              fill={v?.cor ?? `var(--seq-${c})`}
              stroke="var(--superficie)"
              strokeWidth={0.6}
              className={
                clicavel
                  ? "cursor-pointer hover:opacity-80 focus:opacity-80"
                  : undefined
              }
              tabIndex={c > 0 && clicavel ? 0 : undefined}
              aria-label={
                c > 0
                  ? `${a.nome}: ${v?.cor ? (v.linhas[0] ?? "") : `${v?.valor} ${rotuloMetrica}`}`
                  : undefined
              }
              onMouseMove={(e) => {
                const r = (
                  e.currentTarget.ownerSVGElement as SVGSVGElement
                ).getBoundingClientRect();
                setFoco({
                  area: a,
                  x: e.clientX - r.left,
                  y: e.clientY - r.top,
                });
              }}
              onFocus={(e) => {
                const svg = e.currentTarget.ownerSVGElement as SVGSVGElement;
                const b = e.currentTarget.getBoundingClientRect();
                const r = svg.getBoundingClientRect();
                setFoco({
                  area: a,
                  x: b.left - r.left + b.width / 2,
                  y: b.top - r.top,
                });
              }}
              onBlur={() => setFoco(null)}
              onClick={() => v?.href && router.push(v.href)}
              onKeyDown={(e) => {
                if ((e.key === "Enter" || e.key === " ") && v?.href) {
                  e.preventDefault();
                  router.push(v.href);
                }
              }}
            />
          );
        })}
      </svg>
      {foco && (
        <div
          role="tooltip"
          className="bg-superficie border-linha pointer-events-none absolute z-10 w-max max-w-64 rounded border px-3 py-2 text-xs shadow-md"
          style={{
            left: Math.min(foco.x + 12, 9999),
            top: foco.y + 12,
            transform:
              foco.x > 420 ? "translateX(calc(-100% - 24px))" : undefined,
          }}
        >
          <div className="font-semibold">{foco.area.nome}</div>
          {info ? (
            info.linhas.map((l) => (
              <div key={l} className="num text-tinta-2">
                {l}
              </div>
            ))
          ) : (
            <div className="text-tinta-3">{semDados}</div>
          )}
        </div>
      )}
      {legenda !== undefined && !Array.isArray(legenda) ? (
        <div className="mt-2" aria-label="Legenda">
          {legenda}
        </div>
      ) : (
        <div
          className="text-tinta-2 mt-2 flex flex-wrap items-center gap-3 text-xs"
          aria-label="Legenda"
        >
          <span>{rotuloMetrica}:</span>
          {(
            (legenda as ItemLegenda[] | undefined) ??
            rotulosClasse(limites).map((r, i) => ({
              rotulo: r,
              cor: `var(--seq-${i})`,
            }))
          ).map((l) => (
            <span key={l.rotulo + l.cor} className="flex items-center gap-1">
              <span
                className="border-linha inline-block h-3 w-4 rounded-sm border"
                style={{ background: l.cor }}
              />
              {l.rotulo}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
