import Link from "next/link";
import { pValor } from "@/lib/formato";

/**
 * Régua de raridade: posição de cada p-value numa escala logarítmica, de
 * "comum" (p = 1) a "1 em 1 trilhão" e além. É a mesma régua em todo o
 * sistema, para que raridades de módulos diferentes sejam comparáveis.
 * A posição é só escala de exibição (log10 do p já calculado no back-end).
 */
export interface Marca {
  id: string;
  p: number;
  rotulo: string;
  href?: string;
}

export interface Faixa {
  nome: string;
  marcas: Marca[];
}

const LOG_MIN = -15;
const MARCOS = [
  { log: 0, texto: "comum", sempre: true },
  { log: -2, texto: "1 em 100", sempre: false },
  { log: -4, texto: "1 em 10 mil", sempre: false },
  { log: -6, texto: "1 em 1 milhão", sempre: true },
  { log: -9, texto: "1 em 1 bilhão", sempre: false },
  { log: -12, texto: "1 em 1 trilhão", sempre: true },
];

export function posicao(p: number): number {
  const l = p <= 0 ? LOG_MIN : Math.max(LOG_MIN, Math.min(0, Math.log10(p)));
  return (l / LOG_MIN) * 100;
}

function MarcaRegua({ m, faixa }: { m: Marca; faixa: string }) {
  const x = posicao(m.p);
  const conteudo = (
    <>
      <span className="bg-anomalia block h-full w-[3px] rounded-full ring-2 ring-[var(--superficie)] transition-transform group-hover:scale-y-125 group-focus-visible:scale-y-125" />
      <span
        role="tooltip"
        className={`bg-tinta text-plano pointer-events-none absolute bottom-full z-10 mb-2 hidden w-max max-w-64 rounded px-2 py-1 text-xs group-hover:block group-focus-visible:block ${
          x > 70 ? "right-0" : "left-0"
        }`}
      >
        {m.rotulo}
        <span className="num block opacity-80">p = {pValor(m.p)}</span>
      </span>
    </>
  );
  const classe =
    "group absolute top-1 bottom-1 -ml-[5px] flex w-[13px] justify-center";
  const estilo = { left: `${x}%` };
  const rotulo = `${faixa}: ${m.rotulo}, p ${pValor(m.p)}`;
  return m.href ? (
    <Link href={m.href} className={classe} style={estilo} aria-label={rotulo}>
      {conteudo}
    </Link>
  ) : (
    <span className={classe} style={estilo} aria-label={rotulo} tabIndex={0}>
      {conteudo}
    </span>
  );
}

export function ReguaRaridade({
  faixas,
  compacta = false,
}: {
  faixas: Faixa[];
  compacta?: boolean;
}) {
  return (
    <figure className="w-full">
      <div
        className={
          compacta
            ? ""
            : "grid grid-cols-1 gap-x-3 sm:grid-cols-[minmax(5.5rem,auto)_1fr]"
        }
      >
        {faixas.map((f) => (
          <div key={f.nome} className="contents">
            {!compacta && (
              <div className="text-tinta-2 mt-2 flex items-center text-xs leading-tight sm:mt-0 sm:justify-end sm:text-right">
                {f.nome}
                <span className="num text-tinta-3 ml-1.5">
                  {f.marcas.length}
                </span>
              </div>
            )}
            <div
              className={`border-linha relative border-b ${compacta ? "h-7" : "h-9"}`}
              style={{
                backgroundImage:
                  "repeating-linear-gradient(to right, var(--linha) 0 1px, transparent 1px 100%)",
                backgroundSize: `${100 / 15}% 100%`,
              }}
            >
              {f.marcas.length === 0 && !compacta && (
                <span className="text-tinta-3 absolute inset-y-0 left-2 flex items-center text-xs">
                  sem alarmes
                </span>
              )}
              {f.marcas.map((m) => (
                <MarcaRegua key={m.id} m={m} faixa={f.nome} />
              ))}
            </div>
          </div>
        ))}
        {!compacta && <div className="hidden sm:block" />}
        <div className="text-tinta-3 relative mt-1 h-5 text-[11px]">
          {MARCOS.map((mk) => (
            <span
              key={mk.log}
              className={`absolute whitespace-nowrap ${mk.sempre ? "" : compacta ? "hidden" : "hidden md:inline"}`}
              style={{
                left: `${(mk.log / LOG_MIN) * 100}%`,
                transform: mk.log === 0 ? "none" : "translateX(-50%)",
              }}
            >
              {mk.texto}
            </span>
          ))}
        </div>
      </div>
      {!compacta && (
        <figcaption className="text-tinta-3 mt-3 text-xs">
          Escala logarítmica. Cada marca é um alarme estatístico; quanto mais à
          direita, menor a chance de o padrão surgir por acaso. Raridade não é
          prova de irregularidade.
        </figcaption>
      )}
    </figure>
  );
}
