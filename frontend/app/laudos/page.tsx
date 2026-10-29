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
  th,
} from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { dataHora } from "@/lib/formato";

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
        sobre="Os resultados estatísticos explicados em texto"
        titulo="Laudos"
      >
        <p>
          O laudo explica em texto corrido os resultados que o sistema já
          calculou. A redação não faz contas: cada número do texto é conferido
          automaticamente contra o relatório estatístico, e o laudo mostra se
          passou nessa verificação.
        </p>
      </Cabecalho>

      <Painel
        titulo="Novo laudo"
        className="mb-6"
        explicacao="Escolha o recorte (Brasil, UF, município ou zona) e gere um laudo: um texto que explica, em linguagem simples, os resultados estatísticos daquele recorte. A geração pode levar alguns minutos."
      >
        <FormLaudo ufs={ufs.ok ? ufs.dados : []} />
      </Painel>

      <Painel
        titulo="Laudos gerados"
        explicacao="Laudos já produzidos, do mais recente ao mais antigo, com o recorte, a situação e se o texto passou na conferência automática dos números. Clique num laudo para lê-lo."
      >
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
                </tr>
              ))}
            </tbody>
          </Tabela>
        )}
      </Painel>
    </>
  );
}
