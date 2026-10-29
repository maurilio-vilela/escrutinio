import type { Checagem, ResumoVerificacao, StatusChecagem } from "@/lib/tipos";

const ICONE: Record<
  StatusChecagem,
  { simbolo: string; rotulo: string; cor: string }
> = {
  confere: { simbolo: "✓", rotulo: "confere", cor: "text-conforme-texto" },
  explica: {
    simbolo: "◐",
    rotulo: "explicação nos dados",
    cor: "text-serie-1",
  },
  atencao: { simbolo: "▲", rotulo: "atenção", cor: "text-anomalia-texto" },
  manual: { simbolo: "✎", rotulo: "fora do sistema", cor: "text-tinta-3" },
};

export const NOMES_RESUMO: Record<ResumoVerificacao, string> = {
  atencao: "Pede atenção",
  possivel_explicacao: "Possível explicação nos dados",
  sem_explicacao_nos_dados: "Sem explicação nos dados",
};

export function SeloResumo({ r }: { r: ResumoVerificacao }) {
  const estilo =
    r === "atencao"
      ? "bg-anomalia-fundo text-anomalia-texto"
      : r === "possivel_explicacao"
        ? "bg-superficie-2 text-serie-1"
        : "bg-superficie-2 text-tinta-2";
  return (
    <span
      className={`inline-block rounded px-1.5 py-0.5 text-xs font-medium ${estilo}`}
    >
      {NOMES_RESUMO[r]}
    </span>
  );
}

/** Lista de checagens com ícone e texto (status nunca só por cor). */
export function ListaChecagens({ checagens }: { checagens: Checagem[] }) {
  return (
    <ul className="space-y-2 text-sm">
      {checagens.map((c, i) => {
        const ic = ICONE[c.status];
        return (
          <li key={`${c.codigo}-${i}`} className="flex gap-2">
            <span className={`w-4 shrink-0 text-center ${ic.cor}`} aria-hidden>
              {ic.simbolo}
            </span>
            <span>
              <span className="font-medium">{c.titulo}</span>{" "}
              <span className={`text-xs ${ic.cor}`}>({ic.rotulo})</span>
              <span className="text-tinta-2 block">{c.detalhe}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}
