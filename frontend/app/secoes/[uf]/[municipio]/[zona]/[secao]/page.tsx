import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import {
  Cabecalho,
  Erro,
  LinkTexto,
  Painel,
  SeloAnomalia,
  Tabela,
  td,
  tdNum,
  th,
  thNum,
  Vazio,
} from "@/components/ui";
import { ListaChecagens, SeloResumo } from "@/components/checagens";
import { api, tentar } from "@/lib/api";
import {
  NOMES_SITUACAO,
  NOMES_TIPO_DELTA,
  dataHora,
  nomeCurto,
  numero,
  pct,
  pp,
  pValor,
  rotuloMetrica,
  z,
} from "@/lib/formato";
import type { SecaoTurno } from "@/lib/tipos";

export const dynamic = "force-dynamic";

type P = Promise<{
  uf: string;
  municipio: string;
  zona: string;
  secao: string;
}>;

export async function generateMetadata({
  params,
}: {
  params: P;
}): Promise<Metadata> {
  const { uf, zona, secao } = await params;
  return pagina(
    `Seção ${secao} · Zona ${zona}/${uf}`,
    `Votos, comparecimento e testes estatísticos da seção ${secao} da zona ${zona} (${uf}), nos dois turnos de 2026.`,
  );
}

const LINHAS: { rotulo: string; v: (t: SecaoTurno) => string }[] = [
  { rotulo: "Aptos", v: (t) => numero(t.qt_aptos) },
  { rotulo: "Comparecimento", v: (t) => numero(t.qt_comparecimento) },
  {
    rotulo: "Abstenção",
    v: (t) => `${numero(t.qt_abstencoes)} (${pct(t.taxa_abstencao)})`,
  },
  { rotulo: "Votos válidos", v: (t) => numero(t.qt_validos) },
  { rotulo: "Brancos", v: (t) => numero(t.qt_brancos) },
  { rotulo: "Nulos", v: (t) => numero(t.qt_nulos) },
  { rotulo: "Brancos + nulos", v: (t) => pct(t.taxa_brancos_nulos) },
  { rotulo: "Seção instalada", v: (t) => t.st_secao_instalada ?? "—" },
  { rotulo: "Origem do voto", v: (t) => t.ds_origem_voto ?? "—" },
  { rotulo: "Modelo da urna", v: (t) => t.ds_modelo_urna ?? "—" },
  {
    rotulo: "Boletim recebido pelo TSE",
    v: (t) => dataHora(t.dt_recebimento_bu),
  },
];

export default async function FichaSecao({ params }: { params: P }) {
  const p = await params;
  const [r, metricas, verif] = await Promise.all([
    tentar(
      api.secao(p.uf, Number(p.municipio), Number(p.zona), Number(p.secao)),
    ),
    tentar(api.metricas()),
    tentar(
      api.verificacoesSecao(
        p.uf,
        Number(p.municipio),
        Number(p.zona),
        Number(p.secao),
      ),
    ),
  ]);
  const descricao = new Map(
    (metricas.ok ? metricas.dados : []).map((m) => [
      m.metrica,
      rotuloMetrica(m.descricao),
    ]),
  );
  if (!r.ok) return <Erro mensagem={r.erro} />;
  const s = r.dados;
  const t1 = s.turnos.find((t) => t.nr_turno === 1);
  const t2 = s.turnos.find((t) => t.nr_turno === 2);
  const candidatos = [
    ...new Map(s.votos.map((v) => [v.nr_votavel, v])).values(),
  ];

  return (
    <>
      <Cabecalho
        sobre={`${nomeCurto(s.nm_municipio)}/${s.sg_uf} · zona ${s.nr_zona}${s.exterior ? " · exterior" : ""}`}
        titulo={`Seção ${s.nr_secao}`}
      >
        <p>
          {s.nm_local_votacao
            ? `${nomeCurto(s.nm_local_votacao)} (local ${s.nr_local_votacao}). `
            : ""}
          Situação na reconciliação entre turnos:{" "}
          <b>
            {NOMES_SITUACAO[s.situacao_reconciliacao] ??
              s.situacao_reconciliacao}
          </b>
          .{" "}
          <LinkTexto href={`/zonas/${s.sg_uf}/${s.nr_zona}`}>
            Ver a zona {s.nr_zona} inteira
          </LinkTexto>
          .
        </p>
      </Cabecalho>

      <div className="grid gap-6 lg:grid-cols-2">
        <Painel
          titulo="Os dois turnos"
          explicacao="Os números gerais desta seção em cada turno: eleitores aptos, quantos compareceram e quantos se abstiveram, votos válidos, brancos e nulos, além da situação da urna."
        >
          <Tabela legenda="Dados da seção por turno" compacta>
            <thead>
              <tr>
                <th className={th} />
                <th className={thNum}>1º turno</th>
                <th className={thNum}>2º turno</th>
              </tr>
            </thead>
            <tbody>
              {LINHAS.map((l) => (
                <tr key={l.rotulo}>
                  <td className={`${td} text-tinta-2`}>{l.rotulo}</td>
                  <td className={tdNum}>{t1 ? l.v(t1) : "—"}</td>
                  <td className={tdNum}>{t2 ? l.v(t2) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </Painel>
        <Painel
          titulo="Votos"
          explicacao="Votos de cada candidato, brancos e nulos nesta seção, no 1º e no 2º turno. Quem não foi ao 2º turno aparece sem votos nele."
        >
          <Tabela legenda="Votos por candidato e turno" compacta>
            <thead>
              <tr>
                <th className={th}>Votável</th>
                <th className={thNum}>1º turno</th>
                <th className={thNum}>2º turno</th>
              </tr>
            </thead>
            <tbody>
              {candidatos.map((c) => {
                const v1 = s.votos.find(
                  (v) => v.nr_turno === 1 && v.nr_votavel === c.nr_votavel,
                );
                const v2 = s.votos.find(
                  (v) => v.nr_turno === 2 && v.nr_votavel === c.nr_votavel,
                );
                return (
                  <tr key={c.nr_votavel}>
                    <td className={td}>
                      {nomeCurto(c.nm_votavel)}{" "}
                      <span className="text-tinta-3 num text-xs">
                        {c.nr_votavel}
                      </span>
                    </td>
                    <td className={tdNum}>{v1 ? numero(v1.qt_votos) : "—"}</td>
                    <td className={tdNum}>{v2 ? numero(v2.qt_votos) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </Tabela>
        </Painel>
      </div>

      {verif.ok && (
        <Painel
          titulo="Verificações automáticas"
          className="mt-6"
          acao={<SeloResumo r={verif.dados.resumo} />}
          explicacao="O que o sistema já conferiu sobre esta seção com os dados públicos: boletim de urna contra o arquivo publicado, local de votação, eleitores aptos, agregação e horário da urna. O que depende de documento fora do sistema aparece no fim."
        >
          <ListaChecagens checagens={verif.dados.checagens} />
        </Painel>
      )}

      <Painel
        titulo="Anomalias desta seção"
        className="mt-6"
        explicacao="Os alarmes estatísticos que envolvem esta seção: variações extremas entre os turnos e repetições de votos na zona. Cada um indica um ponto a verificar no boletim de urna, não uma conclusão."
      >
        {s.deltas.length === 0 && s.repeticoes.length === 0 ? (
          <Vazio>
            Esta seção não aparece em nenhum resultado gravado do motor
            estatístico.
          </Vazio>
        ) : (
          <ul className="divide-linha divide-y text-sm">
            {s.deltas.map((d) => (
              <li
                key={d.metrica}
                className="flex flex-wrap items-baseline justify-between gap-2 py-2"
              >
                <span>
                  <b>
                    {d.tipo === "delta_extremo"
                      ? (descricao.get(d.metrica) ?? d.metrica)
                      : NOMES_TIPO_DELTA[d.tipo]}
                  </b>{" "}
                  <span className="num text-tinta-2">
                    {d.metrica.startsWith("taxa") ||
                    d.metrica.startsWith("share")
                      ? `${pct(d.valor_t1)} → ${pct(d.valor_t2)} (${pp(d.delta)}; mediana do grupo ${pp(d.mediana_grupo)})`
                      : `${numero(d.valor_t1)} → ${numero(d.valor_t2)}`}
                  </span>
                  {d.z_robusto !== null && (
                    <span className="num text-tinta-3">
                      {" "}
                      · z {z(d.z_robusto)} · q {pValor(d.q_value)}
                    </span>
                  )}
                </span>
                <SeloAnomalia ativo={d.anomalia} />
              </li>
            ))}
            {s.repeticoes.map((rep) => (
              <li
                key={rep.id}
                className="flex flex-wrap items-baseline justify-between gap-2 py-2"
              >
                <Link
                  href={`/repeticoes/${rep.id}`}
                  className="hover:text-serie-1"
                >
                  <b>Repetição:</b> {rep.obs} seções da zona com {rep.qt_votos}{" "}
                  votos para {nomeCurto(rep.nm_votavel)} ({rep.nr_turno}º turno)
                </Link>
                <SeloAnomalia ativo={rep.anomalia} />
              </li>
            ))}
          </ul>
        )}
      </Painel>
    </>
  );
}
