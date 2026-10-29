import Link from "next/link";
import type { Metadata } from "next";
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
import { api, tentar } from "@/lib/api";
import { NOMES_SITUACAO, nomeCurto, numero } from "@/lib/formato";
import type { Candidato, ComparativoSecao } from "@/lib/tipos";
import { corPartido, rotuloCandidato } from "@/lib/votos";

export const metadata: Metadata = { title: "Comparativo entre turnos" };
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
      <span className="font-medium">{sinal(d)}</span>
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
        {municipios?.ok && (
          <Campo rotulo="Município">
            <Selecao
              nome="municipio"
              valor={municipio ? String(municipio) : undefined}
              opcoes={municipios.dados.map((m) => ({
                valor: String(m.cd_municipio),
                rotulo: nomeCurto(m.nm_municipio),
              }))}
            />
          </Campo>
        )}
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
        <Painel titulo="Totais do recorte" className="mb-6">
          <Tabela legenda="Totais nos dois turnos" compacta>
            <thead>
              <tr>
                <th className={th}></th>
                <th className={thNum}>1º turno</th>
                <th className={thNum}>2º turno</th>
                <th className={thNum}>Diferença</th>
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

function TabelaSecoes({
  itens,
  finalistas,
  outros,
}: {
  itens: ComparativoSecao[];
  finalistas: Candidato[];
  outros: Candidato[];
}) {
  const voto = (s: ComparativoSecao, nr: number) =>
    s.candidatos.find((c) => c.nr_votavel === nr);
  return (
    <Tabela legenda="Comparativo por seção">
      <thead>
        <tr>
          <th className={th}>Seção</th>
          <th className={thNum}>Abstenções</th>
          <th className={thNum}>Brancos</th>
          <th className={thNum}>Nulos</th>
          {finalistas.map((c) => (
            <th key={c.nr_votavel} className={thNum}>
              <span style={{ color: corPartido(c.sg_partido) }} aria-hidden>
                ●{" "}
              </span>
              {rotuloCandidato(c)}
            </th>
          ))}
          <th className={thNum}>Demais (1º)</th>
          {outros.map((c) => (
            <th key={c.nr_votavel} className={thNum}>
              {rotuloCandidato(c)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {itens.map((s) => (
          <tr key={`${s.sg_uf}-${s.cd_municipio}-${s.nr_zona}-${s.nr_secao}`}>
            <td className={td}>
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
