"use client";

import { useSyncExternalStore } from "react";

type Tema = "light" | "dark" | "sistema";
const ROTULO: Record<Tema, string> = {
  light: "Claro",
  dark: "Escuro",
  sistema: "Sistema",
};
const PROXIMO: Record<Tema, Tema> = {
  sistema: "light",
  light: "dark",
  dark: "sistema",
};

function ler(): Tema {
  const t = document.documentElement.dataset.theme;
  return t === "light" || t === "dark" ? t : "sistema";
}

const ouvintes = new Set<() => void>();
function assinar(cb: () => void) {
  ouvintes.add(cb);
  return () => ouvintes.delete(cb);
}

export function AlternarTema() {
  const tema = useSyncExternalStore<Tema>(assinar, ler, () => "sistema");
  function trocar() {
    const novo = PROXIMO[tema];
    if (novo === "sistema") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = novo;
    try {
      if (novo === "sistema") localStorage.removeItem("tema");
      else localStorage.setItem("tema", novo);
    } catch {
      /* armazenamento indisponível: vale só nesta visita */
    }
    ouvintes.forEach((cb) => cb());
  }
  return (
    <button
      type="button"
      onClick={trocar}
      className="border-linha text-tinta-2 hover:text-tinta rounded border px-2 py-1 text-xs"
      aria-label={`Tema: ${ROTULO[tema]}. Trocar para ${ROTULO[PROXIMO[tema]]}`}
    >
      Tema: {ROTULO[tema]}
    </button>
  );
}
