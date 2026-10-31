import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { AbasRepeticoes } from "@/components/abas-repeticoes";
import { Chips } from "@/components/abas-mapa";
import { hrefCom, inteiro, param } from "@/components/filtros";
import { HistogramaNacional } from "@/components/graficos/histograma-nacional";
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
import { api, tentar } from "@/lib/api";
import { nomeCurto, numero, pValor, z } from "@/lib/formato";
import type { RepeticaoNacionalItem } from "@/lib/tipos";
import { rotuloCandidato } from "@/lib/votos";

export const metadata: Metadata = pagina(
  "Repetições no Brasil",
  "Seções de todo o país com contagens de votos idênticas, e a chance de isso ocorrer por acaso.",
);
export const dynamic = "force-dynamic";

type SP = Promise<Record<string, string | string[] | undefined>>;

export default async function RepeticoesNacionais({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const turno = inteiro(param(sp, "turno")) === 1 ? 1 : 2;
  const valor = inteiro(param(sp, "valor"));
  const cursor = param(sp, "cursor");

  const [cands, alarmes, testados] = await Promise.all([
    tentar(api.candidatos(turno)),
    tentar(api.nacionais({ apenas_anomalias: true, limite: 100 })),
    tentar(api.nacionais({ limite: 1 })),
  ]);
  if (!cands.ok) return <Erro mensagem={cands.erro} />;
  if (!alarmes.ok) return <Erro mensagem={alarmes.erro} />;
  const candidatos = cands.dados.filter((c) => c.tipo === "candidato");
  const nrPedido = inteiro(param(sp, "candidato"));
  const escolhido =
    candidatos.find((c) => c.nr_votavel === nrPedido) ?? candidatos[0];
  const nr = escolhido?.nr_votavel;

  const [hist, topo, secoes] = await Promise.all([
    nr ? tentar(api.histogramaNacional(turno, nr)) : Promise.resolve(null),
    nr
      ? tentar(api.nacionais({ turno, candidato: nr, limite: 12 }))
      : Promise.resolve(null),
    nr && valor !== undefined
      ? tentar(
          api.secoesComValor({
            turno,
            candidato: nr,
            valor,
            limite: 100,
            cursor,
          }),
        )
      : Promise.resolve(null),
  ]);
  const base = { turno, candidato: nr };
  const nomeEscolhido = escolhido ? rotuloCandidato(escolhido) : "";

  return (
    <>
      <Cabecalho
        sobre="Mesmo número exato de votos em seções de todo o país"
        titulo="Repetições no Brasil"
      >
        <p>
          Para cada candidato e turno, contamos quantas seções do Brasil deram
          exatamente cada número de votos e comparamos com o esperado pelos
          valores vizinhos. Um alarme é um número que aparece em excesso, mais
          do que a forma da curva permite.
        </p>
      </Cabecalho>
      <AbasRepeticoes atual="brasil" />

      <Painel
        titulo="Alarmes nos dois turnos"
        className="mb-6"
        explicacao="Números exatos de votos que, para algum candidato, aparecem em mais seções do país do que o esperado, nos dois turnos. Até 5% dos alarmes podem ser acaso. Cada linha diz o valor, em quantas seções apareceu contra o esperado e onde se concentra."
      >
        <p className="text-tinta-2 mb-3 text-sm">
          {testados.ok ? numero(testados.dados.total) : "—"} valores testados,{" "}
          {alarmes.dados.total}{" "}
          {alarmes.dados.total === 1 ? "alarme" : "alarmes"} (taxa de falsas
          descobertas de 5%).
        </p>
        {alarmes.dados.itens.length === 0 ? (
          <Vazio>
            Nenhum número exato de votos aparece em excesso no país, para nenhum
            candidato, em nenhum dos turnos.
          </Vazio>
        ) : (
          <TabelaValores itens={alarmes.dados.itens} mostrarCandidato />
        )}
      </Painel>

      <div className="mb-4 flex flex-col gap-2">
        <Chips
          rotulo="Turno"
          opcoes={[1, 2].map((t) => ({
            chave: String(t),
            rotulo: `${t}º turno`,
            ativo: t === turno,
            href: hrefCom("/repeticoes/nacional", {
              turno: t,
              candidato: t === 2 && !escolhido?.finalista ? undefined : nr,
            }),
          }))}
        />
        <Chips
          rotulo="Candidato"
          opcoes={candidatos.map((c) => ({
            chave: String(c.nr_votavel),
            rotulo: rotuloCandidato(c),
            ativo: c.nr_votavel === nr,
            href: hrefCom("/repeticoes/nacional", {
              turno,
              candidato: c.nr_votavel,
            }),
          }))}
        />
      </div>

      <Painel
        titulo={`${nomeEscolhido}, ${turno}º turno: seções por número de votos`}
        className="mb-6"
        explicacao="Cada barra conta quantas seções do Brasil deram exatamente aquele número de votos ao candidato (eixo de baixo: votos; eixo lateral: seções). A linha tracejada é o esperado pelos valores vizinhos; uma barra que fura muito a linha é um número que se repete demais. Passe o mouse sobre uma barra para ver os números."
      >
        {!hist ? null : !hist.ok ? (
          <Erro mensagem={hist.erro} />
        ) : (
          <HistogramaNacional
            dados={hist.dados.map((h) => ({
              valor: h.qt_votos,
              secoes: h.secoes,
              esperado: h.esperado,
              anomalia: h.anomalia,
              z: h.z,
            }))}
          />
        )}
        <p className="text-tinta-3 mt-2 text-xs">
          Barras laranja são alarmes. O esperado usa os 6 valores de cada lado;
          valores sem vizinhança suficiente não são testados.
        </p>
      </Painel>

      <Painel
        titulo="Valores mais acima do esperado"
        className="mb-6"
        explicacao="Os números de votos deste candidato e turno que mais se afastaram do esperado, mesmo sem virar alarme. “Desvios” mede o quanto ficou acima; o p-value, a chance de ser acaso. Clique no valor para listar as seções."
      >
        {topo?.ok ? (
          <TabelaValores itens={topo.dados.itens} />
        ) : (
          topo && <Erro mensagem={topo.erro} />
        )}
      </Painel>

      {secoes && valor !== undefined && (
        <Painel
          titulo={`Seções com exatamente ${valor} votos para ${nomeEscolhido} no ${turno}º turno`}
          explicacao="Todas as seções do país em que o candidato teve exatamente esse número de votos, com município, zona e número da seção. Clique numa seção para abrir a ficha completa dela."
        >
          {!secoes.ok ? (
            <Erro mensagem={secoes.erro} />
          ) : (
            <>
              <Tabela legenda="Seções com o valor" paginada compacta>
                <thead>
                  <tr>
                    <th className={th}>Seção</th>
                    <th className={th}>Município</th>
                    <th className={thNum}>Votos</th>
                  </tr>
                </thead>
                <tbody>
                  {secoes.dados.itens.map((s) => (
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
                      </td>
                      <td className={td}>{nomeCurto(s.nm_municipio)}</td>
                      <td className={tdNum}>{s.qt_votos}</td>
                    </tr>
                  ))}
                </tbody>
              </Tabela>
              <Paginacao
                total={secoes.dados.total}
                exibidos={secoes.dados.itens.length}
                proximo={secoes.dados.proximo_cursor}
                montarHref={(c) =>
                  hrefCom("/repeticoes/nacional", {
                    ...base,
                    valor,
                    cursor: c ?? undefined,
                  })
                }
              />
            </>
          )}
        </Painel>
      )}
    </>
  );
}

function TabelaValores({
  itens,
  mostrarCandidato = false,
}: {
  itens: RepeticaoNacionalItem[];
  mostrarCandidato?: boolean;
}) {
  return (
    <Tabela legenda="Valores testados">
      <thead>
        <tr>
          {mostrarCandidato && <th className={th}>Candidato e turno</th>}
          <th className={thNum}>Votos</th>
          <th className={thNum}>Seções</th>
          <th className={thNum}>Esperado</th>
          <th className={thNum}>Desvios</th>
          <th className={thNum}>p-value</th>
          <th className={th}>Onde aparece</th>
          <th className={th}>Situação</th>
        </tr>
      </thead>
      <tbody>
        {itens.map((r) => {
          const href = hrefCom("/repeticoes/nacional", {
            turno: r.nr_turno,
            candidato: r.nr_votavel,
            valor: r.qt_votos,
          });
          return (
            <tr key={`${r.nr_turno}-${r.nr_votavel}-${r.qt_votos}`}>
              {mostrarCandidato && (
                <td className={td}>
                  {rotuloCandidato({
                    nr_votavel: r.nr_votavel,
                    nm_votavel: r.nm_votavel ?? "",
                    nm_urna: r.nm_votavel,
                    sg_partido: r.sg_partido,
                  })}{" "}
                  <span className="text-tinta-3">· {r.nr_turno}º turno</span>
                </td>
              )}
              <td className={tdNum}>
                <Link
                  className="text-serie-1 underline-offset-2 hover:underline"
                  href={href}
                >
                  {r.qt_votos}
                </Link>
              </td>
              <td className={tdNum}>{numero(r.secoes)}</td>
              <td className={tdNum}>{numero(r.esperado, 1)}</td>
              <td className={tdNum}>{z(r.z)}</td>
              <td className={tdNum}>{pValor(r.p_value)}</td>
              <td className={`${td} text-tinta-2 text-xs`}>
                {r.n_ufs ?? "—"} UFs · {numero(r.n_municipios)} municípios ·{" "}
                {numero(r.n_zonas)} zonas
                {r.zona_mais_frequente &&
                  ` · mais em ${r.zona_mais_frequente} (${r.secoes_na_zona_mais_frequente})`}
              </td>
              <td className={td}>
                <SeloAnomalia ativo={r.anomalia} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </Tabela>
  );
}
