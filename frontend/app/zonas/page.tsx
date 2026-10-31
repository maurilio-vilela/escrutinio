import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { ComoFunciona } from "@/components/como-funciona";
import {
  BarraFiltros,
  Campo,
  Marcador,
  Selecao,
  hrefCom,
  param,
} from "@/components/filtros";
import {
  Cabecalho,
  Erro,
  Painel,
  Paginacao,
  Tabela,
  Vazio,
  td,
  tdNum,
  th,
  thNum,
} from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { nomeCurto, numero, pValor } from "@/lib/formato";
import type { Finalista, ZonaItem } from "@/lib/tipos";

export const metadata: Metadata = pagina(
  "Zonas",
  "Zonas eleitorais ordenadas pela concentração de alarmes estatísticos.",
);
export const dynamic = "force-dynamic";

type SP = Promise<Record<string, string | string[] | undefined>>;

const ORDENS = [
  { valor: "prioridade", rotulo: "Prioridade" },
  { valor: "secoes_com_alarme", rotulo: "Mais seções com alarme" },
  { valor: "n_secoes", rotulo: "Mais seções" },
  { valor: "uf", rotulo: "UF e zona" },
];

function nomeFinalista(f: Finalista[], nr: number | null): string {
  const x = f.find((c) => c.nr_votavel === nr);
  return x ? nomeCurto(x.nome) : `nº ${nr}`;
}

/** Diferença entre observado e esperado, em %, com sinal. */
function excesso(obs: number, esp: number): string {
  if (!esp) return "—";
  const d = (obs / esp - 1) * 100;
  return `${d > 0 ? "+" : ""}${numero(d, 1)}%`;
}

function SelosZona({ z }: { z: ZonaItem }) {
  const selos: string[] = [];
  if (z.alarmes_empate) selos.push("empates de um candidato");
  if (z.alarmes_resultado) selos.push("resultado idêntico");
  if (z.alarmes_repeticao)
    selos.push(
      `${z.alarmes_repeticao} repetiç${z.alarmes_repeticao > 1 ? "ões" : "ão"} por valor`,
    );
  if (z.concentracao) selos.push("concentração de alarmes");
  if (!selos.length)
    return (
      <span className="text-tinta-3 text-xs">· nenhum alarme da zona</span>
    );
  return (
    <span className="flex flex-wrap gap-1">
      {selos.map((s) => (
        <span
          key={s}
          className="bg-anomalia-fundo text-anomalia-texto rounded px-1.5 py-0.5 text-xs font-medium whitespace-nowrap"
        >
          ▲ {s}
        </span>
      ))}
    </span>
  );
}

export default async function PaginaZonas({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const uf = param(sp, "uf");
  const ordem = param(sp, "ordem") ?? "prioridade";
  const apenas = param(sp, "apenas_alarmes") === "true";
  const cursor = param(sp, "cursor");
  const filtros = { uf, ordem, apenas_alarmes: apenas || undefined };

  const [resumo, ufs, lista, grupos] = await Promise.all([
    tentar(api.zonasResumo()),
    tentar(api.ufs()),
    tentar(api.zonas({ ...filtros, limite: 50, cursor })),
    tentar(api.zonasTotaisGrupos({ limite: 8 })),
  ]);
  if (!resumo.ok) return <Erro mensagem={resumo.erro} />;
  const r = resumo.dados;
  if (!r.disponivel || !r.contagens || !r.finalistas) {
    return (
      <>
        <Cabecalho titulo="Análise por zona" />
        <Erro mensagem="A análise por zona destes dados ainda não foi concluída. Volte em instantes." />
      </>
    );
  }
  const fin = r.finalistas;
  const c = r.contagens;
  const cartoes = [
    {
      valor: c.zonas,
      unidade: "zonas",
      texto: `analisadas, com ${numero(c.secoes)} seções.`,
    },
    {
      valor: c.zonas_com_alarme,
      unidade: "com alarme",
      texto:
        "da própria zona: empates, resultado idêntico, repetições ou concentração.",
    },
    {
      valor: c.zonas_empate + c.zonas_resultado,
      unidade: "por empates",
      texto: `${numero(c.zonas_empate)} de um candidato e ${numero(c.zonas_resultado)} de resultado idêntico.`,
    },
    {
      valor: c.zonas_concentracao,
      unidade: "concentrações",
      texto: "zonas com mais seções em alarme do que o seu tamanho explica.",
    },
  ];

  return (
    <>
      <Cabecalho
        sobre="Primeiro a zona, depois a seção"
        titulo="Análise por zona"
      >
        <p>
          A zona eleitoral é a unidade de partida. Em cada uma, o sistema soma
          os sinais de todas as seções: quantas deram exatamente o mesmo número
          de votos a um candidato, quantas deram o mesmo resultado aos dois
          finalistas e quantas já estão em alarme. Padrões pequenos demais para
          aparecer seção a seção podem aparecer quando a zona é vista inteira.
        </p>
      </Cabecalho>

      <ComoFunciona titulo="Como funciona a análise por zona" aberto={false}>
        <section>
          <h3>Por que começar pela zona</h3>
          <p>
            Uma zona com 10 seções dando 99 votos ao mesmo candidato, outras 9
            dando 96 e outras 7 dando 82 é estranha. Mas cada valor, sozinho, se
            perde entre centenas de milhares de testes feitos seção a seção.
            Somando a zona inteira, o padrão aparece. A zona também é a unidade
            de quem administra a eleição no local: cartório, juiz e mesários.
          </p>
        </section>
        <section>
          <h3>O que é testado em cada zona e turno</h3>
          <ul>
            <li>
              <b>Empates de um candidato:</b> pares de seções da zona com
              exatamente o mesmo número de votos para o candidato.
            </li>
            <li>
              <b>Resultado idêntico:</b> pares de seções com os mesmos votos
              para os dois finalistas ao mesmo tempo. Por acaso isso é raro, e é
              o que aparece quando um resultado é copiado de outra seção.
            </li>
            <li>
              <b>Concentração de alarmes:</b> seções com alarme de variação
              entre turnos ou de biometria, contra o esperado pelo tamanho da
              zona.
            </li>
          </ul>
        </section>
        <section>
          <h3>De onde vem o esperado</h3>
          <p>
            Empates acontecem naturalmente: numa zona com 300 seções, várias dão
            o mesmo número de votos a um candidato. O esperado vem da própria
            zona, pelos pares de seções que ficaram a 1 ou 2 votos de distância.
            Se a zona tem muito mais pares exatamente iguais do que pares quase
            iguais, o número exato está concentrado demais. Nas seções com menos
            de 5 votos para o candidato, empates são comuns e elas ficam fora.
          </p>
        </section>
        <section>
          <h3>Como ler</h3>
          <p>
            O alarme exige raridade depois de corrigir pelo número de testes
            (q-value abaixo de 5%). A lista começa pelas zonas com alarme
            próprio e segue pelo menor q-value, então as primeiras zonas sem
            alarme são as mais próximas do limite. Alarme indica onde olhar, não
            prova irregularidade: seções de perfil muito parecido (mesmo local,
            mesmo bairro) empatam mais.
          </p>
        </section>
      </ComoFunciona>

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cartoes.map((k) => (
          <div
            key={k.unidade}
            className="border-linha bg-superficie rounded-md border p-4"
          >
            <span className="flex items-baseline gap-1.5">
              <span className="titulo text-4xl font-bold">
                {numero(k.valor)}
              </span>
              <span className="text-tinta-3 text-sm">{k.unidade}</span>
            </span>
            <span className="text-tinta-2 mt-2 block text-sm">{k.texto}</span>
          </div>
        ))}
      </div>

      {r.testes && r.testes.length > 0 && (
        <Painel
          titulo="Os testes, somados no Brasil"
          explicacao="Para cada critério, a soma de todas as zonas e dos dois turnos: pares de seções exatamente iguais contra o esperado pelos pares quase iguais. Uma diferença pequena no total é normal; o que importa são as zonas que destoam."
          className="mb-6"
        >
          <Tabela legenda="Testes por critério" compacta>
            <thead>
              <tr>
                <th className={th}>Critério</th>
                <th className={thNum}>Zonas × turnos testados</th>
                <th className={thNum}>Pares observados</th>
                <th className={thNum}>Pares esperados</th>
                <th className={thNum}>Diferença</th>
                <th className={thNum}>Alarmes</th>
              </tr>
            </thead>
            <tbody>
              {r.testes.map((t) => (
                <tr key={`${t.criterio}-${t.nr_votavel}`}>
                  <td className={td}>
                    {t.criterio === "resultado"
                      ? "Resultado idêntico dos dois finalistas"
                      : `Empates de ${nomeFinalista(fin, t.nr_votavel)}`}
                  </td>
                  <td className={tdNum}>{numero(t.testes)}</td>
                  <td className={tdNum}>{numero(t.pares_obs)}</td>
                  <td className={tdNum}>{numero(t.pares_esp)}</td>
                  <td className={tdNum}>{excesso(t.pares_obs, t.pares_esp)}</td>
                  <td className={tdNum}>{numero(t.alarmes)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </Painel>
      )}

      <BarraFiltros acao="/zonas">
        <Campo rotulo="UF">
          <Selecao
            nome="uf"
            valor={uf}
            opcoes={(ufs.ok ? ufs.dados : []).map((u) => ({
              valor: u.sg_uf,
              rotulo: u.sg_uf === "ZZ" ? "Exterior" : u.sg_uf,
            }))}
          />
        </Campo>
        <Campo rotulo="Ordem">
          <Selecao nome="ordem" valor={ordem} opcoes={ORDENS} vazio={null} />
        </Campo>
        <Marcador
          nome="apenas_alarmes"
          rotulo="Só zonas com algum alarme"
          marcado={apenas}
        />
      </BarraFiltros>

      <Painel
        titulo="Zonas em ordem de prioridade"
        explicacao={
          <>
            Cada linha é uma zona. “Alarmes da zona” são os testes da zona
            inteira; “seções em alarme” conta as seções com alarme de variação
            ou de biometria, ao lado do esperado pelo tamanho da zona. Votos dos
            finalistas no 2º turno: {nomeFinalista(fin, fin[0]?.nr_votavel)} e{" "}
            {nomeFinalista(fin, fin[1]?.nr_votavel)}. Clique na zona para ver as
            suas seções.
          </>
        }
        className="mb-6"
      >
        {!lista.ok ? (
          <Erro mensagem={lista.erro} />
        ) : lista.dados.itens.length === 0 ? (
          <Vazio>Nenhuma zona com esses filtros.</Vazio>
        ) : (
          <>
            <Tabela legenda="Zonas eleitorais" paginada>
              <thead>
                <tr>
                  <th className={thNum}>#</th>
                  <th className={th}>Zona</th>
                  <th className={thNum}>Seções</th>
                  <th className={thNum}>
                    {nomeFinalista(fin, fin[0]?.nr_votavel)} (2º t.)
                  </th>
                  <th className={thNum}>
                    {nomeFinalista(fin, fin[1]?.nr_votavel)} (2º t.)
                  </th>
                  <th className={th}>Alarmes da zona</th>
                  <th className={thNum}>Seções em alarme / esperado</th>
                  <th className={thNum}>Menor q-value</th>
                </tr>
              </thead>
              <tbody>
                {lista.dados.itens.map((z) => {
                  const val = (z.votos_a_t2 ?? 0) + (z.votos_b_t2 ?? 0);
                  const pctDe = (v: number | null) =>
                    val ? ` (${numero(((v ?? 0) / val) * 100, 1)}%)` : "";
                  return (
                    <tr key={`${z.sg_uf}-${z.nr_zona}`}>
                      <td className={tdNum}>{z.prioridade}</td>
                      <td className={td}>
                        <Link
                          href={`/zonas/${z.sg_uf}/${z.nr_zona}`}
                          className="hover:text-serie-1 font-medium"
                        >
                          Zona {z.nr_zona}/{z.sg_uf}
                        </Link>
                        <span className="text-tinta-3 block text-xs">
                          {nomeCurto(z.nm_municipio_principal)}
                          {z.n_municipios > 1 &&
                            ` e mais ${z.n_municipios - 1} município${z.n_municipios > 2 ? "s" : ""}`}
                        </span>
                      </td>
                      <td className={tdNum}>{numero(z.n_secoes)}</td>
                      <td className={tdNum}>
                        {numero(z.votos_a_t2)}
                        <span className="text-tinta-3">
                          {pctDe(z.votos_a_t2)}
                        </span>
                      </td>
                      <td className={tdNum}>
                        {numero(z.votos_b_t2)}
                        <span className="text-tinta-3">
                          {pctDe(z.votos_b_t2)}
                        </span>
                      </td>
                      <td className={td}>
                        <SelosZona z={z} />
                      </td>
                      <td className={tdNum}>
                        {numero(z.secoes_com_alarme)}
                        <span className="text-tinta-3">
                          {" "}
                          / {numero(z.alarmes_esperados, 2)}
                        </span>
                      </td>
                      <td className={tdNum}>{pValor(z.menor_q)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </Tabela>
            <Paginacao
              total={lista.dados.total}
              exibidos={lista.dados.itens.length}
              proximo={lista.dados.proximo_cursor}
              montarHref={(cur) =>
                hrefCom("/zonas", { ...filtros, cursor: cur ?? undefined })
              }
            />
          </>
        )}
      </Painel>

      {r.totais && r.totais.length > 0 && (
        <Painel
          titulo="Zonas do Brasil com o mesmo total de votos"
          explicacao="Aqui a comparação é entre zonas: quantos pares de zonas do país deram exatamente o mesmo total a um finalista. Com milhares de zonas, alguns empates são esperados; o esperado vem dos pares de zonas com totais a 1 ou 2 votos de distância."
          className="mb-6"
        >
          <Tabela legenda="Zonas com o mesmo total" compacta>
            <thead>
              <tr>
                <th className={th}>Candidato</th>
                <th className={thNum}>Turno</th>
                <th className={thNum}>Zonas</th>
                <th className={thNum}>Pares com o mesmo total</th>
                <th className={thNum}>Esperado</th>
                <th className={thNum}>p-value</th>
              </tr>
            </thead>
            <tbody>
              {r.totais.map((t) => (
                <tr key={`${t.nr_turno}-${t.nr_votavel}`}>
                  <td className={td}>{nomeCurto(t.nm_votavel)}</td>
                  <td className={tdNum}>{t.nr_turno}º</td>
                  <td className={tdNum}>{numero(t.zonas)}</td>
                  <td className={tdNum}>{numero(t.pares_obs)}</td>
                  <td className={tdNum}>{numero(t.pares_esp, 1)}</td>
                  <td className={tdNum}>{pValor(t.p_value)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
          {grupos.ok && grupos.dados.itens.length > 0 && (
            <div className="mt-4">
              <p className="text-tinta-2 mb-2 text-sm">
                Os maiores grupos de zonas com o mesmo total (de{" "}
                {numero(grupos.dados.total)} grupos):
              </p>
              <ul className="text-tinta-2 grid gap-1 text-sm">
                {grupos.dados.itens.map((g) => (
                  <li key={`${g.nr_turno}-${g.nr_votavel}-${g.total}`}>
                    <span className="num font-medium">{numero(g.total)}</span>{" "}
                    votos para {nomeCurto(g.nm_votavel)} no {g.nr_turno}º turno
                    em {g.n_zonas} zonas:{" "}
                    {g.zonas.map((z, i) => (
                      <span key={`${z.sg_uf}-${z.nr_zona}`}>
                        {i > 0 && ", "}
                        <Link
                          href={`/zonas/${z.sg_uf}/${z.nr_zona}`}
                          className="text-serie-1 hover:underline"
                        >
                          {z.nr_zona}/{z.sg_uf}
                        </Link>
                      </span>
                    ))}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Painel>
      )}
    </>
  );
}
