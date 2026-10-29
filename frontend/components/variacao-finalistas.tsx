import Link from "next/link";
import { hrefCom } from "./filtros";
import { Painel, Tabela, td, tdNum, th, thNum } from "./ui";
import { nomeCurto, numero, pct, pp } from "@/lib/formato";
import type { ResumoFinalista, VariacaoFinalistas } from "@/lib/tipos";
import { corPartido, rotuloCandidato } from "@/lib/votos";

function sinal(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return `${v > 0 ? "+" : ""}${numero(v)}`;
}

/** Valor com seta: queda nunca é indicada só por cor. */
function Variacao({
  v,
  texto,
}: {
  v: number | null | undefined;
  texto: string;
}) {
  if (v === null || v === undefined) return <>—</>;
  return v < 0 ? (
    <span className="text-tinta font-semibold">
      <span aria-label="caiu">▼ </span>
      {texto}
    </span>
  ) : (
    <span>
      <span className="text-tinta-3" aria-label="cresceu">
        ▲{" "}
      </span>
      {texto}
    </span>
  );
}

/**
 * Como cada finalista variou do 1º para o 2º turno em cada UF ou município.
 * Todas as contagens e diferenças vêm prontas da API.
 */
export function PainelVariacao({
  v,
  uf,
}: {
  v: VariacaoFinalistas;
  uf?: string;
}) {
  const unidade = v.nivel === "uf" ? "UFs" : "municípios";
  const total = `${numero(v.n_regioes)} ${unidade}`;
  const nome = (f: ResumoFinalista) =>
    rotuloCandidato({ ...f, nm_urna: f.nm_votavel });
  const lider = v.finalistas.find(
    (f) => f.regioes_maior_ganho_votos === v.n_regioes,
  );
  const outro = v.finalistas.find((f) => f !== lider);
  const nomeRegiao = (r: VariacaoFinalistas["regioes"][number]) =>
    v.nivel === "uf"
      ? r.sg_uf === "ZZ"
        ? "Exterior"
        : r.sg_uf
      : nomeCurto(r.nm_municipio);
  const lista = (nomes: string[]) => {
    const n = nomes.map((x) => (v.nivel === "uf" ? x : nomeCurto(x)));
    return n.length > 25
      ? `${n.slice(0, 25).join(", ")} e mais ${n.length - 25}`
      : n.join(", ");
  };
  return (
    <Painel
      titulo="Do 1º para o 2º turno: como cada finalista variou"
      explicacao={`Compara, em cada ${v.nivel === "uf" ? "UF" : "município"}, o resultado de cada finalista no 1º e no 2º turno: quantos votos ganhou ou perdeu e quanto sua fatia dos votos válidos subiu ou caiu, em pontos percentuais. Os cartões resumem em quantos lugares cada um cresceu; a tabela mostra lugar a lugar, com ▼ nas quedas e, na última coluna, quem ganhou mais votos.`}
      className="mt-6"
    >
      {lider && outro && (
        <p className="titulo mb-4 text-xl leading-snug font-semibold md:text-2xl">
          {v.n_regioes === 1
            ? "No único recorte"
            : v.nivel === "uf"
              ? `Em todas as ${total}${uf ? "" : " (com DF e exterior)"},`
              : `Em todos os ${total},`}{" "}
          {nome(lider)} ganhou mais votos que {nome(outro)} do 1º para o 2º
          turno.
        </p>
      )}
      <div className="mb-5 grid gap-4 md:grid-cols-2">
        {v.finalistas.map((f) => (
          <div
            key={f.nr_votavel}
            className="border-linha rounded border border-t-4 p-3"
            style={{ borderTopColor: corPartido(f.sg_partido) }}
          >
            <div className="mb-1 font-semibold">{nome(f)}</div>
            <div className="num text-lg">
              {sinal(f.delta_votos)} votos{" "}
              <span className="text-tinta-2 text-sm">
                ({pp(f.delta_share)})
              </span>
            </div>
            <div className="num text-tinta-3 mb-2 text-xs">
              {numero(f.votos_t1)} → {numero(f.votos_t2)} · {pct(f.share_t1)} →{" "}
              {pct(f.share_t2)} dos válidos
            </div>
            <ul className="text-tinta-2 space-y-1 text-sm">
              <li>
                Ganhou votos em <b>{f.regioes_cresceu_votos}</b> de {total}
                {f.regioes_caiu_votos > 0 && (
                  <>
                    ; perdeu em <b>{f.regioes_caiu_votos}</b>:{" "}
                    {lista(f.caiu_votos_em)}
                  </>
                )}
                .
              </li>
              <li>
                Aumentou a fatia dos válidos em <b>{f.regioes_cresceu_share}</b>{" "}
                de {total}
                {f.regioes_caiu_share > 0 && (
                  <>
                    ; diminuiu em <b>{f.regioes_caiu_share}</b>:{" "}
                    {lista(f.caiu_share_em)}
                  </>
                )}
                .
              </li>
              <li>
                Ganhou mais votos que o adversário em{" "}
                <b>{f.regioes_maior_ganho_votos}</b> de {total}.
              </li>
            </ul>
          </div>
        ))}
      </div>
      <div className="lg:max-h-[32rem] lg:overflow-y-auto">
        <Tabela legenda={`Variação dos finalistas por ${unidade}`} compacta>
          <thead>
            <tr>
              <th className={th}>{v.nivel === "uf" ? "UF" : "Município"}</th>
              {v.finalistas.map((f) => (
                <th key={f.nr_votavel} className={thNum}>
                  <span style={{ color: corPartido(f.sg_partido) }} aria-hidden>
                    ●{" "}
                  </span>
                  {f.sg_partido ?? f.nr_votavel}: votos (% válidos)
                </th>
              ))}
              <th className={th}>Ganhou mais votos</th>
            </tr>
          </thead>
          <tbody>
            {v.regioes.map((r) => {
              const quem = v.finalistas.find(
                (f) => f.nr_votavel === r.maior_ganho_votos,
              );
              return (
                <tr key={`${r.sg_uf}-${r.cd_municipio}`}>
                  <td className={td}>
                    <Link
                      className="hover:text-serie-1"
                      href={
                        v.nivel === "uf"
                          ? hrefCom("/mapa/votos", {
                              uf: r.sg_uf,
                              visao: "ganho",
                            })
                          : hrefCom("/comparativo", {
                              uf: r.sg_uf,
                              municipio: r.cd_municipio ?? undefined,
                            })
                      }
                    >
                      {nomeRegiao(r)}
                    </Link>
                  </td>
                  {v.finalistas.map((f) => {
                    const x = r.finalistas.find(
                      (y) => y.nr_votavel === f.nr_votavel,
                    );
                    return (
                      <td key={f.nr_votavel} className={tdNum}>
                        <span data-filtro={x?.delta_votos ?? ""}>
                          <Variacao
                            v={x?.delta_votos}
                            texto={sinal(x?.delta_votos)}
                          />
                        </span>
                        <span className="text-tinta-3 block text-[11px]">
                          <Variacao
                            v={x?.delta_share}
                            texto={pp(x?.delta_share).replace(/^[+−]/, "")}
                          />
                        </span>
                      </td>
                    );
                  })}
                  <td className={td}>
                    {quem ? (
                      <>
                        <span
                          aria-hidden
                          className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full align-middle"
                          style={{ background: corPartido(quem.sg_partido) }}
                        />
                        {quem.sg_partido ?? quem.nr_votavel}
                      </>
                    ) : (
                      "empate"
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </Tabela>
      </div>
      <p className="text-tinta-3 mt-2 text-xs">
        ▼ indica queda. Diferenças em votos e em pontos percentuais da fatia de
        votos válidos; o total de válidos também muda entre os turnos, por isso
        um candidato pode perder votos e ainda assim aumentar a fatia.
      </p>
    </Painel>
  );
}
