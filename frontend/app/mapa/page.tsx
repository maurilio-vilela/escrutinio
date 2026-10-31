import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { AbasMapa } from "@/components/abas-mapa";
import { hrefCom, param } from "@/components/filtros";
import {
  MapaCoropletico,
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
import { LIMITES_MUNICIPIO, LIMITES_UF, projetar } from "@/lib/mapa";
import { nomeCurto, numero, z } from "@/lib/formato";
import type { ContagemRegiao } from "@/lib/tipos";

export const metadata: Metadata = pagina(
  "Mapa",
  "Mapa dos alarmes estatísticos por estado e município.",
);
export const dynamic = "force-dynamic";

const METRICAS = {
  total: {
    rotulo: "Alarmes (todos os módulos)",
    valor: (c: ContagemRegiao) => c.total_anomalias,
  },
  deltas: {
    rotulo: "Seções com variação extrema",
    valor: (c: ContagemRegiao) => c.secoes_com_anomalia_delta,
  },
  repeticoes: {
    rotulo: "Clusters de repetição",
    valor: (c: ContagemRegiao) => c.anomalias_repeticoes,
  },
  digitos: {
    rotulo: "Alarmes de último dígito",
    valor: (c: ContagemRegiao) => c.anomalias_digitos,
  },
} as const;
type Metrica = keyof typeof METRICAS;

function linhas(c: ContagemRegiao): string[] {
  return [
    `${numero(c.n_secoes)} seções`,
    `${c.anomalias_digitos} dígitos · ${c.anomalias_repeticoes} repetições`,
    `${c.secoes_com_anomalia_delta} seções com variação${c.max_z_delta ? ` (maior |z| ${z(c.max_z_delta)})` : ""}`,
  ];
}

type SP = Promise<Record<string, string | string[] | undefined>>;

export default async function PaginaMapa({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const uf = param(sp, "uf");
  const pedida = param(sp, "metrica") ?? "";
  // Object.hasOwn: "constructor" e afins não contam como métrica.
  const metrica: Metrica = Object.hasOwn(METRICAS, pedida)
    ? (pedida as Metrica)
    : "total";
  const m = METRICAS[metrica];

  const [malha, contagens] = await Promise.all([
    tentar(uf ? api.geoMunicipios(uf) : api.geoUfs()),
    tentar(uf ? api.mapaMunicipios(uf) : api.mapaUfs()),
  ]);

  const titulo = uf
    ? uf === "ZZ"
      ? "Exterior"
      : `Municípios de ${uf}`
    : "Brasil por UF";

  return (
    <>
      <Cabecalho sobre="Distribuição geográfica dos alarmes" titulo={titulo}>
        <p>
          Cor mais forte, mais alarmes. A cor mostra contagem, não gravidade: um
          único alarme muito raro pesa o mesmo que um comum. Passe o mouse ou
          use Tab para ver os números; clique para detalhar.
        </p>
      </Cabecalho>
      <AbasMapa atual="alarmes" uf={uf} />

      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
        {uf && (
          <Link
            href={hrefCom("/mapa", { metrica })}
            className="text-serie-1 mr-2"
          >
            ← Brasil
          </Link>
        )}
        {(Object.keys(METRICAS) as Metrica[]).map((k) => (
          <Link
            key={k}
            href={hrefCom("/mapa", {
              uf,
              metrica: k === "total" ? undefined : k,
            })}
            aria-current={k === metrica ? "true" : undefined}
            className={`rounded border px-2.5 py-1 ${k === metrica ? "border-tinta bg-tinta text-plano" : "border-linha text-tinta-2 hover:text-tinta"}`}
          >
            {METRICAS[k].rotulo}
          </Link>
        ))}
      </div>

      {!contagens.ok ? (
        <Erro mensagem={contagens.erro} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_26rem]">
          <Painel
            titulo="Mapa"
            explicacao={`Cada ${uf ? "município" : "UF"} é pintado pela quantidade de alarmes da métrica escolhida acima: quanto mais escuro, mais alarmes. A cor mostra contagem, não gravidade. Passe o mouse para ver os números e clique para detalhar.`}
          >
            {!malha.ok ? (
              <Erro
                mensagem={`Mapa indisponível: ${malha.erro} A tabela ao lado traz os mesmos números.`}
              />
            ) : (
              <>
                <MapaCoropletico
                  areas={projetar(malha.dados, (p) =>
                    uf
                      ? p.cd_municipio_tse != null
                        ? String(p.cd_municipio_tse)
                        : null
                      : p.sg_uf,
                  )}
                  rotuloMetrica={m.rotulo}
                  limites={uf ? LIMITES_MUNICIPIO : LIMITES_UF}
                  valores={Object.fromEntries(
                    contagens.dados.map((c): [string, ValorArea] => [
                      uf ? String(c.cd_municipio) : c.sg_uf,
                      {
                        valor: m.valor(c),
                        linhas: linhas(c),
                        href: uf
                          ? `/deltas?uf=${c.sg_uf}&municipio=${c.cd_municipio}`
                          : hrefCom("/mapa", {
                              uf: c.sg_uf,
                              metrica:
                                metrica === "total" ? undefined : metrica,
                            }),
                      },
                    ]),
                  )}
                />
                {malha.dados.correspondencia &&
                  malha.dados.correspondencia.tse_sem_par.length > 0 && (
                    <p className="text-tinta-3 mt-2 text-xs">
                      Sem correspondência no mapa do IBGE:{" "}
                      {malha.dados.correspondencia.tse_sem_par
                        .map(nomeCurto)
                        .join(", ")}
                      .
                    </p>
                  )}
              </>
            )}
          </Painel>
          <Painel
            titulo={uf ? "Municípios com alarmes" : "UFs"}
            explicacao={`Os mesmos números do mapa, em lista: seções de cada ${uf ? "município" : "UF"} e quantos alarmes da métrica escolhida apareceram. ${uf ? "Só aparecem municípios com ao menos um alarme." : ""} Clique no título de uma coluna para ordenar.`}
          >
            <TabelaRegioes regioes={contagens.dados} uf={uf} valor={m.valor} />
          </Painel>
        </div>
      )}
    </>
  );
}

function TabelaRegioes({
  regioes,
  uf,
  valor,
}: {
  regioes: ContagemRegiao[];
  uf?: string;
  valor: (c: ContagemRegiao) => number;
}) {
  const lista = [...regioes]
    .filter((c) => !uf || valor(c) > 0)
    .sort((a, b) => valor(b) - valor(a));
  if (lista.length === 0)
    return <Vazio>Nenhum município desta UF tem alarmes nesta métrica.</Vazio>;
  return (
    <Tabela legenda="Contagens por região" compacta>
      <thead>
        <tr>
          <th className={th}>{uf ? "Município" : "UF"}</th>
          <th className={thNum}>Seções</th>
          <th className={thNum}>Alarmes</th>
        </tr>
      </thead>
      <tbody>
        {lista.slice(0, 40).map((c) => (
          <tr key={`${c.sg_uf}-${c.cd_municipio}`}>
            <td className={td}>
              <Link
                className="hover:text-serie-1"
                href={
                  uf
                    ? `/deltas?uf=${c.sg_uf}&municipio=${c.cd_municipio}`
                    : `/mapa?uf=${c.sg_uf}`
                }
              >
                {uf
                  ? nomeCurto(c.nm_municipio)
                  : c.sg_uf === "ZZ"
                    ? "Exterior"
                    : c.sg_uf}
              </Link>
            </td>
            <td className={tdNum}>{numero(c.n_secoes)}</td>
            <td className={tdNum}>{valor(c) || "·"}</td>
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}
