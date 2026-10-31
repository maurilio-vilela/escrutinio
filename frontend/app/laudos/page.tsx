import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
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
import { ComoFunciona, TabelaExplicativa } from "@/components/como-funciona";
import { api, tentar } from "@/lib/api";
import { dataHora } from "@/lib/formato";

export const metadata: Metadata = pagina(
  "Laudos",
  "Laudos estatísticos do Brasil e de cada estado, com cada número conferido no relatório de origem. Leitura e download em PDF.",
);
export const dynamic = "force-dynamic";

export default async function PaginaLaudos() {
  const [laudos, ufs, meta] = await Promise.all([
    tentar(api.laudos()),
    tentar(api.ufs()),
    tentar(api.meta()),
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
          Um texto que explica, em linguagem de quem não é estatístico, os
          resultados que o sistema já calculou para o recorte escolhido.
        </p>
      </Cabecalho>

      <ComoFunciona titulo="Como funciona o laudo">
        <section>
          <h3>O que é</h3>
          <p>
            O laudo traduz em texto corrido os resultados estatísticos de um
            recorte (o Brasil inteiro, uma UF, um município ou uma zona). Ele
            não faz análise nova: organiza e explica o que os módulos de
            dígitos, repetições, variações entre turnos e comparativo já
            encontraram, para quem não quer ler tabelas e p-values.
          </p>
        </section>
        <section>
          <h3>Como é produzido</h3>
          <ol>
            <li>
              O sistema monta o <b>relatório estatístico</b> do recorte, com
              todos os números já calculados: os alarmes de cada módulo, com a
              raridade e as explicações possíveis de cada um; as repetições no
              Brasil; e o comparativo entre turnos com a origem dos votos.
            </li>
            <li>
              A redação recebe esse relatório com regras rígidas. Ela{" "}
              <b>não faz contas</b>: só pode usar números que já estão no
              relatório. E não pode afirmar fraude; deve falar em “padrão raro”
              e “merece verificação”.
            </li>
            <li>
              Um <b>verificador automático</b> confere o texto: todo número
              citado precisa existir no relatório, e frases conclusivas (como
              “houve fraude”) são barradas.
            </li>
            <li>
              Se o texto falhar, ele é reescrito. Cada laudo mostra o selo{" "}
              <b>“✓ números conferidos”</b> ou o aviso{" "}
              <b>“▲ números não conferidos”</b>.
            </li>
          </ol>
        </section>
        <section>
          <h3>O que o texto traz</h3>
          <TabelaExplicativa
            cabecalho={["Seção", "Conteúdo"]}
            linhas={[
              ["Resumo", "O essencial em poucas frases."],
              [
                "Escopo e dados",
                "O recorte analisado, quantas seções e a fonte (TSE).",
              ],
              [
                "Achados",
                "Último dígito, repetições por zona, mesmo número de votos no Brasil e variações entre turnos.",
              ],
              [
                "De onde vieram os votos do 2º turno",
                "O balanço exato das fontes e a estimativa por candidato, separando o que é contagem do que é estimativa.",
              ],
              [
                "Explicações alternativas",
                "Causas comuns e legítimas para cada padrão encontrado.",
              ],
              [
                "Próximos passos",
                "O que conferir: boletim de urna, ata da seção, contexto local.",
              ],
              ["Ressalvas", "Os limites do método."],
            ]}
          />
        </section>
        <section>
          <h3>Para que serve</h3>
          <p>
            Para jornalistas, auditores e cidadãos entenderem os resultados e
            compartilharem um documento (cada laudo pode ser baixado em
            Markdown). O laudo aponta <b>onde olhar, não o que concluir</b>:
            cada achado é um ponto de verificação no boletim de urna, nunca
            prova de irregularidade.
          </p>
        </section>
      </ComoFunciona>

      {meta.ok && meta.dados.geracao_laudo_aberta && (
        <Painel
          titulo="Novo laudo"
          className="mb-6"
          explicacao="Escolha o recorte (Brasil, UF, município ou zona) e gere um laudo: um texto que explica, em linguagem simples, os resultados estatísticos daquele recorte. A geração pode levar alguns minutos."
        >
          <FormLaudo ufs={ufs.ok ? ufs.dados : []} />
        </Painel>
      )}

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
