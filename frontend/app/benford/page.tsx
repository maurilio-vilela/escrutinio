import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import {
  BarraFiltros,
  Campo,
  Marcador,
  Selecao,
  hrefCom,
  inteiro,
  param,
} from "@/components/filtros";
import { GraficoDigitos } from "@/components/graficos/grafico-digitos";
import { ReguaRaridade } from "@/components/regua-raridade";
import {
  Cabecalho,
  Erro,
  Painel,
  Paginacao,
  SeloAnomalia,
  Tabela,
  Vazio,
  td,
  tdNum,
  th,
  thNum,
} from "@/components/ui";
import { CampoUfMunicipio } from "@/components/campo-uf-municipio";
import { ComoFunciona, TabelaExplicativa } from "@/components/como-funciona";
import { api, tentar } from "@/lib/api";
import { NOMES_TESTE, nomeCurto, numero, pct, pValor, z } from "@/lib/formato";
import type { BenfordItem, Teste } from "@/lib/tipos";

export const metadata: Metadata = pagina(
  "Dígitos",
  "Testes de dígitos (último dígito e Benford) sobre os votos de cada seção.",
);
export const dynamic = "force-dynamic";

const EXPLICACAO: Record<Teste, string> = {
  ultimo_digito:
    "Compara o dígito das unidades dos votos (valores a partir de 10) com uma expectativa suave do próprio grupo. Arredondamentos e números inventados aparecem aqui. É o único teste de dígitos que gera alarme.",
  "2bl":
    "Curva de Benford do 2º dígito. Informativa: votos por seção variam em faixa estreita, e quase todo grupo grande se afasta da curva teórica sem que isso indique problema.",
  "1bl":
    "Curva de Benford do 1º dígito. Informativa: o 1º dígito é dominado pelo tamanho típico das seções e não serve como alerta.",
};

const APLICABILIDADE: Record<string, string> = {
  adequada: "Adequada",
  limitada: "Limitada",
  informativa: "Informativa",
  amostra_insuficiente: "Amostra insuficiente",
};

type SP = Promise<Record<string, string | string[] | undefined>>;

export default async function PaginaDigitos({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const teste = (param(sp, "teste") as Teste | undefined) ?? "ultimo_digito";
  const filtros = {
    teste,
    turno: inteiro(param(sp, "turno")),
    nivel: param(sp, "nivel"),
    uf: param(sp, "uf"),
    municipio: inteiro(param(sp, "municipio")),
    candidato: inteiro(param(sp, "candidato")),
    apenas_anomalias: param(sp, "apenas_anomalias") === "true",
    apenas_testaveis: param(sp, "apenas_testaveis") !== "false",
  };
  const cursor = param(sp, "cursor");

  const [lista, candidatos, ufs, municipios, alarmesUd, testadosUd] =
    await Promise.all([
      tentar(api.benford({ ...filtros, limite: 25, cursor })),
      tentar(api.candidatos()),
      tentar(api.ufs()),
      filtros.uf ? tentar(api.municipios(filtros.uf)) : Promise.resolve(null),
      // Para o "Como funciona": alarmes e grupos testados do último dígito.
      tentar(
        api.benford({
          teste: "ultimo_digito",
          apenas_anomalias: true,
          limite: 5,
        }),
      ),
      tentar(
        api.benford({
          teste: "ultimo_digito",
          apenas_testaveis: true,
          limite: 1,
        }),
      ),
    ]);

  const hrefBase = (
    extra: Record<string, string | number | boolean | undefined | null>,
  ) =>
    hrefCom("/benford", {
      ...filtros,
      apenas_testaveis: filtros.apenas_testaveis ? undefined : "false",
      ...extra,
    });

  const selecionado: BenfordItem | undefined = lista.ok
    ? lista.dados.itens[0]
    : undefined;
  const nomesCand = new Map(
    (candidatos.ok ? candidatos.dados : []).map((c) => [
      c.nr_votavel,
      c.nm_votavel,
    ]),
  );

  return (
    <>
      <Cabecalho
        sobre="Testes de dígitos por município e UF"
        titulo="Dígitos dos votos"
      >
        <p>{EXPLICACAO[teste]}</p>
      </Cabecalho>

      <ComoFunciona titulo="Como funciona a análise de dígitos">
        <section>
          <h3>A ideia</h3>
          <p>
            Quando alguém inventa ou ajusta números à mão, os algarismos
            costumam sair com “vícios”: as pessoas preferem terminar em 0 ou 5,
            evitam repetir o mesmo final e espalham os dígitos de um jeito
            “redondo demais”. Contagens reais não têm essas preferências. Esta
            página procura esses vícios nos votos de cada candidato.
          </p>
        </section>
        <section>
          <h3>Último dígito: o teste que gera alarme</h3>
          <ul>
            <li>
              Para um candidato, num turno, em todas as seções de um município
              (ou de uma UF), olhamos o algarismo das unidades dos votos: em 137
              votos, o dígito é 7.
            </li>
            <li>
              Só entram valores a partir de 10 votos e grupos com pelo menos 100
              seções.
            </li>
            <li>
              Numa contagem real, cada final (0 a 9) aparece perto de 10% das
              vezes. O esperado, porém, é calculado a partir da própria
              distribuição de votos do grupo, o que evita falsos alarmes em
              lugares de votação muito pequena.
            </li>
            <li>
              Vira alarme quando duas condições se somam: o desvio é <b>raro</b>{" "}
              mesmo depois da correção para os milhares de grupos testados, e é{" "}
              <b>grande o bastante</b> para importar, não só detectável. Em
              média, até 1 em cada 20 alarmes pode ser acaso.
            </li>
          </ul>
        </section>
        <section>
          <h3>Lei de Benford (1º e 2º dígito): só informativa</h3>
          <p>
            É o teste famoso de fraude contábil, mas{" "}
            <b>não serve para votos por seção</b>: as seções têm tamanhos
            parecidos e os votos ficam numa faixa estreita. Nos dados reais,
            praticamente todos os municípios “reprovariam” sem haver problema
            nenhum. Por isso essas curvas aparecem nas abas ao lado só como
            informação e nunca geram alarme.
          </p>
        </section>
        <section>
          <h3>Como ler esta página</h3>
          <TabelaExplicativa
            cabecalho={["Parte", "O que mostra"]}
            linhas={[
              [
                "Filtros",
                "Nível (município ou UF), UF, município, turno, candidato e se quer ver só alarmes.",
              ],
              [
                "Gráfico",
                "Barras: com que frequência cada dígito final apareceu. Linha tracejada: o esperado. Uma barra que se afasta muito da linha é um padrão raro.",
              ],
              [
                "Tabela de grupos",
                "Cada linha é um candidato, num turno, num lugar: o tamanho do desvio (MAD, comparado com o que o acaso daria), a raridade (p) e o selo de alarme.",
              ],
              [
                "Aplicabilidade",
                "Adequada: o teste vale para o grupo. Limitada: os votos do candidato quase não variam de uma seção para outra (pouquíssimos valores diferentes), então os finais ficam presos a essa faixa estreita e o teste não é confiável; mesmo um p muito pequeno não vira alarme. Amostra insuficiente: menos de 100 seções com voto.",
              ],
            ]}
          />
        </section>
        <section>
          <h3>O que a análise encontrou</h3>
          {alarmesUd.ok && testadosUd.ok ? (
            <p>
              Foram testados {numero(testadosUd.dados.total)} grupos no último
              dígito, com <b>{alarmesUd.dados.total}</b>{" "}
              {alarmesUd.dados.total === 1 ? "alarme" : "alarmes"}
              {alarmesUd.dados.itens.length > 0 && (
                <>
                  :{" "}
                  {alarmesUd.dados.itens
                    .map(
                      (a) =>
                        `${nomeCurto(a.nm_votavel ?? "")} no ${a.nr_turno}º turno em ${
                          a.nm_municipio
                            ? `${nomeCurto(a.nm_municipio)}/${a.sg_uf}`
                            : `UF ${a.sg_uf}`
                        }`,
                    )
                    .join("; ")}
                </>
              )}
              . Um alarme indica que, naquele lugar, os finais dos votos fugiram
              do padrão esperado. Não indica fraude: o próximo passo é conferir
              os boletins dessas seções e considerar as explicações comuns (erro
              de digitação em boletins recuperados, seções muito parecidas entre
              si, simples acaso).
            </p>
          ) : (
            <p>Os números desta análise não puderam ser carregados agora.</p>
          )}
        </section>
        <section>
          <h3>Limite</h3>
          <p>
            O teste de dígitos detecta números inventados ou ajustados à mão.
            Outros tipos de problema ficam a cargo dos demais módulos:
            repetições, variações entre turnos e repetições no Brasil.
          </p>
        </section>
      </ComoFunciona>

      <nav
        aria-label="Testes"
        className="border-linha mb-4 flex gap-1 border-b"
      >
        {(["ultimo_digito", "2bl", "1bl"] as Teste[]).map((t) => (
          <Link
            key={t}
            href={hrefBase({ teste: t, cursor: undefined })}
            aria-current={t === teste ? "page" : undefined}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${
              t === teste
                ? "border-anomalia text-tinta font-medium"
                : "text-tinta-2 hover:text-tinta border-transparent"
            }`}
          >
            {NOMES_TESTE[t]}
          </Link>
        ))}
      </nav>

      <BarraFiltros acao="/benford">
        <input type="hidden" name="teste" value={teste} />
        <Campo rotulo="Turno">
          <Selecao
            nome="turno"
            valor={filtros.turno?.toString()}
            opcoes={[
              { valor: "1", rotulo: "1º turno" },
              { valor: "2", rotulo: "2º turno" },
            ]}
          />
        </Campo>
        <Campo rotulo="Nível">
          <Selecao
            nome="nivel"
            valor={filtros.nivel}
            opcoes={[
              { valor: "municipio", rotulo: "Município" },
              { valor: "uf", rotulo: "UF" },
            ]}
          />
        </Campo>
        <CampoUfMunicipio
          ufs={ufs.ok ? ufs.dados : []}
          uf={filtros.uf}
          municipio={filtros.municipio}
          municipiosIniciais={municipios?.ok ? municipios.dados : []}
        />
        <Campo rotulo="Candidato">
          <Selecao
            nome="candidato"
            valor={filtros.candidato?.toString()}
            opcoes={[
              ...new Map(
                (candidatos.ok ? candidatos.dados : [])
                  .filter((c) => c.tipo === "candidato")
                  .map((c) => [c.nr_votavel, c]),
              ).values(),
            ].map((c) => ({
              valor: String(c.nr_votavel),
              rotulo: `${c.nr_votavel} · ${nomeCurto(c.nm_votavel)}`,
            }))}
          />
        </Campo>
        <Marcador
          nome="apenas_anomalias"
          rotulo="Só alarmes"
          marcado={filtros.apenas_anomalias}
        />
      </BarraFiltros>

      {!lista.ok ? (
        <Erro mensagem={lista.erro} />
      ) : !selecionado ? (
        <Vazio>
          Nenhum grupo com esses filtros. Remova algum filtro ou desmarque “Só
          alarmes”.
        </Vazio>
      ) : (
        <>
          <DetalheGrupo item={selecionado} />
          <Painel
            titulo="Grupos"
            className="mt-6"
            explicacao="Cada linha é um grupo testado: um candidato, num turno, num município ou UF. A tabela mostra quão longe a distribuição de dígitos ficou do esperado e se isso virou alarme. Ordenados por alarme e significância. Grupos com menos de 100 seções com voto aparecem como amostra insuficiente e não são testados. O gráfico acima mostra o primeiro grupo da lista; clique no nome de um lugar para vê-lo no gráfico."
          >
            <Tabela legenda="Grupos testados" paginada>
              <thead>
                <tr>
                  <th className={th}>Grupo</th>
                  <th className={th}>Candidato</th>
                  <th className={thNum}>Turno</th>
                  <th className={thNum}>Obs.</th>
                  <th className={thNum}>MAD</th>
                  <th className={thNum}>MAD pelo acaso</th>
                  <th className={thNum}>p</th>
                  <th className={th}>Aplicabilidade</th>
                  <th className={th}>Situação</th>
                </tr>
              </thead>
              <tbody>
                {lista.dados.itens.map((b) => (
                  <tr
                    key={`${b.nivel}-${b.sg_uf}-${b.cd_municipio}-${b.nr_votavel}-${b.nr_turno}`}
                  >
                    <td className={td}>
                      <Link
                        className="hover:text-serie-1 font-medium"
                        href={hrefCom("/benford", {
                          teste: b.teste,
                          nivel: b.nivel,
                          uf: b.sg_uf,
                          municipio: b.cd_municipio,
                          candidato: b.nr_votavel,
                          turno: b.nr_turno,
                          apenas_testaveis: "false",
                        })}
                      >
                        {b.nm_municipio
                          ? `${nomeCurto(b.nm_municipio)}/${b.sg_uf}`
                          : `UF ${b.sg_uf}`}
                      </Link>
                    </td>
                    <td className={td}>
                      {nomeCurto(b.nm_votavel ?? nomesCand.get(b.nr_votavel))}
                    </td>
                    <td className={tdNum}>{b.nr_turno}º</td>
                    <td className={tdNum}>{numero(b.n_obs)}</td>
                    <td className={tdNum}>{numero(b.mad, 3)}</td>
                    <td className={tdNum}>{numero(b.mad_acaso, 3)}</td>
                    <td className={tdNum}>{pValor(b.p_value)}</td>
                    <td className={td}>{APLICABILIDADE[b.aplicabilidade]}</td>
                    <td className={td}>
                      <SeloAnomalia
                        ativo={b.anomalia}
                        testavel={
                          b.teste === "ultimo_digito" &&
                          b.aplicabilidade === "adequada"
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </Tabela>
            <Paginacao
              total={lista.dados.total}
              exibidos={lista.dados.itens.length}
              proximo={lista.dados.proximo_cursor}
              montarHref={(c) => hrefBase({ cursor: c ?? undefined })}
            />
          </Painel>
        </>
      )}
    </>
  );
}

function DetalheGrupo({ item: b }: { item: BenfordItem }) {
  const dados = b.digitos.map((d, i) => ({
    digito: d,
    observado: b.freq_obs[i],
    esperado: b.freq_esp[i],
    contagem: b.contagens[i],
  }));
  const rotuloEsperado =
    b.teste === "ultimo_digito"
      ? "Esperado (suave do grupo)"
      : "Esperado (Benford)";
  const idx = b.digitos.indexOf(b.digito_maior_desvio);
  return (
    <Painel
      explicacao={
        b.teste === "ultimo_digito"
          ? "O gráfico mostra com que frequência cada dígito final (0 a 9) aparece nos votos deste candidato nas seções do grupo. As barras são o observado; a linha tracejada é o esperado para esse grupo, sem preferência por nenhum dígito. Barras muito acima ou abaixo da linha indicam um padrão raro."
          : "O gráfico compara a frequência de cada dígito (barras) com a curva de Benford (linha tracejada). Votos por seção raramente seguem Benford, por isso este teste é só informativo e não gera alarme."
      }
    >
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 className="titulo text-2xl font-bold">
            {b.nm_municipio
              ? `${nomeCurto(b.nm_municipio)}/${b.sg_uf}`
              : `UF ${b.sg_uf}`}
          </h2>
          <p className="text-tinta-2 text-sm">
            {nomeCurto(b.nm_votavel)} · {b.nr_turno}º turno ·{" "}
            {NOMES_TESTE[b.teste]} · {numero(b.n_obs)} seções com voto
          </p>
        </div>
        <SeloAnomalia
          ativo={b.anomalia}
          testavel={
            b.teste === "ultimo_digito" && b.aplicabilidade === "adequada"
          }
        />
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_17rem]">
        <div>
          <GraficoDigitos dados={dados} rotuloEsperado={rotuloEsperado} />
          {idx >= 0 && (
            <p className="text-tinta-2 mt-2 text-sm">
              Maior desvio no dígito <b>{b.digito_maior_desvio}</b>:{" "}
              {pct(b.freq_obs[idx])} observado contra {pct(b.freq_esp[idx])}{" "}
              esperado.
            </p>
          )}
          <details className="mt-3 text-sm">
            <summary className="text-serie-1 cursor-pointer">
              Ver como tabela
            </summary>
            <Tabela legenda="Frequências por dígito">
              <thead>
                <tr>
                  <th className={th}>Dígito</th>
                  <th className={thNum}>Contagem</th>
                  <th className={thNum}>Observado</th>
                  <th className={thNum}>Esperado</th>
                </tr>
              </thead>
              <tbody>
                {dados.map((d) => (
                  <tr key={d.digito}>
                    <td className={td}>{d.digito}</td>
                    <td className={tdNum}>{numero(d.contagem)}</td>
                    <td className={tdNum}>{pct(d.observado)}</td>
                    <td className={tdNum}>{pct(d.esperado)}</td>
                  </tr>
                ))}
              </tbody>
            </Tabela>
          </details>
        </div>
        <dl className="grid grid-cols-[1fr_auto] content-start gap-x-3 gap-y-2 text-sm">
          <dt className="text-tinta-3">MAD</dt>
          <dd className="num text-right">{numero(b.mad, 4)}</dd>
          <dt className="text-tinta-3">MAD esperado pelo acaso</dt>
          <dd className="num text-right">{numero(b.mad_acaso, 4)}</dd>
          <dt className="text-tinta-3">Qui-quadrado</dt>
          <dd className="num text-right">{numero(b.chi2, 1)}</dd>
          <dt className="text-tinta-3">p-value</dt>
          <dd className="num text-right">{pValor(b.p_value)}</dd>
          <dt className="text-tinta-3">q-value</dt>
          <dd className="num text-right">{pValor(b.q_value)}</dd>
          {b.teste === "2bl" && (
            <>
              <dt className="text-tinta-3">Média do 2º dígito</dt>
              <dd className="num text-right">
                {numero(b.media_digito, 3)} (esperado 4,187)
              </dd>
              <dt className="text-tinta-3">z da média</dt>
              <dd className="num text-right">{z(b.z_media)}</dd>
            </>
          )}
          <dt className="text-tinta-3">Aplicabilidade</dt>
          <dd className="text-right">{APLICABILIDADE[b.aplicabilidade]}</dd>
          {b.p_value !== null && (
            <div className="col-span-2 mt-2">
              <p className="text-tinta-3 mb-1 text-xs">Raridade</p>
              <ReguaRaridade
                compacta
                faixas={[
                  {
                    nome: "Este grupo",
                    marcas: [{ id: "g", p: b.p_value, rotulo: "Este grupo" }],
                  },
                ]}
              />
            </div>
          )}
        </dl>
      </div>
    </Painel>
  );
}
