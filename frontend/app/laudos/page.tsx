import Link from "next/link";
import type { Metadata } from "next";
import { AtualizarEnquanto } from "@/components/atualizar-enquanto";
import { FormLaudo } from "@/components/form-laudo";
import { SeloLaudo } from "@/components/selo-laudo";
import {
  Cabecalho,
  Erro,
  Painel,
  Tabela,
  Vazio,
  td,
  tdNum,
  th,
  thNum,
} from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { dataHora, numero } from "@/lib/formato";

export const metadata: Metadata = { title: "Laudos" };
export const dynamic = "force-dynamic";

export default async function PaginaLaudos() {
  const [laudos, ufs] = await Promise.all([
    tentar(api.laudos()),
    tentar(api.ufs()),
  ]);
  const gerando = laudos.ok && laudos.dados.some((l) => l.status === "gerando");
  return (
    <>
      <AtualizarEnquanto ativo={gerando} />
      <Cabecalho
        sobre="Redação por modelo de linguagem, números do motor estatístico"
        titulo="Laudos"
      >
        <p>
          O laudo é redigido por um modelo de linguagem a partir do relatório já
          calculado pelo sistema. O modelo não faz contas: cada número do texto
          é conferido automaticamente contra o relatório, e o laudo mostra se
          passou nessa verificação.
        </p>
      </Cabecalho>

      <Painel titulo="Novo laudo" className="mb-6">
        <FormLaudo ufs={ufs.ok ? ufs.dados : []} />
        <p className="text-tinta-3 mt-3 text-xs">
          Requer a variável ANTHROPIC_API_KEY no .env da API. Um laudo leva de
          30 segundos a alguns minutos.
        </p>
      </Painel>

      <Painel titulo="Laudos gerados">
        {!laudos.ok ? (
          <Erro mensagem={laudos.erro} />
        ) : laudos.dados.length === 0 ? (
          <Vazio>
            Nenhum laudo gerado ainda. Escolha um escopo acima e clique em Gerar
            laudo.
          </Vazio>
        ) : (
          <Tabela legenda="Laudos gerados">
            <thead>
              <tr>
                <th className={th}>Escopo</th>
                <th className={th}>Criado em</th>
                <th className={th}>Situação</th>
                <th className={th}>Modelo</th>
                <th className={thNum}>Tokens (entrada / saída)</th>
              </tr>
            </thead>
            <tbody>
              {laudos.dados.map((l) => (
                <tr key={l.id}>
                  <td className={td}>
                    <Link
                      href={`/laudos/${l.id}`}
                      className="hover:text-serie-1 font-medium"
                    >
                      {l.escopo_descricao}
                    </Link>
                    {l.fonte === "sintetico" && (
                      <span className="text-tinta-3 block text-xs">
                        dados sintéticos
                      </span>
                    )}
                  </td>
                  <td className={td}>{dataHora(l.criado_em)}</td>
                  <td className={td}>
                    <SeloLaudo l={l} />
                  </td>
                  <td className={`${td} num text-xs`}>
                    {l.modelo} · {l.esforco}
                  </td>
                  <td className={tdNum}>
                    {numero(l.tokens_entrada)} / {numero(l.tokens_saida)}
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        )}
      </Painel>
    </>
  );
}
