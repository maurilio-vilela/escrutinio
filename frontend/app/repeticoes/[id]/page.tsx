import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { ReguaRaridade } from "@/components/regua-raridade";
import {
  Cabecalho,
  Erro,
  Painel,
  SeloAnomalia,
  Tabela,
  td,
  tdNum,
  th,
  thNum,
} from "@/components/ui";
import { ListaChecagens, SeloResumo } from "@/components/checagens";
import { api, tentar } from "@/lib/api";
import { nomeCurto, numero, pct, pValor, z } from "@/lib/formato";

export const metadata: Metadata = pagina("Cluster de repetição");
export const dynamic = "force-dynamic";

export default async function DetalheRepeticao({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const [r, verif] = await Promise.all([
    tentar(api.repeticao(decodeURIComponent(id))),
    tentar(
      api.verificacoes({
        modulo: "repeticao",
        alarme_id: decodeURIComponent(id),
      }),
    ),
  ]);
  const v = verif.ok ? verif.dados.itens[0] : undefined;
  if (!r.ok) return <Erro mensagem={r.erro} />;
  const c = r.dados;
  const barras = [
    { rotulo: "Observado", valor: c.obs, destaque: true },
    {
      rotulo: "Esperado pela distribuição da zona",
      valor: c.esperado_local,
      destaque: false,
    },
    {
      rotulo: "Esperado pelos valores vizinhos",
      valor: c.esperado_vizinhanca,
      destaque: false,
    },
    {
      rotulo: "Esperado pelo padrão do Brasil",
      valor: c.esperado_brasil,
      destaque: false,
    },
  ];
  const max = Math.max(...barras.map((b) => b.valor));
  const locais = new Set(c.secoes.map((s) => s.nr_local_votacao)).size;

  return (
    <>
      <p className="mb-2 text-sm">
        <Link href="/repeticoes" className="text-serie-1">
          ← Repetições
        </Link>
      </p>
      <Cabecalho
        sobre={`Zona ${c.nr_zona}/${c.sg_uf} · ${nomeCurto(c.nm_municipio_principal)} · ${c.nr_turno}º turno`}
        titulo={`${c.obs} seções com exatamente ${c.qt_votos} votos para ${nomeCurto(c.nm_votavel)}`}
      >
        <p>
          A zona tem {numero(c.n_secoes_zona)} seções, e {pct(c.densidade)}{" "}
          delas registraram esse valor exato. No Brasil, {numero(c.k_brasil)}{" "}
          seções deram {c.qt_votos} votos a este candidato neste turno.{" "}
          <Link
            href={`/zonas/${c.sg_uf}/${c.nr_zona}`}
            className="text-serie-1 underline underline-offset-2"
          >
            Ver todos os testes da zona
          </Link>
          .
        </p>
      </Cabecalho>

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <Painel
          titulo="Observado contra o esperado"
          explicacao="Quantas seções da zona tiveram exatamente esse número de votos para o candidato (observado), comparado com quantas seriam esperadas por cada modelo: a distribuição de votos da zona, os valores vizinhos e o padrão do Brasil."
        >
          <ul
            className="space-y-3"
            aria-label="Seções com o valor: observado e esperados"
          >
            {barras.map((b) => (
              <li key={b.rotulo}>
                <div className="mb-1 flex justify-between text-sm">
                  <span
                    className={b.destaque ? "font-semibold" : "text-tinta-2"}
                  >
                    {b.rotulo}
                  </span>
                  <span className="num">
                    {numero(b.valor, b.destaque ? 0 : 1)} seções
                  </span>
                </div>
                <div className="bg-superficie-2 h-3 rounded-sm">
                  <div
                    className="h-3 rounded-r-sm"
                    style={{
                      width: `${Math.max(1, (b.valor / max) * 100)}%`,
                      background: b.destaque
                        ? "var(--anomalia)"
                        : "var(--tinta-3)",
                    }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </Painel>
        <Painel explicacao="Medidas de quão raro é o agrupamento: z indica quantos desvios acima do esperado; p e q indicam a chance de acontecer por acaso (q já corrigida para muitos testes). A régua posiciona a raridade de “comum” a “1 em 1 trilhão”.">
          <div className="mb-3 flex justify-between">
            <span className="text-sm font-semibold">Estatísticas</span>
            <SeloAnomalia ativo={c.anomalia} />
          </div>
          <dl className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1.5 text-sm">
            <dt className="text-tinta-3">z na zona</dt>
            <dd className="num text-right">{z(c.z_local)}</dd>
            <dt className="text-tinta-3">z pelos vizinhos</dt>
            <dd className="num text-right">{z(c.z_vizinhanca)}</dd>
            <dt className="text-tinta-3">z pelo Brasil</dt>
            <dd className="num text-right">{z(c.z_brasil)}</dd>
            <dt className="text-tinta-3">q (zona / vizinhos)</dt>
            <dd className="num text-right">
              {pValor(c.q_local)} / {pValor(c.q_vizinhanca)}
            </dd>
            <dt className="text-tinta-3">p combinado</dt>
            <dd className="num text-right">{pValor(c.p_combinado)}</dd>
            <dt className="text-tinta-3">Votos do candidato na zona</dt>
            <dd className="num text-right">{pct(c.share_zona)} dos válidos</dd>
          </dl>
          <p className="text-tinta-3 mt-4 mb-1 text-xs">Raridade</p>
          <ReguaRaridade
            compacta
            faixas={[
              {
                nome: "Cluster",
                marcas: [
                  { id: c.id, p: c.p_combinado, rotulo: "Este cluster" },
                ],
              },
            ]}
          />
        </Painel>
      </div>

      {v && (
        <Painel
          titulo="Verificações automáticas"
          className="mt-6"
          acao={<SeloResumo r={v.resumo} />}
          explicacao="O que o sistema já conferiu sobre este agrupamento: em quantos locais de votação as seções estão, se há locais de perfil próprio e se os boletins de urna batem com o arquivo publicado."
        >
          <ListaChecagens checagens={v.checagens} />
        </Painel>
      )}

      <Painel
        titulo={`Seções do cluster · ${locais} ${locais === 1 ? "local" : "locais"} de votação`}
        className="mt-6"
        explicacao="As seções que tiveram exatamente esse número de votos, com o local de votação de cada uma. Seções do mesmo local costumam ter eleitorado parecido: muitas seções do agrupamento num mesmo local tornam a coincidência menos surpreendente."
      >
        <Tabela legenda="Seções do cluster">
          <thead>
            <tr>
              <th className={th}>Seção</th>
              <th className={th}>Município</th>
              <th className={th}>Local de votação</th>
              <th className={thNum}>Aptos</th>
              <th className={thNum}>Válidos</th>
              <th className={thNum}>Votos</th>
            </tr>
          </thead>
          <tbody>
            {c.secoes.map((s) => (
              <tr key={`${s.cd_municipio}-${s.nr_secao}`}>
                <td className={td}>
                  <Link
                    href={`/secoes/${s.sg_uf}/${s.cd_municipio}/${s.nr_zona}/${s.nr_secao}`}
                    className="hover:text-serie-1 font-medium"
                  >
                    {s.nr_secao}
                  </Link>
                </td>
                <td className={td}>{nomeCurto(s.nm_municipio)}</td>
                <td className={td}>
                  {s.nm_local_votacao ? nomeCurto(s.nm_local_votacao) : "—"}
                  {s.nr_local_votacao && (
                    <span className="text-tinta-3 num ml-1 text-xs">
                      #{s.nr_local_votacao}
                    </span>
                  )}
                </td>
                <td className={tdNum}>{numero(s.qt_aptos)}</td>
                <td className={tdNum}>{numero(s.qt_validos)}</td>
                <td className={tdNum}>{s.qt_votos}</td>
              </tr>
            ))}
          </tbody>
        </Tabela>
      </Painel>
    </>
  );
}
