"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  apiPost,
  ApiError,
  MSG_INDISPONIVEL,
  mensagemUsuario,
} from "@/lib/api";
import type { LaudoResumo, UF } from "@/lib/tipos";
import { classeSelect } from "./filtros";

type Nivel = "brasil" | "uf" | "municipio" | "zona";

/** Formulário de geração de laudo: envia o escopo e leva à página do laudo. */
export function FormLaudo({ ufs }: { ufs: UF[] }) {
  const router = useRouter();
  const [nivel, setNivel] = useState<Nivel>("brasil");
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function enviar(form: FormData) {
    setEnviando(true);
    setErro(null);
    const num = (k: string) => {
      const v = form.get(k);
      return v ? Number(v) : undefined;
    };
    try {
      const laudo = await apiPost<LaudoResumo>("laudos", {
        nivel,
        uf: nivel === "brasil" ? undefined : form.get("uf") || undefined,
        municipio: nivel === "municipio" ? num("municipio") : undefined,
        zona: nivel === "zona" ? num("zona") : undefined,
      });
      router.push(`/laudos/${laudo.id}`);
    } catch (e) {
      // 422 traz o motivo útil (ex.: "Informe a UF"); 503 sem chave, 409 etc.
      // viram mensagem genérica, sem detalhes de configuração.
      setErro(
        e instanceof ApiError
          ? e.status === 503
            ? "A geração de laudos está indisponível no momento. Tente novamente mais tarde."
            : mensagemUsuario(e.status, e.message)
          : MSG_INDISPONIVEL,
      );
      setEnviando(false);
    }
  }

  return (
    <form action={enviar} className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-xs">
        <span className="text-tinta-3">Escopo</span>
        <select
          value={nivel}
          onChange={(e) => setNivel(e.target.value as Nivel)}
          className={classeSelect}
        >
          <option value="brasil">Brasil</option>
          <option value="uf">UF</option>
          <option value="municipio">Município</option>
          <option value="zona">Zona eleitoral</option>
        </select>
      </label>
      {nivel !== "brasil" && (
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-tinta-3">UF</span>
          <select name="uf" required className={classeSelect} defaultValue="">
            <option value="" disabled>
              Escolha
            </option>
            {ufs.map((u) => (
              <option key={u.sg_uf} value={u.sg_uf}>
                {u.sg_uf === "ZZ" ? "Exterior" : u.sg_uf}
              </option>
            ))}
          </select>
        </label>
      )}
      {nivel === "municipio" && (
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-tinta-3">Código do município (TSE)</span>
          <input
            name="municipio"
            required
            inputMode="numeric"
            className={`${classeSelect} w-36`}
          />
        </label>
      )}
      {nivel === "zona" && (
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-tinta-3">Zona</span>
          <input
            name="zona"
            required
            inputMode="numeric"
            className={`${classeSelect} w-24`}
          />
        </label>
      )}
      <button
        type="submit"
        disabled={enviando}
        className="bg-tinta text-plano rounded px-3 py-1.5 text-sm font-medium hover:opacity-90 disabled:opacity-60"
      >
        {enviando ? "Enviando…" : "Gerar laudo"}
      </button>
      {erro && (
        <p role="alert" className="text-anomalia-texto w-full text-sm">
          {erro}
        </p>
      )}
    </form>
  );
}
