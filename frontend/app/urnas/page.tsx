import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { ComoFunciona, TabelaExplicativa } from "@/components/como-funciona";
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
import { nomeCurto, numero, pct, pp, pValor } from "@/lib/formato";
import type {
  EfeitoEncerramento,
  FaixaEncerramento,
  UrnasResumo,
} from "@/lib/tipos";
import { corPartido } from "@/lib/votos";

export const metadata: Metadata = pagina(
  "Horário e biometria",
  "Horário de encerramento das urnas e liberação de eleitores sem biometria, seção por seção.",
);
export const dynamic = "force-dynamic";

type Finalista = NonNullable<UrnasResumo["finalistas"]>[number];

const NOME_METRICA = (m: string, fin: Finalista[]) => {
  if (m === "taxa_comparecimento") return "Comparecimento (% dos aptos)";
  const nr = Number(m.replace("share_", ""));
  const f = fin.find((x) => x.nr_votavel === nr);
  return f
    ? `Fatia de ${nomeCurto(f.nome)} (${f.sg_partido ?? nr}) nos válidos`
    : m;
};

function Conclusao({ e }: { e: EfeitoEncerramento }) {
  if (e.estimativa === null || e.ic_inf === null || e.ic_sup === null)
    return <span className="text-tinta-3">sem dados suficientes</span>;
  const inclui = e.ic_inf <= 0 && e.ic_sup >= 0;
  return inclui ? (
    <span className="text-tinta-2">sem diferença detectável</span>
  ) : (
    <span className="text-tinta font-medium">
      diferença detectável ({e.estimativa > 0 ? "maior" : "menor"})
    </span>
  );
}

export default async function PaginaUrnas() {
  const r = await tentar(api.urnasResumo());
  const biomSecoes = await tentar(api.biometriaSecoes({ limite: 20 }));
  if (!r.ok) return <Erro mensagem={r.erro} />;
  const d = r.dados;
  if (!d.disponivel) {
    return (
      <>
        <Cabecalho titulo="Horário e biometria" />
        <Vazio>
          Os dados do Boletim de Urna ainda não foram carregados nesta base.
        </Vazio>
      </>
    );
  }
  const fin = d.finalistas ?? [];
  const faixas = (d.faixas ?? []).filter((f) => f.abrangencia === "BR");
  const efeitos = d.efeito ?? [];
  const tardiasTotal = efeitos[0]?.n_secoes_tardias_total ?? 0;
  const biomBR = (d.biometria_resumo ?? []).filter((b) => b.sg_uf === null);
  const biomUF2 = (d.biometria_resumo ?? [])
    .filter((b) => b.nr_turno === 2 && b.sg_uf !== null)
    .sort((a, b) => (b.taxa ?? 0) - (a.taxa ?? 0));
  const extBR = (d.extremos ?? []).filter((x) => x.sg_uf === null);
  const alarmes = d.alarmes_variacao_tardias ?? [];
  const ag = d.agregacao;

  return (
    <>
      <Cabecalho
        sobre="Dados do Boletim de Urna, seção por seção"
        titulo="Horário de encerramento e biometria"
      >
        <p>
          O Boletim de Urna registra quando cada urna abriu e fechou e quantos
          eleitores com biometria foram liberados sem ela. Esta página usa esses
          dados para responder, com comparações justas, se as seções que
          fecharam tarde votaram diferente e se a liberação sem biometria se
          associa ao voto.
        </p>
      </Cabecalho>

      <ComoFunciona titulo="Como ler esta página">
        <section>
          <h3>O contexto</h3>
          <p>
            Em 25/10/2026 o STF determinou que as seções ainda abertas no 2º
            turno funcionassem até as 19h de Brasília; urnas já encerradas às
            17h não puderam reabrir. Levantamentos com dados do TSE indicam
            cerca de 34 mil eleitores votando depois das 17h. O Boletim de Urna
            não traz a hora de cada voto, só a de abertura e de encerramento de
            cada urna.
          </p>
        </section>
        <section>
          <h3>Horário oficial</h3>
          <p>
            O boletim registra a hora local da urna. Como a votação no Brasil
            segue o horário de Brasília (8h às 17h), convertemos cada município
            pelo seu fuso, deduzido da hora em que as urnas abriram. No exterior
            vale o horário local.
          </p>
        </section>
        <section>
          <h3>Por que comparar dentro da mesma zona</h3>
          <p>
            Filas longas, e portanto encerramentos tardios, se concentram em
            certas cidades e regiões, que já votam de um jeito próprio. Comparar
            as seções tardias com o resto do país mistura geografia com efeito.
            Por isso cada seção tardia é comparada com as seções que fecharam no
            horário <b>na mesma zona eleitoral</b>, separando:
          </p>
          <ul>
            <li>
              a diferença que <b>já existia no 1º turno</b> nas mesmas seções
              (quando não houve prorrogação);
            </li>
            <li>
              a <b>mudança do 1º para o 2º turno</b> além da mudança das
              vizinhas, que é onde um efeito da prorrogação apareceria.
            </li>
          </ul>
        </section>
        <section>
          <h3>Biometria</h3>
          <p>
            O campo oficial conta eleitores <b>com biometria</b> que não foram
            habilitados por ela (por exemplo, a digital não foi lida e o mesário
            liberou o voto). Ele não inclui quem não tem biometria cadastrada,
            por isso fica abaixo de estimativas que somam os dois grupos a
            partir dos registros (logs) das urnas. Liberar sem biometria não
            indica voto irregular nem em quem a pessoa votou.
          </p>
        </section>
        <section>
          <h3>Leitura dos resultados</h3>
          <TabelaExplicativa
            cabecalho={["Termo", "Significado"]}
            linhas={[
              [
                "Comparação simples",
                "Seções tardias contra todas as outras do país, sem controle. Mostrada para comparação; pode refletir só a geografia.",
              ],
              [
                "Comparação na zona",
                "Seções tardias contra as que fecharam no horário na mesma zona. É a estimativa a considerar.",
              ],
              [
                "IC 95%",
                "Faixa de valores compatíveis com os dados. Se inclui zero, não há diferença detectável.",
              ],
            ]}
          />
        </section>
      </ComoFunciona>

      <Painel
        titulo="Quando as urnas fecharam"
        className="mb-6"
        explicacao="Seções do Brasil (sem o exterior) agrupadas pelo horário oficial de encerramento da urna, em cada turno, com eleitores, votos e fatia dos válidos de cada finalista. No 1º turno não houve prorrogação: encerramentos tardios ali vêm de filas."
      >
        <Tabela legenda="Encerramento das urnas por faixa" compacta>
          <thead>
            <tr>
              <th className={th}>Turno</th>
              <th className={th}>Encerramento</th>
              <th className={thNum}>Seções</th>
              <th className={thNum}>Comparecimento</th>
              {fin.map((f) => (
                <th key={f.nr_votavel} className={thNum}>
                  <span style={{ color: corPartido(f.sg_partido) }} aria-hidden>
                    ●{" "}
                  </span>
                  {f.sg_partido ?? f.nr_votavel}: votos (% válidos)
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {faixas.map((f: FaixaEncerramento) => (
              <tr key={`${f.nr_turno}-${f.faixa_encerramento}`}>
                <td className={td}>{f.nr_turno}º</td>
                <td className={td}>{f.faixa_encerramento}</td>
                <td className={tdNum}>{numero(f.n_secoes)}</td>
                <td className={tdNum}>{numero(f.comparecimento)}</td>
                {fin.map((x) => (
                  <td key={x.nr_votavel} className={tdNum}>
                    {numero(Number(f[`votos_${x.nr_votavel}`]))}
                    <span className="text-tinta-3 block text-[11px]">
                      {pct(Number(f[`share_${x.nr_votavel}`]))}
                    </span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </Tabela>
      </Painel>

      <Painel
        titulo="As seções que fecharam tarde votaram diferente?"
        className="mb-6"
        explicacao={`Consideramos tardias as ${numero(tardiasTotal)} seções do Brasil que fecharam depois das 17h15 no 2º turno. Para cada indicador, a comparação simples (contra o país) e a comparação na mesma zona, separando o que já era diferente no 1º turno do que mudou no 2º. Diferenças em pontos percentuais.`}
      >
        <Tabela legenda="Efeito do encerramento tardio" compacta>
          <thead>
            <tr>
              <th className={th}>Indicador</th>
              <th className={th}>O que compara</th>
              <th className={thNum}>Comparação simples</th>
              <th className={thNum}>Comparação na zona (IC 95%)</th>
              <th className={thNum}>p-value</th>
              <th className={th}>Leitura</th>
            </tr>
          </thead>
          <tbody>
            {efeitos.map((e) => (
              <tr key={`${e.metrica}-${e.componente}`}>
                <td className={td}>{NOME_METRICA(e.metrica, fin)}</td>
                <td className={td}>
                  {e.componente === "nivel_1t"
                    ? "Diferença já no 1º turno"
                    : "Mudança do 1º para o 2º turno"}
                </td>
                <td className={tdNum}>{pp(e.ingenuo)}</td>
                <td className={tdNum}>
                  {pp(e.estimativa)}
                  <span className="text-tinta-3 block text-[11px]">
                    {pp(e.ic_inf)} a {pp(e.ic_sup)}
                  </span>
                </td>
                <td className={tdNum}>{pValor(e.p_value)}</td>
                <td className={td}>
                  <Conclusao e={e} />
                </td>
              </tr>
            ))}
          </tbody>
        </Tabela>
        {alarmes.length === 2 && (
          <p className="text-tinta-2 mt-3 text-sm">
            Alarmes de variação entre turnos:{" "}
            {numero(alarmes[1].secoes_com_alarme_de_variacao)} em{" "}
            {numero(alarmes[1].secoes)} seções tardias, contra{" "}
            {numero(alarmes[0].secoes_com_alarme_de_variacao)} em{" "}
            {numero(alarmes[0].secoes)} seções que fecharam no horário.{" "}
            <Link className="text-serie-1" href="/deltas">
              Ver os alarmes →
            </Link>
          </p>
        )}
      </Painel>

      <Painel
        titulo="Eleitores liberados sem biometria"
        className="mb-6"
        explicacao="Total de eleitores com biometria que votaram sem ser habilitados por ela, em cada turno, e a fatia sobre quem compareceu. Abaixo, as UFs no 2º turno, da maior taxa para a menor."
      >
        <Tabela legenda="Biometria por turno" compacta>
          <thead>
            <tr>
              <th className={th}>Turno</th>
              <th className={thNum}>Liberados sem biometria</th>
              <th className={thNum}>Comparecimento</th>
              <th className={thNum}>Taxa</th>
            </tr>
          </thead>
          <tbody>
            {biomBR.map((b) => (
              <tr key={b.nr_turno}>
                <td className={td}>{b.nr_turno}º turno</td>
                <td className={tdNum}>{numero(b.biom_sem_hab)}</td>
                <td className={tdNum}>{numero(b.comparecimento)}</td>
                <td className={tdNum}>{pct(b.taxa)}</td>
              </tr>
            ))}
          </tbody>
        </Tabela>
        <div className="mt-4 lg:max-h-[28rem] lg:overflow-y-auto">
          <Tabela legenda="Biometria por UF no 2º turno" compacta>
            <thead>
              <tr>
                <th className={th}>UF</th>
                <th className={thNum}>Liberados sem biometria</th>
                <th className={thNum}>Comparecimento</th>
                <th className={thNum}>Taxa</th>
              </tr>
            </thead>
            <tbody>
              {biomUF2.map((b) => (
                <tr key={b.sg_uf}>
                  <td className={td}>
                    {b.sg_uf === "ZZ" ? "Exterior" : b.sg_uf}
                  </td>
                  <td className={tdNum}>{numero(b.biom_sem_hab)}</td>
                  <td className={tdNum}>{numero(b.comparecimento)}</td>
                  <td className={tdNum}>{pct(b.taxa)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </div>
      </Painel>

      <Painel
        titulo="A liberação sem biometria se associa ao voto?"
        className="mb-6"
        explicacao="Dentro de cada zona, quanto a fatia de cada finalista muda quando a taxa de liberação sem biometria é 10 pontos maior. A correlação simples, sem controle, aparece para comparação."
      >
        <Tabela legenda="Associação biometria e voto" compacta>
          <thead>
            <tr>
              <th className={th}>Finalista</th>
              <th className={th}>O que compara</th>
              <th className={thNum}>Efeito na zona (IC 95%)</th>
              <th className={thNum}>p-value</th>
              <th className={thNum}>Correlação simples</th>
            </tr>
          </thead>
          <tbody>
            {(d.biometria_associacao ?? []).map((a) => {
              const f = fin.find((x) => x.nr_votavel === a.nr_votavel);
              return (
                <tr key={`${a.nr_votavel}-${a.componente}`}>
                  <td className={td}>
                    {f
                      ? `${nomeCurto(f.nome)} (${f.sg_partido})`
                      : a.nr_votavel}
                  </td>
                  <td className={td}>
                    {a.componente === "nivel_2t"
                      ? "Fatia no 2º turno × taxa no 2º turno"
                      : "Mudança da fatia × mudança da taxa"}
                  </td>
                  <td className={tdNum}>
                    {numero(a.pp_por_10pp, 2)} p.p.
                    <span className="text-tinta-3 block text-[11px]">
                      {numero(a.ic_inf, 2)} a {numero(a.ic_sup, 2)}
                    </span>
                  </td>
                  <td className={tdNum}>{pValor(a.p_value)}</td>
                  <td className={tdNum}>{numero(a.pearson, 3)}</td>
                </tr>
              );
            })}
          </tbody>
        </Tabela>
      </Painel>

      <Painel
        titulo="Seções com liberação sem biometria fora do padrão"
        className="mb-6"
        explicacao={`Seções do 2º turno cuja taxa ficou muito acima das demais da mesma zona (ou município), depois da correção para muitos testes: ${numero(d.biometria_n_anomalias ?? 0)} no total. Abaixo, as 20 mais raras. Cada uma é um ponto para conferir na ata da seção.`}
      >
        {biomSecoes.ok && biomSecoes.dados.itens.length > 0 ? (
          <Tabela legenda="Seções com taxa fora do padrão" compacta>
            <thead>
              <tr>
                <th className={th}>Seção</th>
                <th className={thNum}>Liberados / comparecimento</th>
                <th className={thNum}>Taxa no 2º (no 1º)</th>
                <th className={thNum}>Mediana do grupo</th>
                <th className={thNum}>p-value</th>
              </tr>
            </thead>
            <tbody>
              {biomSecoes.dados.itens.map((s) => (
                <tr
                  key={`${s.sg_uf}-${s.cd_municipio}-${s.nr_zona}-${s.nr_secao}`}
                >
                  <td className={td}>
                    <Link
                      className="hover:text-serie-1"
                      href={`/secoes/${s.sg_uf}/${s.cd_municipio}/${s.nr_zona}/${s.nr_secao}`}
                    >
                      {s.sg_uf} · zona {s.nr_zona} · seção {s.nr_secao}
                    </Link>
                    <span className="text-tinta-3 block text-xs">
                      {nomeCurto(s.nm_municipio)}
                    </span>
                  </td>
                  <td className={tdNum}>
                    {numero(s.qt_biom_sem_hab)} /{" "}
                    {numero(s.qt_comparecimento_bu)}
                  </td>
                  <td className={tdNum}>
                    {pct(s.taxa)}
                    <span className="text-tinta-3 block text-[11px]">
                      ({pct(s.taxa_t1)})
                    </span>
                  </td>
                  <td className={tdNum}>{pct(s.mediana_grupo)}</td>
                  <td className={tdNum}>{pValor(s.p_value)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        ) : (
          <Vazio>Nenhuma seção fora do padrão.</Vazio>
        )}
      </Painel>

      <Painel
        titulo="Seções com votação extrema"
        className="mb-6"
        explicacao="Seções em que um finalista teve 90% ou mais, ou 100%, dos votos válidos no 2º turno. “Já fortes no 1º turno”: a mesma seção já dava 80% ou mais a ele; “saltaram”: tinha menos de 60% no 1º turno. Votações quase unânimes existem em toda eleição (comunidades isoladas, aldeias, presídios)."
      >
        <Tabela legenda="Seções extremas" compacta>
          <thead>
            <tr>
              <th className={th}>Finalista</th>
              <th className={thNum}>90% ou mais</th>
              <th className={thNum}>100%</th>
              <th className={thNum}>Já fortes no 1º turno</th>
              <th className={thNum}>Saltaram</th>
            </tr>
          </thead>
          <tbody>
            {extBR.map((x) => (
              <tr key={x.nr_votavel}>
                <td className={td}>
                  <span style={{ color: corPartido(x.sg_partido) }} aria-hidden>
                    ●{" "}
                  </span>
                  {nomeCurto(x.nm_votavel)} ({x.sg_partido})
                </td>
                <td className={tdNum}>{numero(x.secoes_90)}</td>
                <td className={tdNum}>{numero(x.secoes_100)}</td>
                <td className={tdNum}>{numero(x.ja_fortes_1t)}</td>
                <td className={tdNum}>{numero(x.saltaram)}</td>
              </tr>
            ))}
          </tbody>
        </Tabela>
      </Painel>

      {ag && (
        <Painel
          titulo="Seções agregadas, segundo o próprio boletim"
          explicacao="Quando uma seção tem poucos eleitores, o TSE a junta a outra seção do mesmo local e ela vota na mesma urna. O boletim de cada urna informa quais seções foram juntadas a ela."
        >
          <p className="text-tinta-2 text-sm">
            {numero(ag.agregadas_2t)} seções foram agregadas a outras urnas no
            2º turno ({numero(ag.agregadas_1t)} no 1º). Elas não aparecem como
            seções próprias nos arquivos de votação: seus votos vêm somados aos
            da urna principal. Nenhuma delas aparece na base como seção separada
            com votos próprios
            {ag.agregadas_vistas_como_normais > 0
              ? `, exceto ${numero(ag.agregadas_vistas_como_normais)}`
              : ""}
            .
          </p>
        </Painel>
      )}
    </>
  );
}
