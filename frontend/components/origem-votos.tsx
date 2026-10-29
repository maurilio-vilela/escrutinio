import { Painel, Tabela, td, tdNum, th, thNum } from "./ui";
import { numero } from "@/lib/formato";
import type { ComparativoTurnos, FonteVotos } from "@/lib/tipos";
import { corPartido, rotuloCandidato } from "@/lib/votos";

const NOMES_FONTE: Record<FonteVotos["fonte"], string> = {
  outros_t1: "Demais candidatos do 1º turno",
  abstencoes: "Queda das abstenções",
  brancos: "Queda dos brancos",
  nulos: "Queda dos nulos",
  aptos: "Variação de aptos",
  residuo: "Resíduo (seções sem um dos turnos)",
};

const NOMES_FONTE_ESTIMADA: Record<string, string> = {
  outros_t1: "Demais candidatos do 1º turno",
  comparecimento: "Variação do comparecimento",
  brancos: "Queda dos brancos",
  nulos: "Queda dos nulos",
};

const TOM_FONTE: Record<FonteVotos["fonte"], string> = {
  outros_t1: "var(--seq-4)",
  abstencoes: "var(--seq-3)",
  brancos: "var(--seq-2)",
  nulos: "var(--seq-1)",
  aptos: "var(--eixo)",
  residuo: "var(--linha)",
};

function sinal(v: number): string {
  return `${v > 0 ? "+" : ""}${numero(v)}`;
}

function pct1(x: number): string {
  return `${x.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
}

/**
 * De onde vieram os votos acrescidos no 2º turno. O balanço é exato; a
 * divisão por candidato é estimativa (regressão ecológica, feita na API).
 * Larguras das barras são só escala de exibição dos números da API.
 */
export function OrigemVotos({ o }: { o: ComparativoTurnos }) {
  const positivas = o.fontes.filter((f) => f.votos > 0);
  const negativas = o.fontes.filter((f) => f.votos < 0);
  const escala = Math.max(
    1,
    ...positivas.map((f) => f.votos),
    ...negativas.map((f) => -f.votos),
  );
  const totalPositivo = positivas.reduce((a, f) => a + f.votos, 0) || 1;
  return (
    <Painel
      titulo="De onde vieram os votos acrescidos no 2º turno"
      explicacao={
        <>
          Os finalistas ganharam juntos{" "}
          <strong className="num text-tinta">
            {numero(o.ganho_conjunto_finalistas)}
          </strong>{" "}
          votos do 1º para o 2º turno. Este quadro mostra de onde esses votos
          saíram: dos eleitores dos candidatos eliminados, de quem deixou de se
          abster e de quem deixou de votar em branco ou nulo. O balanço é uma
          conta exata sobre todas as {numero(o.secoes_no_escopo)} seções do
          recorte. A barra mostra o peso de cada fonte no total, e a tabela traz
          os votos de cada uma.
        </>
      }
    >
      <div
        className="mb-2 flex h-4 w-full overflow-hidden rounded-sm"
        role="img"
        aria-label="Composição do ganho dos finalistas por fonte"
      >
        {positivas.map((f) => (
          <span
            key={f.fonte}
            title={`${NOMES_FONTE[f.fonte]}: ${numero(f.votos)}`}
            style={{
              width: `${(100 * f.votos) / totalPositivo}%`,
              background: TOM_FONTE[f.fonte],
            }}
            className="border-superficie h-full border-r-2 last:border-r-0"
          />
        ))}
      </div>
      <Tabela legenda="Balanço das fontes" compacta>
        <thead>
          <tr>
            <th className={th}>Fonte</th>
            <th className={thNum}>Votos cedidos aos finalistas</th>
            <th className={`${th} w-1/3`}>
              <span className="sr-only">Escala</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {o.fontes
            .filter((f) => f.fonte !== "residuo" || f.votos !== 0)
            .map((f) => (
              <tr key={f.fonte}>
                <td className={td}>
                  <span
                    aria-hidden
                    className="mr-2 inline-block h-2.5 w-2.5 rounded-sm align-middle"
                    style={{ background: TOM_FONTE[f.fonte] }}
                  />
                  {NOMES_FONTE[f.fonte]}
                </td>
                <td className={tdNum}>
                  {f.votos > 0 ? "+" : ""}
                  {numero(f.votos)}
                </td>
                <td className={td}>
                  <span
                    className="block h-2 rounded-sm"
                    style={{
                      width: `${(100 * Math.abs(f.votos)) / escala}%`,
                      background:
                        f.votos >= 0 ? TOM_FONTE[f.fonte] : "var(--tinta-3)",
                    }}
                  />
                </td>
              </tr>
            ))}
        </tbody>
      </Tabela>
      {negativas.length > 0 && (
        <p className="text-tinta-3 mt-2 text-xs">
          Valores negativos: a fonte cresceu no 2º turno e, em vez de ceder,
          recebeu eleitores.
        </p>
      )}

      <h3 className="mt-6 mb-1 text-sm font-semibold">
        Para qual finalista foi cada fonte (estimativa)
      </h3>
      <p className="text-tinta-2 mb-3 text-sm">
        O voto é secreto: a divisão por candidato não pode ser contada, só
        estimada pela relação entre as seções (regressão ecológica). A
        estimativa livre vem com intervalo de confiança de 95%; a limitada força
        cada taxa a ficar entre 0% e 100%.
      </p>
      {!o.estimativa_disponivel ? (
        <p className="text-tinta-3 text-sm">
          Poucas seções comparáveis neste recorte para estimar a divisão.
        </p>
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {o.finalistas.map((f) => (
            <div key={f.nr_votavel} className="border-linha rounded border p-3">
              <div className="mb-2 flex items-baseline justify-between gap-2">
                <span className="font-semibold">
                  <span
                    aria-hidden
                    className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full align-middle"
                    style={{ background: corPartido(f.sg_partido) }}
                  />
                  {rotuloCandidato({ ...f, nm_urna: f.nm_votavel })}
                </span>
                <span className="num text-tinta-2 text-sm">
                  {numero(f.votos_t1)} → {numero(f.votos_t2)} (
                  {sinal(f.ganho_votos)})
                </span>
              </div>
              <Tabela
                legenda={`Transferência estimada para ${f.nm_votavel}`}
                compacta
              >
                <thead>
                  <tr>
                    <th className={th}>Fonte</th>
                    <th className={thNum}>Votos da fonte</th>
                    <th className={thNum}>Livre (IC 95%)</th>
                    <th className={thNum}>Limitada a 0–100%</th>
                  </tr>
                </thead>
                <tbody>
                  {f.transferencias.map((t) => (
                    <tr key={t.fonte}>
                      <td className={td}>
                        {NOMES_FONTE_ESTIMADA[t.fonte] ?? t.descricao}
                      </td>
                      <td className={tdNum}>
                        <span data-filtro={t.votos_fonte}>
                          {sinal(t.votos_fonte)}
                        </span>
                        {t.votos_fonte < 0 && (
                          <span className="text-tinta-3 block text-[11px]">
                            a fonte encolheu
                          </span>
                        )}
                      </td>
                      <td className={tdNum}>
                        {t.plausivel ? (
                          <>
                            <span data-filtro={t.pct_para_candidato}>
                              {pct1(t.pct_para_candidato)}
                            </span>
                            <span className="text-tinta-2 block text-[11px]">
                              ≈ {sinal(t.votos_estimados)} votos
                            </span>
                            <span className="text-tinta-3 block text-[11px]">
                              IC {pct1(t.ic95_inferior_pct)} a{" "}
                              {pct1(t.ic95_superior_pct)}
                            </span>
                          </>
                        ) : (
                          <span
                            className="text-tinta-3"
                            title={`Estimativa livre fora de 0–100% (${pct1(t.pct_para_candidato)})`}
                          >
                            inconclusiva
                            <span className="block text-[11px]">
                              livre: {pct1(t.pct_para_candidato)}
                            </span>
                          </span>
                        )}
                      </td>
                      <td className={tdNum}>
                        <span data-filtro={t.pct_limitada_0_100}>
                          {pct1(t.pct_limitada_0_100)}
                        </span>
                        <span className="text-tinta-2 block text-[11px]">
                          ≈ {sinal(t.votos_estimados_limitada)} votos
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </Tabela>
            </div>
          ))}
        </div>
      )}
      <ul className="text-tinta-3 mt-4 list-disc space-y-1 pl-5 text-xs">
        {o.ressalvas.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>
    </Painel>
  );
}
