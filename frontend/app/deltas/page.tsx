import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { BarraFiltros, hrefCom, inteiro, param } from "@/components/filtros";
import {
  DispersaoDeltas,
  type PontoDelta,
} from "@/components/graficos/dispersao-deltas";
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
import {
  NOMES_SITUACAO,
  NOMES_TIPO_DELTA,
  nomeCurto,
  numero,
  pct,
  pp,
  pValor,
  rotuloMetrica,
  z,
} from "@/lib/formato";
import type { DeltaItem, MetricaDelta } from "@/lib/tipos";

export const metadata: Metadata = pagina(
  "Variações entre turnos",
  "Seções em que a votação de um candidato mudou fora do esperado entre o 1º e o 2º turno.",
);
export const dynamic = "force-dynamic";

type SP = Promise<Record<string, string | string[] | undefined>>;

const ehTaxa = (m?: MetricaDelta) => !m || m.unidade === "%";
const hrefSecao = (
  d: Pick<DeltaItem, "sg_uf" | "cd_municipio" | "nr_zona" | "nr_secao">,
) => `/secoes/${d.sg_uf}/${d.cd_municipio}/${d.nr_zona}/${d.nr_secao}`;

function valores(d: DeltaItem, m?: MetricaDelta): string {
  if (ehTaxa(m) && d.tipo === "delta_extremo")
    return `${pct(d.valor_t1)} → ${pct(d.valor_t2)} (${pp(d.delta)})`;
  return `${numero(d.valor_t1)} → ${numero(d.valor_t2)}`;
}

export default async function PaginaDeltas({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const aba = param(sp, "aba") === "agregacoes" ? "agregacoes" : "deltas";
  const uf = param(sp, "uf");
  const municipio = inteiro(param(sp, "municipio"));
  const cursor = param(sp, "cursor");

  const [metricas, ufs, municipios] = await Promise.all([
    tentar(api.metricas()),
    tentar(api.ufs()),
    uf ? tentar(api.municipios(uf)) : Promise.resolve(null),
  ]);
  if (!metricas.ok) return <Erro mensagem={metricas.erro} />;
  const ms = metricas.dados.filter(
    (m) => m.metrica.startsWith("taxa") || m.metrica.startsWith("share"),
  );
  const metrica =
    param(sp, "metrica") ?? (aba === "deltas" ? undefined : undefined);
  const m = ms.find((x) => x.metrica === metrica);

  return (
    <>
      <Cabecalho
        sobre="1º turno contra 2º turno na mesma seção"
        titulo="Variações entre turnos"
      >
        <p>
          Cada seção é comparada com as demais da sua zona (ou do município,
          quando a zona é pequena) pela mediana e pelo desvio absoluto mediano.
          Seções agregadas ou não instaladas ficam numa lista própria e não
          geram alarme.
        </p>
      </Cabecalho>

      <nav
        aria-label="Métricas"
        className="border-linha mb-4 flex flex-wrap gap-1 border-b"
      >
        {[
          { k: undefined, rotulo: "Todas as métricas" },
          ...ms.map((x) => ({ k: x.metrica, rotulo: x.descricao })),
        ].map((t) => {
          const ativo = aba === "deltas" && t.k === metrica;
          return (
            <Link
              key={t.k ?? "todas"}
              href={hrefCom("/deltas", { metrica: t.k, uf, municipio })}
              aria-current={ativo ? "page" : undefined}
              className={`-mb-px border-b-2 px-3 py-2 text-sm ${ativo ? "border-anomalia text-tinta font-medium" : "text-tinta-2 hover:text-tinta border-transparent"}`}
            >
              {rotuloMetrica(t.rotulo)}
            </Link>
          );
        })}
        <Link
          href={hrefCom("/deltas", { aba: "agregacoes", uf, municipio })}
          aria-current={aba === "agregacoes" ? "page" : undefined}
          className={`-mb-px ml-auto border-b-2 px-3 py-2 text-sm ${aba === "agregacoes" ? "border-tinta text-tinta font-medium" : "text-tinta-2 hover:text-tinta border-transparent"}`}
        >
          Prováveis agregações
        </Link>
      </nav>

      <BarraFiltros acao="/deltas">
        {aba === "agregacoes" ? (
          <input type="hidden" name="aba" value="agregacoes" />
        ) : (
          metrica && <input type="hidden" name="metrica" value={metrica} />
        )}
        <CampoUfMunicipio
          ufs={ufs.ok ? ufs.dados : []}
          uf={uf}
          municipio={municipio}
          municipiosIniciais={municipios?.ok ? municipios.dados : []}
        />
      </BarraFiltros>

      {aba === "agregacoes" ? (
        <Agregacoes uf={uf} municipio={municipio} cursor={cursor} />
      ) : (
        <Deltas
          metrica={m}
          metricaId={metrica}
          metricas={ms}
          uf={uf}
          municipio={municipio}
          cursor={cursor}
        />
      )}
    </>
  );
}

async function Deltas({
  metrica,
  metricaId,
  metricas,
  uf,
  municipio,
  cursor,
}: {
  metrica?: MetricaDelta;
  metricaId?: string;
  metricas: MetricaDelta[];
  uf?: string;
  municipio?: number;
  cursor?: string;
}) {
  const filtro = { metrica: metricaId, uf, municipio };
  const [alarmes, nuvem] = await Promise.all([
    tentar(api.deltas({ ...filtro, limite: 50, cursor })),
    metricaId
      ? tentar(api.deltas({ ...filtro, apenas_anomalias: false, limite: 500 }))
      : Promise.resolve(null),
  ]);
  if (!alarmes.ok) return <Erro mensagem={alarmes.erro} />;
  const desc = new Map(metricas.map((x) => [x.metrica, x]));

  const ponto = (d: DeltaItem): PontoDelta => ({
    x: d.delta ?? 0,
    y: d.z_robusto ?? 0,
    rotulo: `Seção ${d.nr_secao}, zona ${d.nr_zona} · ${nomeCurto(d.nm_municipio)}/${d.sg_uf}`,
    valores: valores(d, metrica),
    href: hrefSecao(d),
  });

  return (
    <>
      {nuvem?.ok && metrica && (
        <Painel
          titulo={`${metrica.descricao}: variação contra desvio`}
          className="mb-6"
          explicacao={`Cada ponto é uma seção. No eixo horizontal, quanto a métrica mudou do 1º para o 2º turno; no vertical, quantos desvios essa mudança ficou acima ou abaixo do que aconteceu nas seções vizinhas. Aparecem os ${numero(nuvem.dados.itens.length)} maiores desvios. Linhas tracejadas marcam o limiar de 3 desvios; pontos laranja são alarmes, que além de passar do limiar são raros mesmo depois da correção para muitos testes.`}
        >
          <DispersaoDeltas
            alarmes={nuvem.dados.itens
              .filter((d) => d.anomalia && d.tipo === "delta_extremo")
              .map(ponto)}
            outros={nuvem.dados.itens
              .filter((d) => !d.anomalia && d.tipo === "delta_extremo")
              .map(ponto)}
            rotuloX={
              ehTaxa(metrica) ? "Variação (pontos percentuais)" : "Variação"
            }
            formatoX={ehTaxa(metrica) ? "pp" : "num"}
            zMin={3}
          />
        </Painel>
      )}

      {alarmes.dados.itens.length === 0 ? (
        <Vazio>Nenhum alarme de variação com esses filtros.</Vazio>
      ) : (
        <Painel
          titulo="Alarmes"
          explicacao="Seções cuja variação entre os turnos ficou muito fora do que aconteceu nas seções vizinhas (mesma zona ou município). Cada linha mostra a métrica, o valor no 1º e no 2º turno, quantos desvios isso representa e a raridade. Clique na seção para ver a ficha completa."
        >
          <Tabela legenda="Alarmes de variação entre turnos" paginada>
            <thead>
              <tr>
                <th className={th}>Seção</th>
                <th className={th}>Métrica</th>
                <th className={thNum}>1º turno → 2º turno</th>
                <th className={thNum}>Mediana do grupo</th>
                <th className={thNum}>z robusto</th>
                <th className={thNum}>q</th>
                <th className={th}>Referência</th>
              </tr>
            </thead>
            <tbody>
              {alarmes.dados.itens.map((d) => {
                const md = desc.get(d.metrica);
                return (
                  <tr key={`${hrefSecao(d)}-${d.metrica}`}>
                    <td className={td}>
                      <Link
                        href={hrefSecao(d)}
                        className="hover:text-serie-1 font-medium"
                      >
                        {d.nr_secao} · zona {d.nr_zona}
                      </Link>
                      <span className="text-tinta-3 block text-xs">
                        {nomeCurto(d.nm_municipio)}/{d.sg_uf}
                        {d.flag_aptos_divergentes && " · aptos divergentes"}
                      </span>
                    </td>
                    <td className={td}>
                      {(md ? rotuloMetrica(md.descricao) : undefined) ??
                        (d.metrica === "qt_comparecimento"
                          ? "Comparecimento"
                          : d.metrica)}
                      {d.tipo !== "delta_extremo" && (
                        <span className="text-anomalia-texto block text-xs">
                          {NOMES_TIPO_DELTA[d.tipo]}
                        </span>
                      )}
                    </td>
                    <td className={tdNum}>
                      {valores(d, md)}
                      {d.contagem_t1 != null && d.rotulo_contagem && (
                        <span className="text-tinta-2 block text-[11px]">
                          {numero(d.contagem_t1)} → {numero(d.contagem_t2)}{" "}
                          {d.rotulo_contagem}
                        </span>
                      )}
                      {d.base_t1 != null && d.rotulo_base && (
                        <span className="text-tinta-3 block text-[11px]">
                          de {numero(d.base_t1)} → {numero(d.base_t2)}{" "}
                          {d.rotulo_base}
                        </span>
                      )}
                    </td>
                    <td className={tdNum}>
                      {d.mediana_grupo === null
                        ? "—"
                        : ehTaxa(md)
                          ? pp(d.mediana_grupo)
                          : numero(d.mediana_grupo)}
                    </td>
                    <td className={`${tdNum} font-semibold`}>
                      {z(d.z_robusto)}
                    </td>
                    <td className={tdNum}>{pValor(d.q_value)}</td>
                    <td className={td}>
                      {d.grupo_referencia
                        ? `${d.grupo_referencia} (${numero(d.n_grupo)})`
                        : "regra direta"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </Tabela>
          <Paginacao
            total={alarmes.dados.total}
            exibidos={alarmes.dados.itens.length}
            proximo={alarmes.dados.proximo_cursor}
            montarHref={(c) =>
              hrefCom("/deltas", { ...filtro, cursor: c ?? undefined })
            }
          />
        </Painel>
      )}
    </>
  );
}

async function Agregacoes({
  uf,
  municipio,
  cursor,
}: {
  uf?: string;
  municipio?: number;
  cursor?: string;
}) {
  const r = await tentar(api.agregacoes({ uf, municipio, limite: 50, cursor }));
  if (!r.ok) return <Erro mensagem={r.erro} />;
  if (r.dados.itens.length === 0)
    return (
      <Vazio>Nenhuma seção de provável agregação com esses filtros.</Vazio>
    );
  return (
    <Painel
      titulo="Prováveis agregações"
      explicacao="O TSE junta seções pequenas a outra do mesmo local de votação, e isso pode mudar entre os turnos. Estas seções ficam fora dos alarmes porque a comparação entre turnos não é direta. A tabela mostra a situação de cada uma e os aptos nos dois turnos."
    >
      <Tabela legenda="Seções de provável agregação" paginada>
        <thead>
          <tr>
            <th className={th}>Seção</th>
            <th className={th}>Situação</th>
            <th className={thNum}>Aptos 1º → 2º</th>
            <th className={thNum}>Comparecimento 1º → 2º</th>
          </tr>
        </thead>
        <tbody>
          {r.dados.itens.map((a) => (
            <tr key={`${a.cd_municipio}-${a.nr_zona}-${a.nr_secao}`}>
              <td className={td}>
                <Link
                  href={hrefSecao(a)}
                  className="hover:text-serie-1 font-medium"
                >
                  {a.nr_secao} · zona {a.nr_zona}
                </Link>
                <span className="text-tinta-3 block text-xs">
                  {nomeCurto(a.nm_municipio)}/{a.sg_uf}
                </span>
              </td>
              <td className={td}>
                {NOMES_SITUACAO[a.situacao_reconciliacao] ??
                  a.situacao_reconciliacao}
              </td>
              <td className={tdNum}>
                {numero(a.qt_aptos_t1)} → {numero(a.qt_aptos_t2)}
              </td>
              <td className={tdNum}>
                {numero(a.qt_comparecimento_t1)} →{" "}
                {numero(a.qt_comparecimento_t2)}
              </td>
            </tr>
          ))}
        </tbody>
      </Tabela>
      <Paginacao
        total={r.dados.total}
        exibidos={r.dados.itens.length}
        proximo={r.dados.proximo_cursor}
        montarHref={(c) =>
          hrefCom("/deltas", {
            aba: "agregacoes",
            uf,
            municipio,
            cursor: c ?? undefined,
          })
        }
      />
    </Painel>
  );
}
