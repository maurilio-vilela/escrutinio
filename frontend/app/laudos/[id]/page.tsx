import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AtualizarEnquanto } from "@/components/atualizar-enquanto";
import { Erro, Painel } from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { NOME_UF, dataHora } from "@/lib/formato";
import { SeloLaudo } from "@/components/selo-laudo";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const r = await tentar(api.laudo(id));
  if (!r.ok) return pagina("Laudo");
  const e = r.dados.escopo;
  const onde =
    e.nivel === "brasil"
      ? "Brasil"
      : e.nivel === "uf" && e.sg_uf
        ? (NOME_UF[e.sg_uf] ?? e.sg_uf)
        : r.dados.escopo_descricao;
  return pagina(
    `Laudo · ${onde}`,
    `Laudo estatístico da votação por seção (${onde}), nas Eleições Presidenciais 2026. Cada número citado foi conferido no relatório de origem.`,
  );
}
export const dynamic = "force-dynamic";

export default async function PaginaLaudo({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const r = await tentar(api.laudo(id));
  if (!r.ok) return <Erro mensagem={r.erro} />;
  const l = r.dados;
  const g = l.grounding;

  return (
    <>
      <AtualizarEnquanto ativo={l.status === "gerando"} />
      <p className="mb-2 text-sm">
        <Link href="/laudos" className="text-serie-1">
          ← Laudos
        </Link>
      </p>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,46rem)_1fr]">
        <article className="border-linha bg-superficie rounded-md border px-5 py-6 md:px-10 md:py-8">
          <p className="text-tinta-3 text-xs tracking-wide uppercase">
            Laudo estatístico · {l.escopo_descricao}
          </p>
          {l.status === "gerando" && (
            <p className="text-tinta-2 mt-6">
              O modelo está redigindo o laudo. Esta página se atualiza sozinha.
            </p>
          )}
          {l.status === "erro" && (
            <div className="mt-4">
              <Erro mensagem="Não foi possível gerar este laudo. Gere um novo em instantes." />
            </div>
          )}
          {l.texto && (
            <div className="laudo mt-2">
              {g && !g.aprovado && (
                <blockquote>
                  Este texto não passou na verificação automática de números.
                  Confira cada valor no relatório de origem antes de usá-lo.
                </blockquote>
              )}
              {/* Imagens saem: o laudo não usa e não carregamos nada externo. */}
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{ img: () => null }}
              >
                {l.texto}
              </ReactMarkdown>
            </div>
          )}
        </article>

        <aside className="flex flex-col gap-4">
          <Painel
            titulo="Verificação"
            explicacao="Conferência automática do texto: todo número citado precisa existir no relatório estatístico, e o texto não pode afirmar fraude. Aqui aparece quantos números foram conferidos e se algo ficou sem lastro."
          >
            <SeloLaudo l={l} />
            {g && (
              <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-sm">
                <dt className="text-tinta-3">Números no texto</dt>
                <dd className="num text-right">{g.numeros_verificados}</dd>
                <dt className="text-tinta-3">Sem lastro no relatório</dt>
                <dd className="num text-right">
                  {g.numeros_sem_lastro.length}
                </dd>
                <dt className="text-tinta-3">Frases conclusivas</dt>
                <dd className="num text-right">
                  {g.frases_conclusivas.length}
                </dd>
                <dt className="text-tinta-3">Tentativas</dt>
                <dd className="num text-right">{l.tentativas}</dd>
              </dl>
            )}
            {g && g.numeros_sem_lastro.length > 0 && (
              <p className="text-anomalia-texto mt-2 text-xs">
                Sem lastro: {g.numeros_sem_lastro.join(", ")}
              </p>
            )}
          </Painel>
          <Painel
            titulo="Procedência"
            explicacao="De onde vem este laudo: qual execução da análise estatística ele descreve, a fonte dos dados e quando foi gerado. O PDF segue o formato de relatório técnico-científico da ABNT (capa, folha de rosto, resumo, sumário, seções numeradas e referências)."
          >
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
              <dt className="text-tinta-3">Execução</dt>
              <dd className="num truncate">{l.execucao_id}</dd>
              <dt className="text-tinta-3">Fonte</dt>
              <dd>{l.fonte === "sintetico" ? "dados sintéticos" : "TSE"}</dd>
              <dt className="text-tinta-3">Criado</dt>
              <dd>{dataHora(l.criado_em)}</dd>
            </dl>
            {l.status === "concluido" && (
              <div className="mt-3 flex flex-wrap gap-2">
                <a
                  href={`/api/laudos/${l.id}/pdf`}
                  download={`laudo_${l.id}.pdf`}
                  className="bg-tinta text-plano rounded px-3 py-1.5 text-sm font-medium hover:opacity-90"
                >
                  Baixar PDF (relatório ABNT)
                </a>
                <a
                  href={`/api/laudos/${l.id}/markdown`}
                  download={`laudo_${l.id}.md`}
                  className="border-linha text-tinta-2 hover:text-tinta rounded border px-3 py-1.5 text-sm"
                >
                  Markdown
                </a>
              </div>
            )}
          </Painel>
          <Painel
            titulo="Ressalvas"
            explicacao="Limites que valem para qualquer leitura deste laudo."
          >
            <ul className="text-tinta-2 list-disc space-y-1 pl-4 text-sm">
              {l.json_entrada.ressalvas.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </Painel>
          <details className="border-linha bg-superficie rounded-md border p-4 text-sm">
            <summary className="cursor-pointer font-semibold">
              JSON enviado ao modelo
            </summary>
            <p className="text-tinta-3 mt-2 text-xs">
              Exatamente o que o modelo recebeu. Todo número do laudo deve
              aparecer aqui.
            </p>
            <pre className="bg-superficie-2 num mt-2 max-h-[32rem] overflow-auto rounded p-3 text-[11px] leading-snug">
              {JSON.stringify(l.json_entrada, null, 2)}
            </pre>
          </details>
        </aside>
      </div>
    </>
  );
}
