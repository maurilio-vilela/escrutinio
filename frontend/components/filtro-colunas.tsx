"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { comparar, contem, type Direcao } from "@/lib/filtro";

/** Filtro de texto só aparece em tabelas maiores que isso. */
const LINHAS_PARA_FILTRO = 8;

interface Coluna {
  rotulo: string;
  numerica: boolean;
  filtravel: boolean;
  /** coluna fixa à esquerda (sticky) na tabela original */
  fixa: boolean;
  th: HTMLTableCellElement;
}

/**
 * Tabela com ordenação por coluna (clique no cabeçalho: A–Z, Z–A, ordem
 * original) e filtro de texto nas colunas de texto das tabelas maiores.
 *
 * - Tabelas paginadas não ganham ordenação aqui: ordenar só a página
 *   carregada daria um "maior valor" falso. Nelas a ordem vem da API.
 * - As linhas renderizadas pelo servidor (controladas pelo React) nunca são
 *   movidas: ao ordenar, um <tbody> com cópias ordenadas substitui o original,
 *   que fica escondido.
 */
export function TabelaFiltravel({
  children,
  className,
  paginada = false,
}: {
  children: React.ReactNode;
  className: string;
  paginada?: boolean;
}) {
  const ref = useRef<HTMLTableElement>(null);
  const [colunas, setColunas] = useState<Coluna[]>([]);
  const [slots, setSlots] = useState<HTMLElement[]>([]);
  const [linhaFiltro, setLinhaFiltro] = useState<HTMLTableRowElement | null>(
    null,
  );
  const [ordem, setOrdem] = useState<{ col: number; dir: Direcao } | null>(
    null,
  );
  const [busca, setBusca] = useState<Record<number, string>>({});
  const [contagem, setContagem] = useState({ visiveis: 0, total: 0 });

  // Lê o cabeçalho e injeta botões de ordenação e a linha de filtros.
  useEffect(() => {
    const t = ref.current;
    const cab = t?.tHead?.rows[0];
    if (!t || !cab) return;
    const total = originais(t).reduce((n, b) => n + b.rows.length, 0);
    const ordenavel = !paginada && total > 1;
    const cols: Coluna[] = Array.from(cab.cells).map((th, i) => {
      const numerica = th.classList.contains("text-right");
      return {
        rotulo:
          th.textContent?.replace(/[↕▲▼]/g, "").replace(/\s+/g, " ").trim() ||
          `coluna ${i + 1}`,
        numerica,
        filtravel: !numerica && total > LINHAS_PARA_FILTRO,
        fixa: th.classList.contains("sticky"),
        th,
      };
    });
    const criados: HTMLElement[] = [];
    const novosSlots = ordenavel
      ? cols.map((c) => {
          const s = document.createElement("span");
          s.className = "ml-0.5 inline-block";
          c.th.appendChild(s);
          criados.push(s);
          return s;
        })
      : [];
    let tr: HTMLTableRowElement | null = null;
    if (cols.some((c) => c.filtravel)) {
      tr = document.createElement("tr");
      t.tHead?.appendChild(tr);
      criados.push(tr);
    }
    // Estado derivado do DOM do servidor: só existe depois da montagem.
    setColunas(cols);
    setSlots(novosSlots);
    setLinhaFiltro(tr);

    return () => criados.forEach((n) => n.remove());
  }, [children, paginada]);

  // Aplica ordem e filtros.
  useEffect(() => {
    const t = ref.current;
    if (!t) return;
    t.querySelectorAll("tbody[data-copia-ordenada]").forEach((b) => b.remove());
    const corpos = originais(t);
    let linhas = corpos.flatMap((b) => Array.from(b.rows));
    if (ordem) {
      // data-filtro guarda o número cru (ponto decimal); sem ele, o texto
      // exibido, lido no formato brasileiro.
      const valor = (tr: HTMLTableRowElement): string | number => {
        const cel = tr.cells[ordem.col];
        const cru =
          cel?.querySelector<HTMLElement>("[data-filtro]")?.dataset.filtro;
        if (
          cru !== undefined &&
          cru.trim() !== "" &&
          !Number.isNaN(Number(cru))
        )
          return Number(cru);
        return cel?.textContent ?? "";
      };
      const numerica = colunas[ordem.col]?.numerica ?? false;
      const copia = document.createElement("tbody");
      copia.dataset.copiaOrdenada = "true";
      linhas = [...linhas]
        .sort((a, b) => comparar(valor(a), valor(b), numerica, ordem.dir))
        .map((tr) => {
          const c = tr.cloneNode(true) as HTMLTableRowElement;
          copia.appendChild(c);
          return c;
        });
      corpos.forEach((b) => (b.hidden = true));
      corpos[corpos.length - 1]?.after(copia);
    } else {
      corpos.forEach((b) => (b.hidden = false));
    }
    let visiveis = 0;
    for (const tr of linhas) {
      const ok = Object.entries(busca).every(([i, v]) =>
        contem(tr.cells[Number(i)]?.textContent ?? "", v),
      );
      tr.hidden = !ok;
      if (ok) visiveis++;
    }
    colunas.forEach((c, i) => {
      if (ordem?.col === i)
        c.th.setAttribute(
          "aria-sort",
          ordem.dir === "asc" ? "ascending" : "descending",
        );
      else c.th.removeAttribute("aria-sort");
    });

    setContagem({ visiveis, total: linhas.length });
  }, [ordem, busca, colunas, children]);

  const alternar = (i: number) =>
    setOrdem((o) =>
      o?.col !== i
        ? { col: i, dir: "asc" }
        : o.dir === "asc"
          ? { col: i, dir: "desc" }
          : null,
    );
  const filtrando = Object.values(busca).some((v) => v.trim());

  return (
    <>
      <table ref={ref} className={className}>
        {children}
      </table>
      {(filtrando || ordem) && (
        <div className="text-tinta-3 mt-1.5 flex flex-wrap items-center gap-x-3 text-xs">
          {filtrando && (
            <span className="num text-tinta-2" aria-live="polite">
              {contagem.visiveis} de {contagem.total} linhas
              {paginada && " desta página"}
            </span>
          )}
          <button
            type="button"
            onClick={() => {
              setBusca({});
              setOrdem(null);
            }}
            className="text-serie-1 underline-offset-2 hover:underline"
          >
            {filtrando && ordem
              ? "Limpar busca e ordem"
              : filtrando
                ? "Limpar busca"
                : "Voltar à ordem original"}
          </button>
          {filtrando && paginada && (
            <span>
              A busca age sobre a página carregada; para o recorte inteiro, use
              os filtros do topo.
            </span>
          )}
        </div>
      )}
      {slots.map((slot, i) => {
        const c = colunas[i];
        if (!c) return null;
        const ativa = ordem?.col === i ? ordem.dir : null;
        const sentido = c.numerica
          ? ativa === "asc"
            ? "do menor para o maior"
            : "do maior para o menor"
          : ativa === "asc"
            ? "de A a Z"
            : "de Z a A";
        return createPortal(
          <button
            type="button"
            onClick={() => alternar(i)}
            aria-label={`Ordenar por ${c.rotulo}${ativa ? ` (atual: ${sentido})` : ""}`}
            title={ativa ? `Ordenado ${sentido}; clique para mudar` : "Ordenar"}
            className={`rounded px-0.5 align-baseline leading-none ${
              ativa
                ? "text-tinta"
                : "text-tinta-3 hover:text-tinta opacity-60 hover:opacity-100"
            }`}
          >
            {ativa === "asc" ? "▲" : ativa === "desc" ? "▼" : "↕"}
          </button>,
          slot,
          String(i),
        );
      })}
      {linhaFiltro &&
        createPortal(
          colunas.map((c, i) => (
            <th
              key={i}
              className={`border-linha border-b px-2 pt-1 pb-2 first:pl-0 ${
                c.fixa ? "bg-superficie sticky left-0 z-10" : ""
              }`}
            >
              {c.filtravel && (
                <input
                  type="search"
                  value={busca[i] ?? ""}
                  onChange={(e) =>
                    setBusca((b) => ({ ...b, [i]: e.target.value }))
                  }
                  placeholder={`buscar ${c.rotulo.toLowerCase()}`}
                  aria-label={`Buscar na coluna ${c.rotulo}`}
                  className="border-linha bg-superficie-2 text-tinta placeholder:text-tinta-3 w-full min-w-[6rem] rounded border px-1.5 py-0.5 text-xs font-normal"
                />
              )}
            </th>
          )),
          linhaFiltro,
        )}
    </>
  );
}

function originais(t: HTMLTableElement): HTMLTableSectionElement[] {
  return Array.from(t.tBodies).filter((b) => !b.dataset.copiaOrdenada);
}
