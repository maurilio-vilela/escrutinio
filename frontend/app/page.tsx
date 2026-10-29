import Link from "next/link";
import { ReguaRaridade, type Faixa } from "@/components/regua-raridade";
import {
  Cabecalho,
  Erro,
  Painel,
  Tabela,
  td,
  tdNum,
  th,
  thNum,
} from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { NOMES_TESTE, nomeCurto, numero, z } from "@/lib/formato";
import type { DeltaItem } from "@/lib/tipos";

export const dynamic = "force-dynamic";

function hrefSecao(
  d: Pick<DeltaItem, "sg_uf" | "cd_municipio" | "nr_zona" | "nr_secao">,
) {
  return `/secoes/${d.sg_uf}/${d.cd_municipio}/${d.nr_zona}/${d.nr_secao}`;
}

export default async function VisaoGeral() {
  const [meta, dig, rep, del, ufs, agreg, metricas, zonas] = await Promise.all([
    tentar(api.meta()),
    tentar(api.benford({ apenas_anomalias: true, limite: 500 })),
    tentar(api.repeticoes({ limite: 500 })),
    tentar(api.deltas({ limite: 500 })),
    tentar(api.mapaUfs()),
    tentar(api.agregacoes({ limite: 1 })),
    tentar(api.metricas()),
    tentar(api.zonasResumo()),
  ]);

  if (!meta.ok) return <Erro mensagem={meta.erro} />;
  const m = meta.dados;
  if (!m.ultima_execucao || !dig.ok || !rep.ok || !del.ok) {
    return (
      <>
        <Cabecalho titulo="Auditoria estatística da votação por seção" />
        <Erro
          mensagem={
            m.banco_disponivel
              ? "A análise estatística destes dados ainda não foi concluída. Volte em instantes."
              : "Os dados ainda não foram carregados. Volte em instantes."
          }
        />
      </>
    );
  }

  const descMetrica = new Map(
    (metricas.ok ? metricas.dados : []).map((x) => [x.metrica, x.descricao]),
  );
  const deltasZ = del.dados.itens.filter(
    (d) => d.tipo === "delta_extremo" && d.p_value !== null,
  );
  const regrasDiretas = del.dados.itens.filter(
    (d) => d.tipo !== "delta_extremo",
  );
  const secoesDelta = new Set(del.dados.itens.map(hrefSecao)).size;

  const faixas: Faixa[] = [
    {
      nome: "Último dígito",
      marcas: dig.dados.itens.map((b) => ({
        id: `${b.nivel}-${b.nr_turno}-${b.sg_uf}-${b.cd_municipio}-${b.nr_votavel}-${b.teste}`,
        p: b.p_value ?? 1,
        rotulo: `${nomeCurto(b.nm_votavel)}, ${b.nr_turno}º turno · ${b.nm_municipio ? `${nomeCurto(b.nm_municipio)}/` : "UF "}${b.sg_uf}`,
        href: `/benford?teste=${b.teste}&uf=${b.sg_uf}${b.cd_municipio ? `&municipio=${b.cd_municipio}` : "&nivel=uf"}&candidato=${b.nr_votavel}&turno=${b.nr_turno}`,
      })),
    },
    {
      nome: "Repetições",
      marcas: rep.dados.itens.map((r) => ({
        id: r.id,
        p: r.p_combinado,
        rotulo: `${r.obs} seções com ${r.qt_votos} votos para ${nomeCurto(r.nm_votavel)} · zona ${r.nr_zona}/${r.sg_uf}`,
        href: `/repeticoes/${r.id}`,
      })),
    },
    {
      nome: "Variações entre turnos",
      marcas: deltasZ.map((d) => ({
        id: `${hrefSecao(d)}-${d.metrica}`,
        p: d.p_value as number,
        rotulo: `${descMetrica.get(d.metrica) ?? d.metrica} · seção ${d.nr_secao}, zona ${d.nr_zona}, ${nomeCurto(d.nm_municipio)}/${d.sg_uf} · z ${z(d.z_robusto)}`,
        href: hrefSecao(d),
      })),
    },
  ];

  const cartoes = [
    {
      href: "/zonas",
      titulo: "Zonas",
      valor:
        zonas.ok && zonas.dados.contagens
          ? zonas.dados.contagens.zonas_com_alarme
          : 0,
      unidade: "com alarme",
      texto:
        "Ponto de partida: zonas com empates, resultados idênticos, repetições ou alarmes concentrados.",
    },
    {
      href: "/benford",
      titulo: "Último dígito",
      valor: dig.dados.total,
      unidade: "grupos",
      texto:
        "Municípios ou UFs em que o dígito das unidades dos votos foge do esperado.",
    },
    {
      href: "/repeticoes",
      titulo: "Repetições",
      valor: rep.dados.total,
      unidade: "clusters",
      texto:
        "Zonas com mais seções do que o esperado com o mesmo número exato de votos.",
    },
    {
      href: "/deltas",
      titulo: "Variações entre turnos",
      valor: secoesDelta,
      unidade: "seções",
      texto: `${del.dados.total} variações extremas de abstenção, brancos e nulos ou votação entre o 1º e o 2º turno.`,
    },
    {
      href: "/deltas?aba=agregacoes",
      titulo: "Agregações",
      valor: agreg.ok ? agreg.dados.total : 0,
      unidade: "seções",
      texto:
        "Seções agregadas ou não instaladas, tratadas à parte e fora dos alarmes.",
    },
  ];

  const ufsOrdenadas = ufs.ok
    ? [...ufs.dados].sort(
        (a, b) =>
          b.total_anomalias - a.total_anomalias ||
          a.sg_uf.localeCompare(b.sg_uf),
      )
    : [];

  return (
    <>
      <Cabecalho
        sobre={`Eleições ${m.ano} · Presidente · 1º e 2º turnos`}
        titulo="Onde estão os padrões raros na votação por seção"
      >
        <p>
          O motor estatístico comparou {numero(m.secoes)} seções com o padrão do
          próprio entorno. Abaixo, cada alarme aparece na régua de raridade.{" "}
          {m.ressalva}
        </p>
      </Cabecalho>

      <Painel
        titulo="Régua de raridade"
        explicacao="Cada marca é um alarme estatístico, numa linha por módulo de análise. Quanto mais à direita, menor a chance de aquele padrão aparecer por acaso (de “comum” a “1 em 1 trilhão”). Passe o mouse sobre uma marca para ver o caso e clique para abrir o detalhe."
        className="mb-6"
      >
        <ReguaRaridade faixas={faixas} />
      </Painel>

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        {cartoes.map((c) => (
          <Link
            key={c.href}
            href={c.href}
            className="border-linha bg-superficie hover:border-eixo group rounded-md border p-4 transition-colors"
          >
            <span className="text-tinta-2 text-sm font-medium">{c.titulo}</span>
            <span className="mt-1 flex items-baseline gap-1.5">
              <span className="titulo text-4xl font-bold">
                {numero(c.valor)}
              </span>
              <span className="text-tinta-3 text-sm">{c.unidade}</span>
            </span>
            <span className="text-tinta-2 mt-2 block text-sm">{c.texto}</span>
          </Link>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_26rem]">
        <Painel
          titulo="Alarmes por UF"
          explicacao="Quantos alarmes de cada módulo apareceram em cada UF: dígitos (último dígito dos votos fora do esperado), repetições (mesmo número de votos em muitas seções de uma zona) e seções com variação extrema entre os turnos. “Maior |z|” indica o quão extrema foi a maior variação, em desvios. Um ponto (·) significa nenhum alarme."
          acao={
            <Link href="/mapa" className="text-serie-1 text-sm">
              Ver no mapa →
            </Link>
          }
        >
          <Tabela legenda="Alarmes por UF">
            <thead>
              <tr>
                <th className={th}>UF</th>
                <th className={thNum}>Seções</th>
                <th className={thNum}>Dígitos</th>
                <th className={thNum}>Repetições</th>
                <th className={thNum}>Seções com variação</th>
                <th className={thNum}>Maior |z|</th>
              </tr>
            </thead>
            <tbody>
              {ufsOrdenadas.map((u) => (
                <tr key={u.sg_uf}>
                  <td className={td}>
                    <Link
                      href={`/mapa?uf=${u.sg_uf}`}
                      className="hover:text-serie-1 font-medium"
                    >
                      {u.sg_uf === "ZZ" ? "Exterior" : u.sg_uf}
                    </Link>
                  </td>
                  <td className={tdNum}>{numero(u.n_secoes)}</td>
                  <td className={tdNum}>{u.anomalias_digitos || "·"}</td>
                  <td className={tdNum}>{u.anomalias_repeticoes || "·"}</td>
                  <td className={tdNum}>
                    {u.secoes_com_anomalia_delta || "·"}
                  </td>
                  <td className={tdNum}>{z(u.max_z_delta)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </Painel>

        <div className="flex flex-col gap-6">
          <Painel
            titulo="Regras diretas"
            explicacao="Seções que saíram de zero votos para votação normal, ou o contrário, sem sinal de agregação de seções. São apontadas por regra simples, sem modelo estatístico. Abaixo de cada uma, o 1º turno → 2º turno."
          >
            {regrasDiretas.length === 0 ? (
              <p className="text-tinta-3 text-sm">Nenhum caso.</p>
            ) : (
              <ul className="divide-linha divide-y text-sm">
                {regrasDiretas.map((d) => (
                  <li key={`${hrefSecao(d)}-${d.metrica}`} className="py-2">
                    <Link href={hrefSecao(d)} className="hover:text-serie-1">
                      Seção {d.nr_secao}, zona {d.nr_zona} ·{" "}
                      {nomeCurto(d.nm_municipio)}/{d.sg_uf}
                    </Link>
                    <span className="num text-tinta-2 block text-xs">
                      {numero(d.valor_t1)} → {numero(d.valor_t2)}{" "}
                      {d.metrica === "qt_comparecimento"
                        ? "eleitores"
                        : "votos"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Painel>

          <Painel
            titulo="Dados e execução"
            explicacao="De onde vieram os dados e a conferência básica deles: quantas seções há, quantas aparecem nos dois turnos e quando a análise estatística foi executada."
          >
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
              <dt className="text-tinta-3">Seções</dt>
              <dd className="num">{numero(m.secoes)}</dd>
              <dt className="text-tinta-3">Nos dois turnos</dt>
              <dd className="num">
                {numero(m.reconciliacao.secoes_ambos_turnos)}
              </dd>
              <dt className="text-tinta-3">Exterior</dt>
              <dd className="num">{numero(m.reconciliacao.secoes_exterior)}</dd>
              <dt className="text-tinta-3">Votos ≠ comparecimento</dt>
              <dd className="num">
                {numero(
                  m.reconciliacao.secoes_soma_votos_diferente_comparecimento,
                )}
              </dd>
              <dt className="text-tinta-3">Testes de dígitos</dt>
              <dd>
                {Object.values(NOMES_TESTE).length} tipos, só o último gera
                alarme
              </dd>
              <dt className="text-tinta-3">Falsas descobertas</dt>
              <dd>controladas em 5% por módulo</dd>
            </dl>
            <Link
              href="/laudos"
              className="text-serie-1 mt-3 inline-block text-sm"
            >
              Gerar laudo deste resultado →
            </Link>
          </Painel>
        </div>
      </div>
    </>
  );
}
