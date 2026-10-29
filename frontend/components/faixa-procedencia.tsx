import type { Meta } from "@/lib/tipos";
import { dataHora, numero } from "@/lib/formato";

/**
 * Cabeçalho de procedência, como o topo de um boletim de urna: de onde vêm os
 * dados, qual arquivo (hash) e qual execução estatística está sendo exibida.
 */
export function FaixaProcedencia({ meta }: { meta: Meta | null }) {
  if (!meta) {
    return (
      <div
        className="bg-anomalia-fundo text-anomalia-texto px-4 py-2 text-sm md:px-8"
        role="alert"
      >
        API indisponível. Inicie o back-end com{" "}
        <code className="num">make api</code>.
      </div>
    );
  }
  const votos = meta.cargas.find((c) => c.tabela === "raw_votacao_secao");
  const sintetico = meta.fonte_dados === "sintetico";
  return (
    <>
      {sintetico && (
        <div
          className="bg-aviso px-4 py-2 text-sm font-medium text-[#14212b] md:px-8"
          role="note"
        >
          Dados sintéticos com anomalias plantadas para teste. Nada aqui
          descreve a eleição real.
        </div>
      )}
      <div className="border-linha text-tinta-3 flex flex-wrap gap-x-5 gap-y-1 border-b px-4 py-2 text-xs md:px-8">
        <span>
          Fonte{" "}
          <b className="text-tinta-2 font-medium">
            {sintetico ? "sintética" : "TSE, dados abertos"}
          </b>
        </span>
        {votos && (
          <span className="num" title={votos.sha256_zip}>
            {votos.arquivo_zip} · sha256 {votos.sha256_zip.slice(0, 12)}…
          </span>
        )}
        {meta.secoes !== null && (
          <span className="num">{numero(meta.secoes)} seções</span>
        )}
        {meta.ultima_execucao ? (
          <span className="num">
            execução {meta.ultima_execucao.id} ·{" "}
            {dataHora(meta.ultima_execucao.concluida_em)}
          </span>
        ) : (
          <span>Estatística ainda não executada (make stats)</span>
        )}
      </div>
    </>
  );
}
