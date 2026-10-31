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
import { AbasRepeticoes } from "@/components/abas-repeticoes";
import { api, tentar } from "@/lib/api";
import { nomeCurto, numero, pct, pValor, z } from "@/lib/formato";

export const metadata: Metadata = pagina(
  "Repetições",
  "Grupos de seções com contagens de votos idênticas, e a chance de isso ocorrer por acaso.",
);
export const dynamic = "force-dynamic";

type SP = Promise<Record<string, string | string[] | undefined>>;

export default async function PaginaRepeticoes({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const filtros = {
    turno: inteiro(param(sp, "turno")),
    candidato: inteiro(param(sp, "candidato")),
    uf: param(sp, "uf"),
    zona: inteiro(param(sp, "zona")),
    apenas_anomalias: param(sp, "todos") !== "true",
  };
  const cursor = param(sp, "cursor");
  const [lista, candidatos, ufs] = await Promise.all([
    tentar(api.repeticoes({ ...filtros, limite: 50, cursor })),
    tentar(api.candidatos()),
    tentar(api.ufs()),
  ]);

  return (
    <>
      <Cabecalho
        sobre="Mesmo número exato de votos em várias seções da zona"
        titulo="Repetições concentradas"
      >
        <p>
          Cada linha é uma zona eleitoral em que um candidato teve exatamente o
          mesmo número de votos em mais seções do que o esperado. O esperado vem
          de dois modelos da própria zona (a distribuição de votos da zona e a
          contagem nos valores vizinhos); o padrão do Brasil aparece como
          contexto.
        </p>
      </Cabecalho>
      <AbasRepeticoes atual="zona" />

      <BarraFiltros acao="/repeticoes">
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
        <Campo rotulo="UF">
          <Selecao
            nome="uf"
            valor={filtros.uf}
            opcoes={(ufs.ok ? ufs.dados : []).map((u) => ({
              valor: u.sg_uf,
              rotulo: u.sg_uf === "ZZ" ? "Exterior" : u.sg_uf,
            }))}
          />
        </Campo>
        <Campo rotulo="Zona">
          <input
            name="zona"
            inputMode="numeric"
            defaultValue={filtros.zona ?? ""}
            placeholder="Todas"
            className="border-linha bg-superficie-2 w-24 rounded border px-2 py-1.5 text-sm"
          />
        </Campo>
        <Marcador
          nome="todos"
          rotulo="Incluir casos abaixo do limiar"
          marcado={!filtros.apenas_anomalias}
        />
      </BarraFiltros>

      {!lista.ok ? (
        <Erro mensagem={lista.erro} />
      ) : lista.dados.itens.length === 0 ? (
        <Vazio>
          {filtros.apenas_anomalias
            ? "Nenhum cluster acima do limiar com esses filtros. Marque “Incluir casos abaixo do limiar” para ver os candidatos a cluster."
            : "Nenhuma repetição registrada com esses filtros."}
        </Vazio>
      ) : (
        <Painel
          titulo="Zonas com o mesmo número de votos repetido"
          explicacao="Cada linha é uma zona eleitoral em que um candidato teve exatamente o mesmo número de votos em mais seções do que o esperado. A tabela compara as seções observadas com o valor com o que os modelos esperam e dá a raridade. Clique numa zona para ver as seções."
        >
          <Tabela legenda="Clusters de repetição" paginada>
            <thead>
              <tr>
                <th className={th}>Zona</th>
                <th className={th}>Candidato</th>
                <th className={thNum}>Votos</th>
                <th className={thNum}>Seções</th>
                <th className={thNum}>Esperado na zona</th>
                <th className={thNum}>Esperado pelos vizinhos</th>
                <th className={thNum}>Esperado pelo Brasil</th>
                <th className={thNum}>Densidade</th>
                <th className={thNum}>p</th>
              </tr>
            </thead>
            <tbody>
              {lista.dados.itens.map((r) => (
                <tr key={r.id} className={r.anomalia ? "" : "text-tinta-2"}>
                  <td className={td}>
                    <Link
                      href={`/repeticoes/${r.id}`}
                      className="hover:text-serie-1 font-medium"
                    >
                      {r.nr_zona}/{r.sg_uf}
                    </Link>
                    <span className="text-tinta-3 block text-xs">
                      {nomeCurto(r.nm_municipio_principal)}
                      {r.n_municipios_zona && r.n_municipios_zona > 1
                        ? ` e +${r.n_municipios_zona - 1}`
                        : ""}
                    </span>
                  </td>
                  <td className={td}>
                    {nomeCurto(r.nm_votavel)}
                    <span className="text-tinta-3 block text-xs">
                      {r.nr_turno}º turno
                    </span>
                  </td>
                  <td className={`${tdNum} font-semibold`}>{r.qt_votos}</td>
                  <td
                    className={`${tdNum} ${r.anomalia ? "text-anomalia-texto font-semibold" : ""}`}
                  >
                    {r.obs}
                  </td>
                  <td className={tdNum}>{numero(r.esperado_local, 1)}</td>
                  <td className={tdNum}>{numero(r.esperado_vizinhanca, 1)}</td>
                  <td className={tdNum}>
                    {numero(r.esperado_brasil, 1)}
                    <span className="text-tinta-3 block text-xs">
                      z {z(r.z_brasil)}
                    </span>
                  </td>
                  <td className={tdNum}>{pct(r.densidade)}</td>
                  <td className={tdNum}>{pValor(r.p_combinado)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
          <Paginacao
            total={lista.dados.total}
            exibidos={lista.dados.itens.length}
            proximo={lista.dados.proximo_cursor}
            montarHref={(c) =>
              hrefCom("/repeticoes", {
                ...filtros,
                apenas_anomalias: undefined,
                todos: !filtros.apenas_anomalias,
                cursor: c ?? undefined,
              })
            }
          />
        </Painel>
      )}
    </>
  );
}
