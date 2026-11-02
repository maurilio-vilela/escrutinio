import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { AbasMapa } from "@/components/abas-mapa";
import { hrefCom, param } from "@/components/filtros";
import {
  MapaCoropletico,
  type ItemLegenda,
  type ValorArea,
} from "@/components/graficos/mapa-coropletico";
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
import { projetar } from "@/lib/mapa";
import { nomeCurto, numero, pct } from "@/lib/formato";
import type {
  ClassePopulacao,
  MunicipioPopulacao,
  UfPopulacao,
} from "@/lib/tipos";

export const metadata: Metadata = pagina(
  "Eleitores e população",
  "Municípios em que os votantes do 2º turno chegaram a 90% ou mais da população do IBGE, ou passaram dela. Mapa e tabela completa.",
);
export const dynamic = "force-dynamic";

type SP = Promise<Record<string, string | string[] | undefined>>;

const FAIXAS: Record<ClassePopulacao, string> = {
  acima: "Mais votantes que habitantes",
  proximo: "95% a 100% da população",
  parecido: "90% a 95% da população",
  abaixo: "Abaixo de 90%",
  sem_populacao: "Sem população do IBGE",
};

/** Cor do município pela razão votantes ÷ população (maior das duas bases).
 * Rampa azul até 90% (faixas comuns); âmbar de atenção de 90% a 100% e
 * laranja de alarme acima da população, visíveis nos dois temas. */
const CLASSES_RAZAO: { ate: number; rotulo: string; cor: string }[] = [
  { ate: 0.7, rotulo: "até 70%", cor: "var(--seq-0)" },
  { ate: 0.8, rotulo: "70–80%", cor: "var(--seq-1)" },
  { ate: 0.9, rotulo: "80–90%", cor: "var(--seq-2)" },
  { ate: 1, rotulo: "90–100%", cor: "var(--aviso)" },
  { ate: Infinity, rotulo: "mais que a população", cor: "var(--anomalia)" },
];
const corRazao = (r: number | null) =>
  r === null
    ? "var(--superficie-2)"
    : (CLASSES_RAZAO.find((c) => r <= c.ate) ?? CLASSES_RAZAO[0]).cor;

/** Cor da UF pela quantidade de municípios com 90% ou mais. */
const CLASSES_UF: { ate: number; rotulo: string; cor: string }[] = [
  { ate: 0, rotulo: "nenhum", cor: "var(--seq-0)" },
  { ate: 5, rotulo: "1–5", cor: "var(--seq-1)" },
  { ate: 15, rotulo: "6–15", cor: "var(--seq-2)" },
  { ate: 40, rotulo: "16–40", cor: "var(--seq-3)" },
  { ate: Infinity, rotulo: "mais de 40", cor: "var(--seq-4)" },
];
const destacados = (u: UfPopulacao) => u.acima + u.proximo + u.parecido;
const corUf = (n: number) =>
  (CLASSES_UF.find((c) => n <= c.ate) ?? CLASSES_UF[0]).cor;

export default async function PaginaPopulacao({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const pedida = param(sp, "uf");
  const uf = pedida && pedida !== "ZZ" ? pedida : undefined;

  const [malha, resumo, lista] = await Promise.all([
    tentar(uf ? api.geoMunicipios(uf) : api.geoUfs()),
    tentar(api.populacaoResumo()),
    tentar(api.populacaoMunicipios(uf)),
  ]);
  if (!resumo.ok) return <Erro mensagem={resumo.erro} />;
  if (!lista.ok) return <Erro mensagem={lista.erro} />;
  const r = resumo.dados;
  const ufResumo = uf ? r.ufs.find((u) => u.sg_uf === uf) : undefined;

  const valores: Record<string, ValorArea> = {};
  if (uf) {
    for (const m of lista.dados) {
      valores[String(m.cd_municipio)] = {
        valor: 1,
        cor: corRazao(m.razao_max),
        linhas: [
          `${numero(m.votantes_t2)} votantes no 2º turno`,
          `${pct(m.razao_censo)} da população do Censo 2022 (${numero(m.pop_censo_2022)})`,
          `${pct(m.razao_estimativa)} da estimativa 2026 (${numero(m.pop_estimada_2026)})`,
          `${numero(m.aptos_t2)} eleitores aptos`,
        ],
        href: hrefCom("/comparativo", {
          uf: m.sg_uf,
          municipio: m.cd_municipio,
        }),
      };
    }
  } else {
    for (const u of r.ufs) {
      const n = destacados(u);
      valores[u.sg_uf] = {
        valor: 1,
        cor: corUf(n),
        linhas: [
          `${n} de ${u.municipios} municípios com 90% ou mais`,
          `${u.acima} com mais votantes que habitantes`,
          `maior razão: ${pct(u.maior_razao)}`,
        ],
        href: hrefCom("/mapa/populacao", { uf: u.sg_uf }),
      };
    }
  }
  const legenda: ItemLegenda[] = (uf ? CLASSES_RAZAO : CLASSES_UF).map((c) => ({
    cor: c.cor,
    rotulo: c.rotulo,
  }));
  const exportar = hrefCom("/api/populacao/municipios.csv", { uf });

  return (
    <>
      <Cabecalho
        sobre="Eleitores e população"
        titulo={uf ? `Municípios de ${uf}` : "Brasil por UF"}
      >
        <p>
          Quantas pessoas votaram no 2º turno em cada município, comparado com a
          população contada pelo IBGE no Censo 2022 e estimada para 2026.
          Destaca os municípios em que os votantes chegaram a 90% da população
          ou passaram dela.
        </p>
      </Cabecalho>
      <AbasMapa atual="populacao" uf={uf} />

      <Painel
        titulo="Como ler"
        explicacao="Por que essa comparação chama atenção e o que ela permite concluir."
      >
        <div className="text-tinta-2 grid gap-3 text-sm md:grid-cols-2">
          <p>
            Num município em que todos os eleitores moram, os votantes ficam bem
            abaixo da população: menores de 16 anos não votam e parte dos
            eleitores se abstém. No Brasil, a mediana é de{" "}
            <strong className="text-tinta num">
              {pct(r.mediana_razao_censo, 0)}
            </strong>{" "}
            da população do Censo. Chegar a 90%, ou passar de 100%, mostra que
            parte dos eleitores tem o título no município sem morar nele.
          </p>
          <p>
            A lei permite votar onde se tem família, imóvel, trabalho ou outro
            vínculo, e a Lei 9.504/97 (art. 92) prevê revisão do eleitorado
            quando ele passa de 80% da população. Esta comparação não gera
            alarme estatístico: ela aponta onde o cadastro de eleitores merece
            revisão. Saber quem são esses eleitores exige o cadastro do TRE, que
            não é público.
          </p>
        </div>
      </Painel>

      <dl className="my-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Destaque
          rotulo="Mais votantes que habitantes"
          valor={uf ? ufResumo?.acima : r.acima}
          forte
        />
        <Destaque
          rotulo="Votantes entre 95% e 100% da população"
          valor={uf ? ufResumo?.proximo : r.proximo}
        />
        <Destaque
          rotulo="Votantes entre 90% e 95% da população"
          valor={uf ? ufResumo?.parecido : r.parecido}
        />
        <Destaque
          rotulo={uf ? "Municípios na UF" : "Municípios comparados"}
          valor={uf ? ufResumo?.municipios : r.municipios}
        />
      </dl>

      <div className="mb-4 flex flex-wrap items-center gap-4 text-sm">
        {uf && (
          <Link href="/mapa/populacao" className="text-serie-1">
            ← Brasil
          </Link>
        )}
        <a href={exportar} className="text-serie-1" download>
          Baixar a tabela (CSV)
        </a>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <Painel
          titulo="Mapa"
          explicacao={
            uf
              ? "Cada município tem a cor da razão entre votantes do 2º turno e população (a maior entre o Censo 2022 e a estimativa 2026). Âmbar: votantes entre 90% e 100% da população; laranja: mais votantes que habitantes. Passe o mouse para ver os números; clique para abrir o comparativo por seção."
              : "Cada UF tem a cor da quantidade de municípios em que os votantes do 2º turno chegaram a 90% ou mais da população. Passe o mouse para ver os números; clique numa UF para ver os municípios."
          }
        >
          {!malha.ok ? (
            <Erro
              mensagem={`Mapa indisponível: ${malha.erro} A tabela abaixo traz os mesmos números.`}
            />
          ) : (
            <MapaCoropletico
              areas={projetar(malha.dados, (p) =>
                uf
                  ? p.cd_municipio_tse != null
                    ? String(p.cd_municipio_tse)
                    : null
                  : p.sg_uf,
              )}
              valores={valores}
              rotuloMetrica={
                uf
                  ? "Votantes do 2º turno ÷ população"
                  : "Municípios com 90% ou mais"
              }
              legenda={legenda}
              semDados="Sem dados"
            />
          )}
        </Painel>
        {uf ? (
          <Painel
            titulo="Os mais altos da UF"
            explicacao="Os dez municípios da UF com a maior razão entre votantes do 2º turno e população. A tabela completa está abaixo."
          >
            <ListaCurta itens={lista.dados.slice(0, 10)} />
          </Painel>
        ) : (
          <Painel
            titulo="UFs"
            explicacao="Quantos municípios de cada UF têm votantes em 90% ou mais da população (≥ 90%) e quantos passam dela (> 100%). Clique no título de uma coluna para ordenar."
            className="lg:max-h-[46rem] lg:overflow-y-auto"
          >
            <TabelaUfs ufs={r.ufs} />
          </Painel>
        )}
      </div>

      <Painel
        titulo={
          uf
            ? `Todos os municípios de ${uf}`
            : "Municípios com votantes em 90% ou mais da população"
        }
        explicacao={`${uf ? "Todos os municípios da UF" : `Os ${numero(lista.dados.length)} municípios do Brasil em que os votantes do 2º turno chegaram a 90% ou mais da população, pelo Censo 2022 ou pela estimativa 2026`}, do maior para o menor. Votos dos finalistas no 2º turno com o percentual dos válidos. Clique no título de uma coluna para ordenar ou filtre pelo nome; clique no município para abrir o comparativo por seção.`}
        className="mt-6"
      >
        <TabelaMunicipios itens={lista.dados} mostrarUf={!uf} />
      </Painel>

      <p className="text-tinta-3 mt-4 text-xs">
        Fontes: TSE, votação por seção do 2º turno (comparecimento); IBGE, Censo
        2022 (população residente, SIDRA 4709) e estimativa da população em 1º
        de julho de 2026 (SIDRA 6579). Municípios do TSE casados aos do IBGE
        pelo nome.
      </p>
    </>
  );
}

function Destaque({
  rotulo,
  valor,
  forte = false,
}: {
  rotulo: string;
  valor: number | undefined;
  forte?: boolean;
}) {
  return (
    <div className="border-linha bg-superficie rounded-md border px-4 py-3">
      <dt className="text-tinta-3 text-xs">{rotulo}</dt>
      <dd
        className={`num mt-1 text-2xl font-semibold ${forte && valor ? "text-anomalia-texto" : ""}`}
      >
        {numero(valor)}
      </dd>
    </div>
  );
}

function TabelaUfs({ ufs }: { ufs: UfPopulacao[] }) {
  const lista = [...ufs].sort((a, b) => destacados(b) - destacados(a));
  return (
    <Tabela legenda="Municípios por UF" compacta>
      <thead>
        <tr>
          <th className={th}>UF</th>
          <th className={thNum}>Municípios</th>
          <th className={thNum}>≥ 90%</th>
          <th className={thNum}>{"> 100%"}</th>
        </tr>
      </thead>
      <tbody>
        {lista.map((u) => (
          <tr key={u.sg_uf}>
            <td className={td}>
              <Link
                href={`/mapa/populacao?uf=${u.sg_uf}`}
                className="hover:text-serie-1"
              >
                {u.sg_uf}
              </Link>
            </td>
            <td className={tdNum}>{numero(u.municipios)}</td>
            <td className={tdNum}>{destacados(u) || "·"}</td>
            <td className={tdNum}>{u.acima || "·"}</td>
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}

function ListaCurta({ itens }: { itens: MunicipioPopulacao[] }) {
  if (itens.length === 0) return <Vazio>Sem municípios nesta UF.</Vazio>;
  return (
    <Tabela legenda="Municípios com maior razão" compacta>
      <thead>
        <tr>
          <th className={th}>Município</th>
          <th className={thNum}>Votantes</th>
          <th className={thNum}>% da população</th>
        </tr>
      </thead>
      <tbody>
        {itens.map((m) => (
          <tr key={m.cd_municipio}>
            <td className={td}>
              <LinkMunicipio m={m} />
            </td>
            <td className={tdNum}>{numero(m.votantes_t2)}</td>
            <td className={tdNum}>{pct(m.razao_max)}</td>
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}

function LinkMunicipio({ m }: { m: MunicipioPopulacao }) {
  return (
    <Link
      href={hrefCom("/comparativo", { uf: m.sg_uf, municipio: m.cd_municipio })}
      className="hover:text-serie-1"
    >
      {nomeCurto(m.nm_municipio)}
    </Link>
  );
}

function TabelaMunicipios({
  itens,
  mostrarUf,
}: {
  itens: MunicipioPopulacao[];
  mostrarUf: boolean;
}) {
  if (itens.length === 0) return <Vazio>Nenhum município neste recorte.</Vazio>;
  // Finalistas na ordem de votos do 1º município (os mesmos em todos).
  const finalistas = itens[0].finalistas.map((f) => ({
    nr: f.nr_votavel,
    rotulo: f.sg_partido ? `${f.nome} (${f.sg_partido})` : f.nome,
  }));
  return (
    <Tabela legenda="Votantes do 2º turno e população por município">
      <thead>
        <tr>
          {mostrarUf && <th className={th}>UF</th>}
          <th className={th}>Município</th>
          <th className={thNum}>População Censo 2022</th>
          <th className={thNum}>População estimada 2026</th>
          <th className={thNum}>Eleitores aptos</th>
          <th className={thNum}>Votantes 2º turno</th>
          <th className={thNum}>% do Censo</th>
          <th className={thNum}>% da estimativa</th>
          <th className={th}>Faixa</th>
          {finalistas.map((f) => (
            <th key={f.nr} className={thNum}>
              {f.rotulo}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {itens.map((m) => (
          <tr key={`${m.sg_uf}-${m.cd_municipio}`}>
            {mostrarUf && <td className={td}>{m.sg_uf}</td>}
            <td className={td}>
              <LinkMunicipio m={m} />
            </td>
            <td className={tdNum}>{numero(m.pop_censo_2022)}</td>
            <td className={tdNum}>{numero(m.pop_estimada_2026)}</td>
            <td className={tdNum}>{numero(m.aptos_t2)}</td>
            <td className={tdNum}>{numero(m.votantes_t2)}</td>
            <td className={tdNum}>{pct(m.razao_censo)}</td>
            <td className={tdNum}>{pct(m.razao_estimativa)}</td>
            <td
              className={`${td} whitespace-nowrap ${m.classe === "acima" ? "text-anomalia-texto font-medium" : "text-tinta-2"}`}
            >
              {FAIXAS[m.classe]}
            </td>
            {finalistas.map((f) => {
              const v = m.finalistas.find((x) => x.nr_votavel === f.nr);
              return (
                <td key={f.nr} className={tdNum}>
                  {v ? `${numero(v.votos)} (${pct(v.share)})` : "—"}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}
