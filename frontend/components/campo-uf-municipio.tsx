"use client";

import { useState } from "react";
import { apiGet } from "@/lib/api";
import { nomeCurto } from "@/lib/formato";
import type { Municipio, UF } from "@/lib/tipos";
import { Campo, classeSelect } from "./filtros";

/**
 * UF e município como um par: ao trocar a UF, a lista de municípios é
 * carregada na hora (sem precisar aplicar o filtro antes) e o município
 * volta a "Todos", para nunca enviar um município de outra UF.
 */
export function CampoUfMunicipio({
  ufs,
  uf,
  municipio,
  municipiosIniciais,
  comMunicipio = true,
}: {
  ufs: UF[];
  uf?: string;
  municipio?: number;
  municipiosIniciais: Municipio[];
  comMunicipio?: boolean;
}) {
  const [ufAtual, setUfAtual] = useState(uf ?? "");
  const [munAtual, setMunAtual] = useState(municipio ? String(municipio) : "");
  const [municipios, setMunicipios] = useState<Municipio[]>(municipiosIniciais);
  const [carregando, setCarregando] = useState(false);

  async function trocarUf(nova: string) {
    setUfAtual(nova);
    setMunAtual("");
    setMunicipios([]);
    if (!nova || !comMunicipio) return;
    setCarregando(true);
    try {
      setMunicipios(
        await apiGet<Municipio[]>("filtros/municipios", { uf: nova }),
      );
    } catch {
      setMunicipios([]);
    } finally {
      setCarregando(false);
    }
  }

  return (
    <>
      <Campo rotulo="UF">
        <select
          name="uf"
          value={ufAtual}
          onChange={(e) => void trocarUf(e.target.value)}
          className={classeSelect}
        >
          <option value="">Todas</option>
          {ufs.map((u) => (
            <option key={u.sg_uf} value={u.sg_uf}>
              {u.sg_uf === "ZZ" ? "Exterior" : u.sg_uf}
            </option>
          ))}
        </select>
      </Campo>
      {comMunicipio && (
        <Campo rotulo="Município">
          <select
            name="municipio"
            value={munAtual}
            onChange={(e) => setMunAtual(e.target.value)}
            disabled={!ufAtual || carregando}
            className={`${classeSelect} min-w-[12rem] disabled:opacity-60`}
            aria-describedby={!ufAtual ? "dica-municipio" : undefined}
          >
            <option value="">
              {!ufAtual ? "Escolha a UF" : carregando ? "Carregando…" : "Todos"}
            </option>
            {municipios.map((m) => (
              <option key={m.cd_municipio} value={m.cd_municipio}>
                {nomeCurto(m.nm_municipio)}
              </option>
            ))}
          </select>
          <span id="dica-municipio" className="sr-only">
            Escolha uma UF para listar os municípios.
          </span>
        </Campo>
      )}
    </>
  );
}
