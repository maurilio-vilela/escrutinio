import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import { notFound } from "next/navigation";
import { hrefCom, param } from "@/components/filtros";
import { Chips } from "@/components/abas-mapa";
import {
  Cabecalho,
  Erro,
  LinkTexto,
  Painel,
  SeloAnomalia,
  Tabela,
  Vazio,
  td,
  tdNum,
  th,
  thNum,
} from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { nomeCurto, numero, pValor } from "@/lib/formato";
import type { Finalista, SecaoZona, TesteZona } from "@/lib/tipos";

export const dynamic = "force-dynamic";

type Params = Promise<{ uf: string; zona: string }>;
type SP = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({
  params,
}: {
  params: Params;
}): Promise<Metadata> {
  const { uf, zona } = await params;
  return pagina(
    `Zona ${zona}/${uf}`,
    `Alarmes estatísticos das seções da zona eleitoral ${zona} (${uf}), Eleições Presidenciais 2026.`,
  );
}

function nome(f: Finalista[], nr: number | null): string {
  const x = f.find((c) => c.nr_votavel === nr);
  return x ? nomeCurto(x.nome) : `nº ${nr}`;
}

function rotuloTeste(t: TesteZona, fin: Finalista[]): string {
  return t.criterio === "resultado"
    ? "Resultado idêntico dos dois finalistas"
    : `Empates de ${nome(fin, t.nr_votavel)}`;
}

/** Valor com a marca de quantas outras seções da zona repetem o mesmo número. */
function Valor({ v, iguais }: { v: number | null; iguais: number | null }) {
  const n = iguais ?? 0;
  return (
    <>
      {numero(v)}
      {n > 0 && (
        <span
          className={`ml-1 text-xs ${n >= 4 ? "text-anomalia-texto font-semibold" : "text-tinta-3"}`}
          title={`Outras ${n} seções da zona têm o mesmo número`}
        >
          ×{n + 1}
        </span>
      )}
    </>
  );
}

export default async function PaginaZona({
  params,
  searchParams,
}: {
  params: Params;
  searchParams: SP;
}) {
  const { uf, zona: zonaTxt } = await params;
  const sp = await searchParams;
  const zona = Number.parseInt(zonaTxt, 10);
  if (!/^[A-Z]{2}$/.test(uf) || !Number.isFinite(zona)) notFound();
  const filtro = param(sp, "secoes") ?? "todas";

  const r = await tentar(api.zona(uf, zona));
  if (!r.ok) {
    if (r.status === 404) notFound();
    return <Erro mensagem={r.erro} />;
  }
  const { zona: z, finalistas: fin, testes, repeticoes, secoes } = r.dados;
  const [a, b] = [fin[0]?.nr_votavel ?? null, fin[1]?.nr_votavel ?? null];
  const repete = (s: SecaoZona) =>
    (s.iguais_resultado_t1 ?? 0) > 0 || (s.iguais_resultado_t2 ?? 0) > 0;
  const repeteMuito = (s: SecaoZona) =>
    [s.iguais_a_t1, s.iguais_a_t2, s.iguais_b_t1, s.iguais_b_t2].some(
      (x) => (x ?? 0) >= 4,
    );
  const visiveis = secoes.filter((s) =>
    filtro === "identicas"
      ? repete(s)
      : filtro === "repetidas"
        ? repeteMuito(s) || repete(s)
        : filtro === "alarme"
          ? s.alarme_variacao
          : true,
  );
  const base = `/zonas/${uf}/${zona}`;
  const resumoVotos = (t: 1 | 2) => {
    const va = t === 1 ? z.votos_a_t1 : z.votos_a_t2;
    const vb = t === 1 ? z.votos_b_t1 : z.votos_b_t2;
    const val = t === 1 ? z.validos_t1 : z.validos_t2;
    const p = (v: number | null) =>
      val ? ` (${numero(((v ?? 0) / val) * 100, 1)}%)` : "";
    return `${nome(fin, a)} ${numero(va)}${p(va)} · ${nome(fin, b)} ${numero(vb)}${p(vb)}`;
  };

  return (
    <>
      <Cabecalho
        sobre={`${nomeCurto(z.nm_municipio_principal)}/${z.sg_uf}${z.n_municipios > 1 ? ` e mais ${z.n_municipios - 1} município${z.n_municipios > 2 ? "s" : ""}` : ""} · prioridade ${z.prioridade}`}
        titulo={`Zona ${z.nr_zona}/${z.sg_uf}`}
      >
        <p>
          {numero(z.n_secoes)} seções, {numero(z.aptos)} eleitores aptos no 2º
          turno. Votos válidos no 1º turno: {resumoVotos(1)}. No 2º turno:{" "}
          {resumoVotos(2)}.
        </p>
      </Cabecalho>

      <Painel
        titulo="Testes da zona"
        explicacao="Cada linha testa a zona inteira num turno. “Pares observados” conta os pares de seções com exatamente o mesmo número; “esperado” vem dos pares a 1 ou 2 votos de distância na própria zona. O alarme exige q-value abaixo de 5%, já corrigido pelo número de zonas testadas. Os valores mais repetidos mostram de onde vêm os pares."
        className="mb-6"
      >
        {testes.length === 0 ? (
          <Vazio>
            A zona tem poucas seções com votos suficientes para os testes.
          </Vazio>
        ) : (
          <Tabela legenda="Testes da zona" compacta>
            <thead>
              <tr>
                <th className={thNum}>Turno</th>
                <th className={th}>Critério</th>
                <th className={thNum}>Seções</th>
                <th className={thNum}>Pares observados</th>
                <th className={thNum}>Esperado</th>
                <th className={thNum}>p-value</th>
                <th className={thNum}>q-value</th>
                <th className={th}>Situação</th>
                <th className={th}>Valores mais repetidos</th>
              </tr>
            </thead>
            <tbody>
              {testes.map((t) => (
                <tr key={`${t.nr_turno}-${t.criterio}-${t.nr_votavel}`}>
                  <td className={tdNum}>{t.nr_turno}º</td>
                  <td className={td}>{rotuloTeste(t, fin)}</td>
                  <td className={tdNum}>{numero(t.n_secoes)}</td>
                  <td className={tdNum}>{numero(t.pares_obs)}</td>
                  <td className={tdNum}>{numero(t.pares_esp, 1)}</td>
                  <td className={tdNum}>{pValor(t.p_value)}</td>
                  <td className={tdNum}>{pValor(t.q_value)}</td>
                  <td className={td}>
                    <SeloAnomalia ativo={t.anomalia} />
                  </td>
                  <td className={`${td} text-xs`}>
                    {t.valores.length === 0
                      ? "—"
                      : t.valores
                          .slice(0, 5)
                          .map(
                            (v) =>
                              `${v.votos.map((x) => numero(x)).join(" e ")} votos em ${v.secoes} seções`,
                          )
                          .join("; ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        )}
      </Painel>

      <div className="mb-6 grid gap-6 lg:grid-cols-2">
        <Painel
          titulo="Alarmes das seções da zona"
          explicacao="Seções com alarme de variação entre turnos ou de biometria, contra o esperado se os alarmes do país se espalhassem pelo tamanho das zonas. Muito acima do esperado indica concentração."
        >
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-tinta-3">Variação entre turnos</dt>
            <dd className="num">{numero(z.alarmes_variacao)} seções</dd>
            <dt className="text-tinta-3">Biometria</dt>
            <dd className="num">{numero(z.alarmes_biometria)} seções</dd>
            <dt className="text-tinta-3">Total com alarme</dt>
            <dd className="num">
              {numero(z.secoes_com_alarme)} (esperado{" "}
              {numero(z.alarmes_esperados, 2)})
            </dd>
            <dt className="text-tinta-3">Concentração</dt>
            <dd>
              <SeloAnomalia ativo={z.concentracao} />{" "}
              <span className="text-tinta-3 num text-xs">
                q {pValor(z.q_concentracao)}
              </span>
            </dd>
            <dt className="text-tinta-3">Verificações que pedem atenção</dt>
            <dd className="num">
              {z.verificacoes_atencao > 0 ? (
                <LinkTexto
                  href={hrefCom("/verificacoes", { resumo: "atencao" })}
                >
                  {numero(z.verificacoes_atencao)}
                </LinkTexto>
              ) : (
                "0"
              )}
            </dd>
          </dl>
        </Painel>
        <Painel
          titulo="Repetições por valor nesta zona"
          explicacao="O teste valor a valor: um único número de votos repetido em muitas seções. Aparecem os testes mais raros da zona, com ou sem alarme."
        >
          {repeticoes.length === 0 ? (
            <Vazio>Nenhum valor repetido fora do comum nesta zona.</Vazio>
          ) : (
            <ul className="grid gap-1 text-sm">
              {repeticoes.slice(0, 8).map((x) => (
                <li key={x.id} className="flex flex-wrap items-baseline gap-2">
                  <Link
                    href={`/repeticoes/${x.id}`}
                    className="hover:text-serie-1"
                  >
                    <span className="num font-medium">{x.obs}</span> seções com{" "}
                    <span className="num font-medium">{x.qt_votos}</span> votos
                    para {nomeCurto(x.nm_votavel)} ({x.nr_turno}º turno)
                  </Link>
                  <span className="text-tinta-3 num text-xs">
                    p {pValor(x.p_combinado)}
                  </span>
                  {x.anomalia && <SeloAnomalia ativo />}
                </li>
              ))}
            </ul>
          )}
        </Painel>
      </div>

      <Painel
        titulo="Seções da zona"
        explicacao={
          <>
            Votos dos dois finalistas em cada seção, nos dois turnos. A marca ×N
            ao lado de um número diz quantas seções da zona, contando a própria,
            têm exatamente esse número no mesmo turno (em destaque a partir de
            ×5). “Mesmo resultado” aponta seções com os votos dos dois
            finalistas iguais aos de outra seção da zona.
          </>
        }
      >
        <div className="mb-3">
          <Chips
            rotulo="Seções"
            opcoes={[
              { chave: "todas", rotulo: `Todas (${numero(secoes.length)})` },
              {
                chave: "identicas",
                rotulo: `Mesmo resultado (${numero(secoes.filter(repete).length)})`,
              },
              {
                chave: "repetidas",
                rotulo: `Número repetido em 5+ seções (${numero(secoes.filter((s) => repeteMuito(s) || repete(s)).length)})`,
              },
              {
                chave: "alarme",
                rotulo: `Com alarme de variação (${numero(secoes.filter((s) => s.alarme_variacao).length)})`,
              },
            ].map((o) => ({
              ...o,
              ativo: filtro === o.chave,
              href: hrefCom(base, {
                secoes: o.chave === "todas" ? undefined : o.chave,
              }),
            }))}
          />
        </div>
        {visiveis.length === 0 ? (
          <Vazio>Nenhuma seção com esse filtro.</Vazio>
        ) : (
          <Tabela legenda="Seções da zona">
            <thead>
              <tr>
                <th className={thNum}>Seção</th>
                <th className={th}>Município</th>
                <th className={th}>Local</th>
                <th className={thNum}>Comparec. 1º</th>
                <th className={thNum}>Comparec. 2º</th>
                <th className={thNum}>{nome(fin, a)} 1º</th>
                <th className={thNum}>{nome(fin, a)} 2º</th>
                <th className={thNum}>{nome(fin, b)} 1º</th>
                <th className={thNum}>{nome(fin, b)} 2º</th>
                <th className={th}>Mesmo resultado</th>
              </tr>
            </thead>
            <tbody>
              {visiveis.map((s) => (
                <tr key={`${s.cd_municipio}-${s.nr_secao}`}>
                  <td className={tdNum}>
                    <Link
                      href={`/secoes/${uf}/${s.cd_municipio}/${zona}/${s.nr_secao}`}
                      className="hover:text-serie-1 font-medium"
                    >
                      {s.nr_secao}
                    </Link>
                    {s.alarme_variacao && (
                      <span
                        className="text-anomalia-texto ml-1"
                        title="Alarme de variação entre turnos"
                      >
                        ▲
                      </span>
                    )}
                  </td>
                  <td className={td}>{nomeCurto(s.nm_municipio)}</td>
                  <td className={`${td} text-tinta-2 text-xs`}>
                    {nomeCurto(s.nm_local_votacao)}
                  </td>
                  <td className={tdNum}>{numero(s.comparecimento_t1)}</td>
                  <td className={tdNum}>{numero(s.comparecimento_t2)}</td>
                  <td className={tdNum}>
                    <Valor v={s.votos_a_t1} iguais={s.iguais_a_t1} />
                  </td>
                  <td className={tdNum}>
                    <Valor v={s.votos_a_t2} iguais={s.iguais_a_t2} />
                  </td>
                  <td className={tdNum}>
                    <Valor v={s.votos_b_t1} iguais={s.iguais_b_t1} />
                  </td>
                  <td className={tdNum}>
                    <Valor v={s.votos_b_t2} iguais={s.iguais_b_t2} />
                  </td>
                  <td className={`${td} text-xs`}>
                    {[1, 2]
                      .map((t) => {
                        const n =
                          (t === 1
                            ? s.iguais_resultado_t1
                            : s.iguais_resultado_t2) ?? 0;
                        return n > 0
                          ? `${t}º turno: igual a ${n} seç${n > 1 ? "ões" : "ão"}`
                          : null;
                      })
                      .filter(Boolean)
                      .join(" · ") || <span className="text-tinta-3">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        )}
      </Painel>
    </>
  );
}
