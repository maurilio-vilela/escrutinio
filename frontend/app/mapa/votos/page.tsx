import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { AbasMapa, Chips } from "@/components/abas-mapa";
import { hrefCom, inteiro, param } from "@/components/filtros";
import { PainelVariacao } from "@/components/variacao-finalistas";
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
  td,
  tdNum,
  th,
  thNum,
} from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { projetar } from "@/lib/mapa";
import { nomeCurto, numero, pct, pp } from "@/lib/formato";
import type { Candidato, VotosRegiao } from "@/lib/tipos";
import {
  ROTULOS_GANHO,
  ROTULOS_MARGEM,
  ROTULOS_SHARE,
  classeDisputa,
  classeGanho,
  classeShare,
  corDisputa,
  corPartido,
  corRampa,
  rotuloCandidato,
} from "@/lib/votos";

export const metadata: Metadata = pagina(
  "Mapa de votos",
  "Mapa da disputa presidencial por município, nos dois turnos de 2026.",
);
export const dynamic = "force-dynamic";

type Visao = "disputa" | "candidato" | "ganho";
const VISOES: { chave: Visao; rotulo: string }[] = [
  { chave: "disputa", rotulo: "Disputa entre os finalistas" },
  { chave: "candidato", rotulo: "Votos de um candidato" },
  { chave: "ganho", rotulo: "Ganho do 1º para o 2º turno" },
];

type SP = Promise<Record<string, string | string[] | undefined>>;

export default async function MapaVotos({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const uf = param(sp, "uf");
  const visao: Visao = (VISOES.find((v) => v.chave === param(sp, "visao"))
    ?.chave ?? "disputa") as Visao;
  const turnoPedido = inteiro(param(sp, "turno")) === 2 ? 2 : 1;
  const turno = visao === "ganho" ? 2 : turnoPedido;

  const [malha, regioes, cands, resumo, variacao] = await Promise.all([
    tentar(uf ? api.geoMunicipios(uf) : api.geoUfs()),
    tentar(api.votosRegioes(uf)),
    tentar(api.candidatos(1)),
    tentar(api.comparativoResumo({ uf })),
    tentar(api.variacaoFinalistas(uf)),
  ]);
  if (!regioes.ok) return <Erro mensagem={regioes.erro} />;
  if (!cands.ok) return <Erro mensagem={cands.erro} />;

  const candidatos = cands.dados.filter((c) => c.tipo === "candidato");
  const finalistas = candidatos.filter((c) => c.finalista);
  const [fa, fb] = finalistas;
  const porNr = new Map(candidatos.map((c) => [c.nr_votavel, c]));
  const nome = (nr: number | null) => {
    const c = nr === null ? undefined : porNr.get(nr);
    return c ? rotuloCandidato(c) : nr === null ? "—" : `nº ${nr}`;
  };
  const opcoesCandidato =
    visao === "ganho" || turno === 2 ? finalistas : candidatos;
  const nrPedido = inteiro(param(sp, "candidato"));
  const escolhido =
    opcoesCandidato.find((c) => c.nr_votavel === nrPedido) ??
    opcoesCandidato[0];

  const valores: Record<string, ValorArea> = {};
  for (const r of regioes.dados) {
    const chave = uf ? String(r.cd_municipio) : r.sg_uf;
    const v = (nr?: number) => r.candidatos.find((c) => c.nr_votavel === nr);
    const a = v(fa?.nr_votavel);
    const b = v(fb?.nr_votavel);
    const e = v(escolhido?.nr_votavel);
    let cor: string;
    let linhas: string[];
    if (visao === "disputa") {
      const shareA =
        turno === 1 ? (a?.share_t1 ?? null) : (a?.share_t2 ?? null);
      const shareB =
        turno === 1 ? (b?.share_t1 ?? null) : (b?.share_t2 ?? null);
      cor = corDisputa(
        classeDisputa(shareA, shareB),
        fa?.sg_partido,
        fb?.sg_partido,
      );
      const venc = turno === 1 ? r.vencedor_t1 : r.vencedor_t2;
      const margem = turno === 1 ? r.margem_t1 : r.margem_t2;
      linhas = [
        `${nome(venc)} à frente por ${pp(margem).replace(/^[+−]/, "")}`,
        `${fa ? nome(fa.nr_votavel) : ""}: ${pct(shareA)}`,
        `${fb ? nome(fb.nr_votavel) : ""}: ${pct(shareB)}`,
      ];
      if (venc !== null && venc !== fa?.nr_votavel && venc !== fb?.nr_votavel)
        linhas.push("1º colocado não é finalista");
    } else if (visao === "candidato") {
      const share = turno === 1 ? (e?.share_t1 ?? null) : (e?.share_t2 ?? null);
      const votos = turno === 1 ? e?.votos_t1 : e?.votos_t2;
      cor = corRampa(escolhido?.sg_partido, classeShare(share));
      linhas = [`${pct(share)} dos válidos`, `${numero(votos)} votos`];
    } else {
      cor = corRampa(
        escolhido?.sg_partido,
        classeGanho(e?.delta_share ?? null),
      );
      linhas = [
        `${pct(e?.share_t1)} → ${pct(e?.share_t2)} (${pp(e?.delta_share)})`,
        `${numero(e?.votos_t1)} → ${numero(e?.votos_t2)} votos`,
        `diferença: ${(e?.delta_votos ?? 0) > 0 ? "+" : ""}${numero(e?.delta_votos)} votos`,
      ];
    }
    valores[chave] = {
      valor: 1,
      cor,
      linhas,
      href: uf
        ? hrefCom("/comparativo", {
            uf: r.sg_uf,
            municipio: r.cd_municipio ?? undefined,
          })
        : hrefCom("/mapa/votos", {
            uf: r.sg_uf,
            visao,
            turno: visao === "ganho" ? undefined : turno,
            candidato: escolhido?.nr_votavel,
          }),
    };
  }

  const legenda: ItemLegenda[] | React.ReactNode =
    visao === "disputa" ? (
      <LegendaDisputa
        a={fa ? nome(fa.nr_votavel) : "1º finalista"}
        b={fb ? nome(fb.nr_votavel) : "2º finalista"}
        siglaA={fa?.sg_partido}
        siglaB={fb?.sg_partido}
      />
    ) : (
      (visao === "candidato" ? ROTULOS_SHARE : ROTULOS_GANHO).map((r, i) => ({
        cor: corRampa(escolhido?.sg_partido, i),
        rotulo: r,
      }))
    );
  const rotuloMapa =
    visao === "disputa"
      ? `Margem entre os finalistas, ${turno}º turno`
      : visao === "candidato"
        ? `${escolhido ? nome(escolhido.nr_votavel) : ""}, ${turno}º turno`
        : `Ganho de ${escolhido ? nome(escolhido.nr_votavel) : ""} (pontos de share)`;

  const base = { uf, visao, turno, candidato: escolhido?.nr_votavel };
  const area = uf ? "município" : "UF";
  const nomeEsc = escolhido ? nome(escolhido.nr_votavel) : "o candidato";
  const explicaMapa =
    visao === "disputa"
      ? `Cada ${area} tem a cor do finalista que teve mais votos válidos no ${turno}º turno: azul para o PL, vermelho para o PT. Quanto mais escura a cor, maior a vantagem, medida em pontos percentuais. Passe o mouse para ver os números${uf ? "; clique num município para abrir o comparativo por seção" : "; clique numa UF para ver os municípios"}.`
      : visao === "candidato"
        ? `Fatia dos votos válidos que ${nomeEsc} recebeu em cada ${area} no ${turno}º turno. Quanto mais escura a cor, maior a votação. Passe o mouse para ver percentual e votos.`
        : `Quanto a fatia de ${nomeEsc} nos votos válidos mudou do 1º para o 2º turno em cada ${area}, em pontos percentuais. Cinza: não aumentou; quanto mais escura, maior o ganho. Passe o mouse para ver os votos dos dois turnos.`;
  const explicaLista =
    visao === "disputa"
      ? `Os mesmos números do mapa, em lista: para cada ${area}, a fatia dos votos válidos de cada finalista no ${turno}º turno e, abaixo, a quantidade de votos. Clique no título de uma coluna para ordenar.`
      : visao === "candidato"
        ? `Fatia dos votos válidos e quantidade de votos de ${nomeEsc} em cada ${area}, no ${turno}º turno. Clique no título de uma coluna para ordenar.`
        : `Fatia dos votos válidos de ${nomeEsc} no 1º e no 2º turno (votos abaixo) e a diferença de votos entre eles, por ${area}. Clique no título de uma coluna para ordenar.`;
  return (
    <>
      <Cabecalho
        sobre="Votos por candidato e partido"
        titulo={
          uf
            ? uf === "ZZ"
              ? "Exterior"
              : `Municípios de ${uf}`
            : "Brasil por UF"
        }
      >
        <p>
          Votos de cada candidato nos dois turnos e o que mudou entre eles.
          Percentuais sobre os votos válidos da região. Azul para o PL, vermelho
          para o PT e cinza para os demais partidos.
        </p>
      </Cabecalho>
      <AbasMapa atual="votos" uf={uf} />

      <div className="mb-4 flex flex-col gap-2">
        {uf && (
          <Link
            href={hrefCom("/mapa/votos", { ...base, uf: undefined })}
            className="text-serie-1 text-sm"
          >
            ← Brasil
          </Link>
        )}
        <Chips
          rotulo="Visão"
          opcoes={VISOES.map((v) => ({
            chave: v.chave,
            rotulo: v.rotulo,
            ativo: v.chave === visao,
            href: hrefCom("/mapa/votos", { ...base, visao: v.chave }),
          }))}
        />
        {visao !== "ganho" && (
          <Chips
            rotulo="Turno"
            opcoes={[1, 2].map((t) => ({
              chave: String(t),
              rotulo: `${t}º turno`,
              ativo: t === turno,
              href: hrefCom("/mapa/votos", { ...base, turno: t }),
            }))}
          />
        )}
        {visao !== "disputa" && (
          <Chips
            rotulo="Candidato"
            opcoes={opcoesCandidato.map((c) => ({
              chave: String(c.nr_votavel),
              rotulo: rotuloCandidato(c),
              ativo: c.nr_votavel === escolhido?.nr_votavel,
              href: hrefCom("/mapa/votos", {
                ...base,
                candidato: c.nr_votavel,
              }),
            }))}
          />
        )}
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_30rem]">
        <Painel titulo="Mapa" explicacao={explicaMapa}>
          {!malha.ok ? (
            <Erro
              mensagem={`Mapa indisponível: ${malha.erro} A tabela ao lado traz os mesmos números.`}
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
              rotuloMetrica={rotuloMapa}
              legenda={legenda}
              semDados="Sem dados"
            />
          )}
        </Painel>
        <Painel
          titulo={uf ? "Municípios" : "UFs"}
          explicacao={explicaLista}
          className="lg:max-h-[46rem] lg:overflow-y-auto"
        >
          <TabelaRegioes
            regioes={regioes.dados}
            uf={uf}
            visao={visao}
            turno={turno}
            fa={fa}
            fb={fb}
            escolhido={escolhido}
          />
        </Painel>
      </div>

      {variacao.ok && <PainelVariacao v={variacao.dados} uf={uf} />}

      {resumo.ok && (
        <Painel
          titulo={`Totais ${uf ? `de ${uf === "ZZ" ? "exterior" : uf}` : "do Brasil"}: todas as seções`}
          explicacao="Votos de cada candidato nos dois turnos, somando todas as seções, e a diferença (2º turno menos 1º). Quem não foi ao 2º turno aparece com a diferença negativa: são os votos que ficaram livres para os finalistas. No fim, brancos, nulos e abstenções."
          className="mt-6"
        >
          <Tabela legenda="Votos por candidato nos dois turnos" compacta>
            <thead>
              <tr>
                <th className={th}>Candidato</th>
                <th className={thNum}>1º turno (votos)</th>
                <th className={thNum}>2º turno (votos)</th>
                <th className={thNum}>Diferença (votos)</th>
              </tr>
            </thead>
            <tbody>
              {resumo.dados.candidatos.map((c) => (
                <tr key={c.nr_votavel}>
                  <td className={td}>
                    <MarcaFinalista nr={c.nr_votavel} fa={fa} fb={fb} />
                    {nome(c.nr_votavel)}
                  </td>
                  <td className={tdNum}>{numero(c.votos_t1)}</td>
                  <td className={tdNum}>
                    {c.finalista ? numero(c.votos_t2) : "—"}
                  </td>
                  <td className={tdNum}>{sinal(c.delta)}</td>
                </tr>
              ))}
              {(["brancos", "nulos", "abstencoes"] as const).map((k) => (
                <tr key={k}>
                  <td className={`${td} text-tinta-2`}>
                    {
                      {
                        brancos: "Brancos",
                        nulos: "Nulos",
                        abstencoes: "Abstenções",
                      }[k]
                    }
                  </td>
                  <td className={tdNum}>{numero(resumo.dados[k].t1)}</td>
                  <td className={tdNum}>{numero(resumo.dados[k].t2)}</td>
                  <td className={tdNum}>{sinal(resumo.dados[k].delta)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
          <p className="text-tinta-3 mt-3 text-xs">
            Quem não foi ao 2º turno aparece com a diferença negativa: são os
            votos que ficaram livres.{" "}
            <Link
              className="text-serie-1"
              href={hrefCom("/comparativo", { uf })}
            >
              Ver de onde vieram os votos acrescidos e o comparativo por seção →
            </Link>
          </p>
        </Painel>
      )}
    </>
  );
}

function LegendaDisputa({
  a,
  b,
  siglaA,
  siglaB,
}: {
  a: string;
  b: string;
  siglaA?: string | null;
  siglaB?: string | null;
}) {
  const linha = (sigla: string | null | undefined, nome: string) => (
    <div className="grid grid-cols-[minmax(9rem,auto)_repeat(4,minmax(0,5.5rem))] items-center gap-x-1">
      <span className="text-tinta-2 truncate pr-2 text-xs">
        {nome} à frente
      </span>
      {[1, 2, 3, 4].map((n) => (
        <span
          key={n}
          className="h-3 rounded-sm"
          style={{ background: corRampa(sigla, n) }}
        />
      ))}
    </div>
  );
  return (
    <div className="flex flex-col gap-1">
      {linha(siglaA, a)}
      {linha(siglaB, b)}
      <div className="text-tinta-3 grid grid-cols-[minmax(9rem,auto)_repeat(4,minmax(0,5.5rem))] gap-x-1 text-[11px]">
        <span className="pr-2">margem</span>
        {ROTULOS_MARGEM.map((r) => (
          <span key={r}>{r}</span>
        ))}
      </div>
    </div>
  );
}

function sinal(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return `${v > 0 ? "+" : ""}${numero(v)}`;
}

function MarcaFinalista({
  nr,
  fa,
  fb,
}: {
  nr: number;
  fa?: Candidato;
  fb?: Candidato;
}) {
  const c = nr === fa?.nr_votavel ? fa : nr === fb?.nr_votavel ? fb : null;
  const cor = c ? corPartido(c.sg_partido) : null;
  return cor ? (
    <span
      aria-hidden
      className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full align-middle"
      style={{ background: cor }}
    />
  ) : (
    <span aria-hidden className="mr-1.5 inline-block w-2.5" />
  );
}

function TabelaRegioes({
  regioes,
  uf,
  visao,
  turno,
  fa,
  fb,
  escolhido,
}: {
  regioes: VotosRegiao[];
  uf?: string;
  visao: Visao;
  turno: number;
  fa?: Candidato;
  fb?: Candidato;
  escolhido?: Candidato;
}) {
  const de = (r: VotosRegiao, nr?: number) =>
    r.candidatos.find((c) => c.nr_votavel === nr);
  const share = (r: VotosRegiao, nr?: number) => {
    const c = de(r, nr);
    return turno === 1 ? (c?.share_t1 ?? null) : (c?.share_t2 ?? null);
  };
  const ordenadas = [...regioes].sort((x, y) => {
    if (visao === "ganho")
      return (
        (de(y, escolhido?.nr_votavel)?.delta_share ?? -1) -
        (de(x, escolhido?.nr_votavel)?.delta_share ?? -1)
      );
    if (visao === "candidato")
      return (
        (share(y, escolhido?.nr_votavel) ?? -1) -
        (share(x, escolhido?.nr_votavel) ?? -1)
      );
    return (y.validos_t1 ?? 0) - (x.validos_t1 ?? 0);
  });
  const nomeRegiao = (r: VotosRegiao) =>
    uf ? nomeCurto(r.nm_municipio) : r.sg_uf === "ZZ" ? "Exterior" : r.sg_uf;
  const href = (r: VotosRegiao) =>
    uf
      ? hrefCom("/comparativo", {
          uf: r.sg_uf,
          municipio: r.cd_municipio ?? undefined,
        })
      : hrefCom("/mapa/votos", {
          uf: r.sg_uf,
          visao,
          turno,
          candidato: escolhido?.nr_votavel,
        });
  return (
    <Tabela legenda="Votos por região" compacta>
      <thead>
        <tr>
          <th className={th}>{uf ? "Município" : "UF"}</th>
          {visao === "disputa" ? (
            <>
              <th className={thNum}>
                <span style={{ color: corPartido(fa?.sg_partido) }} aria-hidden>
                  ●{" "}
                </span>
                {fa?.sg_partido ?? fa?.nr_votavel}
              </th>
              <th className={thNum}>
                <span style={{ color: corPartido(fb?.sg_partido) }} aria-hidden>
                  ●{" "}
                </span>
                {fb?.sg_partido ?? fb?.nr_votavel}
              </th>
            </>
          ) : visao === "candidato" ? (
            <>
              <th className={thNum}>% válidos</th>
              <th className={thNum}>Votos</th>
            </>
          ) : (
            <>
              <th className={thNum}>1º → 2º</th>
              <th className={thNum}>Diferença</th>
            </>
          )}
        </tr>
      </thead>
      <tbody>
        {ordenadas.map((r) => {
          const e = de(r, escolhido?.nr_votavel);
          return (
            <tr key={`${r.sg_uf}-${r.cd_municipio}`}>
              <td className={td}>
                <Link className="hover:text-serie-1" href={href(r)}>
                  {nomeRegiao(r)}
                </Link>
              </td>
              {visao === "disputa" ? (
                <>
                  {[fa, fb].map((f) => {
                    const c = de(r, f?.nr_votavel);
                    return (
                      <td key={f?.nr_votavel} className={tdNum}>
                        <span data-filtro={share(r, f?.nr_votavel) ?? ""}>
                          {pct(share(r, f?.nr_votavel))}
                        </span>
                        <span className="text-tinta-3 block text-[11px]">
                          {numero(turno === 1 ? c?.votos_t1 : c?.votos_t2)}{" "}
                          votos
                        </span>
                      </td>
                    );
                  })}
                </>
              ) : visao === "candidato" ? (
                <>
                  <td className={tdNum}>
                    {pct(share(r, escolhido?.nr_votavel))}
                  </td>
                  <td className={tdNum}>
                    {numero(turno === 1 ? e?.votos_t1 : e?.votos_t2)}
                  </td>
                </>
              ) : (
                <>
                  <td className={tdNum}>
                    {pct(e?.share_t1)} → {pct(e?.share_t2)}
                    <span className="text-tinta-3 block text-[11px]">
                      {numero(e?.votos_t1)} → {numero(e?.votos_t2)}
                    </span>
                  </td>
                  <td className={tdNum}>
                    {(e?.delta_votos ?? 0) > 0 ? "+" : ""}
                    {numero(e?.delta_votos)}
                  </td>
                </>
              )}
            </tr>
          );
        })}
      </tbody>
    </Tabela>
  );
}
