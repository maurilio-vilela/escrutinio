import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import {
  BarraFiltros,
  Campo,
  Marcador,
  Selecao,
  classeSelect,
  hrefCom,
  inteiro,
  param,
} from "@/components/filtros";
import { OrigemVotos } from "@/components/origem-votos";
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
import { CampoUfMunicipio } from "@/components/campo-uf-municipio";
import { api, tentar } from "@/lib/api";
import { NOMES_SITUACAO, nomeCurto, numero } from "@/lib/formato";
import type { Candidato, ComparativoSecao } from "@/lib/tipos";
import { corPartido, rotuloCandidato } from "@/lib/votos";

export const metadata: Metadata = pagina(
  "Comparativo entre turnos",
  "Abstenções, brancos, nulos e votos dos finalistas comparados entre o 1º e o 2º turno.",
);
export const dynamic = "force-dynamic";

type SP = Promise<Record<string, string | string[] | undefined>>;

const METRICAS = [
  { chave: "abstencoes", rotulo: "Abstenções" },
  { chave: "brancos", rotulo: "Brancos" },
  { chave: "nulos", rotulo: "Nulos" },
  { chave: "comparecimento", rotulo: "Comparecimento" },
] as const;

function sinal(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return `${v > 0 ? "+" : ""}${numero(v)}`;
}

/** Célula "1º → 2º" com a diferença em destaque. */
function Par({
  t1,
  t2,
  d,
}: {
  t1: number | null | undefined;
  t2: number | null | undefined;
  d: number | null | undefined;
}) {
  return (
    <>
      <span className="text-tinta-3 block text-[11px] whitespace-nowrap">
        {numero(t1)} → {numero(t2)}
      </span>
      <span className="font-medium" data-filtro={d ?? ""}>
        {sinal(d)}
      </span>
    </>
  );
}

export default async function PaginaComparativo({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const uf = param(sp, "uf");
  const municipio = inteiro(param(sp, "municipio"));
  const zona = inteiro(param(sp, "zona"));
  const situacao = param(sp, "situacao");
  const ordenar = param(sp, "ordenar") ?? "secao";
  const direcao = param(sp, "direcao") ?? "abs";
  const todos = param(sp, "todos") === "true";
  const cursor = param(sp, "cursor");
  const filtros = { uf, municipio, zona, situacao };

  const [ufs, municipios, cands, resumo, origem, secoes] = await Promise.all([
    tentar(api.ufs()),
    uf ? tentar(api.municipios(uf)) : Promise.resolve(null),
    tentar(api.candidatos(1)),
    tentar(api.comparativoResumo(filtros)),
    tentar(api.origemVotos({ uf, municipio, zona })),
    tentar(
      api.comparativoSecoes({
        ...filtros,
        ordenar,
        direcao,
        limite: 50,
        cursor,
      }),
    ),
  ]);
  if (!cands.ok) return <Erro mensagem={cands.erro} />;
  const candidatos = cands.dados.filter((c) => c.tipo === "candidato");
  const porNr = new Map(candidatos.map((c) => [c.nr_votavel, c]));
  const finalistas = candidatos.filter((c) => c.finalista);
  const outros = candidatos.filter((c) => !c.finalista);
  const nomeMun = municipios?.ok
    ? municipios.dados.find((m) => m.cd_municipio === municipio)?.nm_municipio
    : undefined;
  const escopo = zona
    ? `zona ${zona} de ${uf}`
    : municipio
      ? `${nomeCurto(nomeMun)}/${uf}`
      : uf
        ? uf === "ZZ"
          ? "exterior"
          : uf
        : "Brasil";

  const exportar = hrefCom("/api/comparativo/secoes.csv", {
    ...filtros,
    ordenar,
    direcao,
  });

  return (
    <>
      <Cabecalho
        sobre="1º turno contra 2º turno, seção por seção"
        titulo={`Comparativo entre turnos: ${escopo}`}
      >
        <p>
          Todas as seções entram, e os totais batem com os oficiais. Para cada
          seção: abstenções, brancos, nulos e votos de cada candidato nos dois
          turnos e a diferença. Quem não foi ao 2º turno aparece com 0 nele.
          Esta página é descritiva: não gera alarmes.
        </p>
      </Cabecalho>

      <BarraFiltros acao="/comparativo">
        <CampoUfMunicipio
          ufs={ufs.ok ? ufs.dados : []}
          uf={uf}
          municipio={municipio}
          municipiosIniciais={municipios?.ok ? municipios.dados : []}
        />
        {uf && (
          <Campo rotulo="Zona">
            <input
              name="zona"
              type="number"
              min={1}
              defaultValue={zona}
              className={`${classeSelect} w-24`}
            />
          </Campo>
        )}
        <Campo rotulo="Situação da seção">
          <Selecao
            nome="situacao"
            valor={situacao}
            vazio="Todas"
            opcoes={Object.entries(NOMES_SITUACAO).map(([v, r]) => ({
              valor: v,
              rotulo: r,
            }))}
          />
        </Campo>
        <Campo rotulo="Ordenar por diferença de">
          <Selecao
            nome="ordenar"
            valor={ordenar}
            vazio={null}
            opcoes={[
              { valor: "secao", rotulo: "— ordem das seções —" },
              ...METRICAS.map((m) => ({ valor: m.chave, rotulo: m.rotulo })),
              ...candidatos.map((c) => ({
                valor: String(c.nr_votavel),
                rotulo: rotuloCandidato(c),
              })),
            ]}
          />
        </Campo>
        <Campo rotulo="Direção">
          <Selecao
            nome="direcao"
            valor={direcao}
            vazio={null}
            opcoes={[
              { valor: "abs", rotulo: "Maior variação (±)" },
              { valor: "desc", rotulo: "Maior aumento" },
              { valor: "asc", rotulo: "Maior queda" },
            ]}
          />
        </Campo>
        <Marcador nome="todos" rotulo="Todos os candidatos" marcado={todos} />
      </BarraFiltros>

      {resumo.ok ? (
        <Painel
          titulo="Totais do recorte"
          className="mb-6"
          explicacao="Votos de cada candidato, brancos e nulos, e eleitores que se abstiveram, compareceram ou estavam aptos, somando todas as seções do recorte escolhido nos filtros. A diferença é o total do 2º turno menos o do 1º: positiva, cresceu; negativa, diminuiu. Quem não foi ao 2º turno aparece com 0 nele."
        >
          <Tabela legenda="Totais nos dois turnos" compacta>
            <thead>
              <tr>
                <th className={th}>Candidato ou item</th>
                <th className={thNum}>1º turno (votos)</th>
                <th className={thNum}>2º turno (votos)</th>
                <th className={thNum}>Diferença (votos)</th>
              </tr>
            </thead>
            <tbody>
              {resumo.dados.candidatos.map((c) => (
                <tr key={c.nr_votavel}>
                  <td className={td}>
                    <Bolinha c={porNr.get(c.nr_votavel)} />
                    {porNr.get(c.nr_votavel)
                      ? rotuloCandidato(porNr.get(c.nr_votavel) as Candidato)
                      : `nº ${c.nr_votavel}`}
                  </td>
                  <td className={tdNum}>{numero(c.votos_t1)}</td>
                  <td className={tdNum}>{numero(c.votos_t2)}</td>
                  <td className={tdNum}>{sinal(c.delta)}</td>
                </tr>
              ))}
              {(
                [
                  ["brancos", "Brancos"],
                  ["nulos", "Nulos"],
                  ["abstencoes", "Abstenções"],
                  ["comparecimento", "Comparecimento"],
                  ["aptos", "Aptos"],
                ] as const
              ).map(([k, r]) => (
                <tr key={k}>
                  <td className={`${td} text-tinta-2 pl-4`}>{r}</td>
                  <td className={tdNum}>{numero(resumo.dados[k].t1)}</td>
                  <td className={tdNum}>{numero(resumo.dados[k].t2)}</td>
                  <td className={tdNum}>{sinal(resumo.dados[k].delta)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
          <p className="text-tinta-3 mt-2 text-xs">
            {numero(resumo.dados.n_secoes)} seções no recorte,{" "}
            {numero(resumo.dados.n_secoes_comparaveis)} presentes nos dois
            turnos. Diferença = total do 2º turno menos total do 1º.
          </p>
        </Painel>
      ) : (
        <Erro mensagem={resumo.erro} />
      )}

      {origem.ok && (
        <div className="mb-6">
          <OrigemVotos o={origem.dados} />
        </div>
      )}

      <Painel
        titulo="Seção por seção"
        explicacao={
          <>
            Uma linha por seção eleitoral. Em cada célula, a linha de cima
            mostra o 1º turno → 2º turno e o número em destaque é a diferença
            (2º menos 1º). Abstenções contam eleitores que não votaram; as
            demais colunas contam votos. “Demais” são os votos do 1º turno nos
            candidatos que não foram ao 2º. Clique no título de uma coluna para
            ordenar todo o recorte por ela; o botão ao lado baixa todas as
            seções em CSV.
          </>
        }
        acao={
          <a
            href={exportar}
            className="border-linha text-tinta-2 hover:text-tinta rounded border px-2.5 py-1 text-sm"
            download
          >
            Exportar CSV (recorte completo)
          </a>
        }
      >
        {!secoes.ok ? (
          <Erro mensagem={secoes.erro} />
        ) : secoes.dados.itens.length === 0 ? (
          <Vazio>Nenhuma seção neste recorte.</Vazio>
        ) : (
          <>
            <TabelaSecoes
              itens={secoes.dados.itens}
              finalistas={finalistas}
              outros={todos ? outros : []}
              ordenar={ordenar}
              direcao={direcao}
              hrefOrdem={(o, d) =>
                hrefCom("/comparativo", {
                  ...filtros,
                  todos,
                  ordenar: o,
                  direcao: d,
                })
              }
            />
            <Paginacao
              total={secoes.dados.total}
              exibidos={secoes.dados.itens.length}
              proximo={secoes.dados.proximo_cursor}
              montarHref={(c) =>
                hrefCom("/comparativo", {
                  ...filtros,
                  ordenar,
                  direcao,
                  todos,
                  cursor: c ?? undefined,
                })
              }
            />
          </>
        )}
      </Painel>
    </>
  );
}

function Bolinha({ c }: { c?: Candidato }) {
  return (
    <span
      aria-hidden
      className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full align-middle"
      style={{
        background: c?.finalista ? corPartido(c.sg_partido) : "transparent",
      }}
    />
  );
}

/**
 * Cabeçalho que ordena no servidor (vale para o recorte inteiro, não só para
 * a página): 1º clique crescente, 2º decrescente, 3º volta à ordem das seções.
 */
/** Coluna "Seção" fixa à esquerda quando a tabela rola (todos os candidatos). */
const FIXA = "bg-superficie sticky left-0 z-10 pr-3";

function ThOrdem({
  chave,
  ordenar,
  direcao,
  hrefOrdem,
  numerica = true,
  fixa = false,
  children,
}: {
  chave: string;
  fixa?: boolean;
  ordenar: string;
  direcao: string;
  hrefOrdem: (o: string, d: string) => string;
  numerica?: boolean;
  children: React.ReactNode;
}) {
  const ativa = ordenar === chave && direcao !== "abs" ? direcao : null;
  const proximo =
    ativa === null
      ? hrefOrdem(chave, "asc")
      : ativa === "asc"
        ? hrefOrdem(chave, "desc")
        : hrefOrdem("secao", "asc");
  const sentido = numerica
    ? ativa === "asc"
      ? "da menor para a maior diferença"
      : "da maior para a menor diferença"
    : ativa === "asc"
      ? "de A a Z"
      : "de Z a A";
  return (
    <th
      className={`${numerica ? thNum : th} ${fixa ? FIXA : ""}`}
      aria-sort={
        ativa === "asc"
          ? "ascending"
          : ativa === "desc"
            ? "descending"
            : undefined
      }
    >
      <Link
        href={proximo}
        scroll={false}
        title={
          ativa
            ? `Ordenado ${sentido}, no recorte inteiro`
            : "Ordenar o recorte inteiro"
        }
        className="hover:text-tinta"
      >
        {children}
        <span
          className={`ml-1 ${ativa ? "text-tinta" : "opacity-60"}`}
          aria-hidden
        >
          {ativa === "asc" ? "▲" : ativa === "desc" ? "▼" : "↕"}
        </span>
      </Link>
    </th>
  );
}

function TabelaSecoes({
  itens,
  finalistas,
  outros,
  ordenar,
  direcao,
  hrefOrdem,
}: {
  itens: ComparativoSecao[];
  finalistas: Candidato[];
  outros: Candidato[];
  ordenar: string;
  direcao: string;
  hrefOrdem: (o: string, d: string) => string;
}) {
  const voto = (s: ComparativoSecao, nr: number) =>
    s.candidatos.find((c) => c.nr_votavel === nr);
  const o = { ordenar, direcao, hrefOrdem };
  return (
    <Tabela legenda="Comparativo por seção" paginada>
      <thead>
        <tr>
          <ThOrdem chave="secao" numerica={false} fixa {...o}>
            Seção
          </ThOrdem>
          <ThOrdem chave="abstencoes" {...o}>
            Abstenções
          </ThOrdem>
          <ThOrdem chave="brancos" {...o}>
            Brancos
          </ThOrdem>
          <ThOrdem chave="nulos" {...o}>
            Nulos
          </ThOrdem>
          {finalistas.map((c) => (
            <ThOrdem key={c.nr_votavel} chave={String(c.nr_votavel)} {...o}>
              <span style={{ color: corPartido(c.sg_partido) }} aria-hidden>
                ●{" "}
              </span>
              {rotuloCandidato(c)}
            </ThOrdem>
          ))}
          <th className={thNum}>Demais candidatos (votos no 1º)</th>
          {outros.map((c) => (
            <ThOrdem key={c.nr_votavel} chave={String(c.nr_votavel)} {...o}>
              {rotuloCandidato(c)}
            </ThOrdem>
          ))}
        </tr>
      </thead>
      <tbody>
        {itens.map((s) => (
          <tr key={`${s.sg_uf}-${s.cd_municipio}-${s.nr_zona}-${s.nr_secao}`}>
            <td className={`${td} ${FIXA}`}>
              <Link
                className="hover:text-serie-1 whitespace-nowrap"
                href={`/secoes/${s.sg_uf}/${s.cd_municipio}/${s.nr_zona}/${s.nr_secao}`}
              >
                {s.sg_uf} · zona {s.nr_zona} · seção {s.nr_secao}
              </Link>
              <span className="text-tinta-3 block text-xs">
                {nomeCurto(s.nm_municipio)}
                {s.situacao_reconciliacao !== "normal" &&
                  ` · ${NOMES_SITUACAO[s.situacao_reconciliacao] ?? s.situacao_reconciliacao}`}
              </span>
            </td>
            <td className={tdNum}>
              <Par
                t1={s.qt_abstencoes_t1}
                t2={s.qt_abstencoes_t2}
                d={s.delta_abstencoes}
              />
            </td>
            <td className={tdNum}>
              <Par
                t1={s.qt_brancos_t1}
                t2={s.qt_brancos_t2}
                d={s.delta_brancos}
              />
            </td>
            <td className={tdNum}>
              <Par t1={s.qt_nulos_t1} t2={s.qt_nulos_t2} d={s.delta_nulos} />
            </td>
            {finalistas.map((c) => {
              const v = voto(s, c.nr_votavel);
              return (
                <td key={c.nr_votavel} className={tdNum}>
                  <Par t1={v?.votos_t1} t2={v?.votos_t2} d={v?.delta} />
                </td>
              );
            })}
            <td className={tdNum}>{numero(s.votos_outros_t1)}</td>
            {outros.map((c) => {
              const v = voto(s, c.nr_votavel);
              return (
                <td key={c.nr_votavel} className={tdNum}>
                  <Par t1={v?.votos_t1} t2={v?.votos_t2} d={v?.delta} />
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}
