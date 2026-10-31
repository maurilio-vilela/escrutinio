import Link from "next/link";
import type { Metadata } from "next";
import { pagina } from "@/lib/metadados";
import {
  ListaChecagens,
  NOMES_RESUMO,
  SeloResumo,
} from "@/components/checagens";
import { ComoFunciona } from "@/components/como-funciona";
import { hrefCom, param } from "@/components/filtros";
import { Chips } from "@/components/abas-mapa";
import { Cabecalho, Erro, Paginacao, Painel, Vazio } from "@/components/ui";
import { api, tentar } from "@/lib/api";
import { nomeCurto, numero } from "@/lib/formato";
import type { ResumoVerificacao, VerificacaoAlarme } from "@/lib/tipos";

export const metadata: Metadata = pagina(
  "Verificações",
  "Os alarmes estatísticos que mais se repetem, com o que cada um mede e onde aparecem.",
);
export const dynamic = "force-dynamic";

const MODULOS: { chave: VerificacaoAlarme["modulo"]; rotulo: string }[] = [
  { chave: "variacao", rotulo: "Variações entre turnos" },
  { chave: "salto_zero", rotulo: "Saltos a partir de zero" },
  { chave: "repeticao", rotulo: "Repetições" },
  { chave: "digitos", rotulo: "Último dígito" },
  { chave: "biometria", rotulo: "Biometria" },
];
const RESUMOS: ResumoVerificacao[] = [
  "atencao",
  "sem_explicacao_nos_dados",
  "possivel_explicacao",
];

type SP = Promise<Record<string, string | string[] | undefined>>;

function hrefAlarme(v: VerificacaoAlarme): string {
  if (v.nr_secao !== null && v.cd_municipio !== null)
    return `/secoes/${v.sg_uf}/${v.cd_municipio}/${v.nr_zona}/${v.nr_secao}`;
  if (v.modulo === "repeticao")
    return `/repeticoes/${encodeURIComponent(v.alarme_id)}`;
  return hrefCom("/benford", { uf: v.sg_uf, apenas_anomalias: "true" });
}

export default async function PaginaVerificacoes({
  searchParams,
}: {
  searchParams: SP;
}) {
  const sp = await searchParams;
  const modulo = param(sp, "modulo");
  const resumo = param(sp, "resumo");
  const cursor = param(sp, "cursor");
  const [cont, lista] = await Promise.all([
    tentar(api.verificacoesResumo()),
    tentar(api.verificacoes({ modulo, resumo, limite: 30, cursor })),
  ]);
  if (!cont.ok) return <Erro mensagem={cont.erro} />;
  const total = (m?: string, r?: string) =>
    cont.dados
      .filter((x) => (!m || x.modulo === m) && (!r || x.resumo === r))
      .reduce((a, x) => a + x.alarmes, 0);
  const base = { modulo, resumo };

  return (
    <>
      <Cabecalho
        sobre="O que os dados já respondem sobre cada alarme"
        titulo="Verificações automáticas"
      >
        <p>
          Para cada alarme, o sistema confere sozinho o que dá para conferir com
          os dados públicos: o boletim de urna contra o arquivo publicado, o
          local de votação, os eleitores aptos, a agregação de seções e o
          horário da urna. O que depende de documento fora do sistema fica
          marcado para conferência manual.
        </p>
      </Cabecalho>

      <ComoFunciona titulo="Como ler as verificações" aberto={false}>
        <section>
          <h3>Cada checagem</h3>
          <ul>
            <li>
              <b>✓ confere:</b> o dado bate e não traz nem explicação nem
              problema.
            </li>
            <li>
              <b>◐ explicação nos dados:</b> há uma causa comum e legítima
              visível nos dados, como seção agregada a outra urna, eleitores
              remanejados no mesmo local, mudança de local ou local de perfil
              próprio (presídio, aldeia).
            </li>
            <li>
              <b>▲ atenção:</b> algo merece conferência, como boletim diferente
              do arquivo publicado, boletim ausente sem motivo ou horário
              atípico.
            </li>
            <li>
              <b>✎ fora do sistema:</b> depende de documento ou apuração local
              (ata da seção, ocorrências no dia).
            </li>
          </ul>
        </section>
        <section>
          <h3>O resumo do alarme</h3>
          <p>
            “Pede atenção” se alguma checagem pede; senão “Possível explicação
            nos dados” se alguma explica; senão “Sem explicação nos dados”, que
            é o caso em que a conferência fora do sistema mais importa.
          </p>
        </section>
      </ComoFunciona>

      <div className="mb-4 flex flex-col gap-2">
        <Chips
          rotulo="Alarme"
          opcoes={[
            {
              chave: "todos",
              rotulo: `Todos (${numero(total())})`,
              ativo: !modulo,
              href: hrefCom("/verificacoes", { resumo }),
            },
            ...MODULOS.map((m) => ({
              chave: m.chave,
              rotulo: `${m.rotulo} (${numero(total(m.chave))})`,
              ativo: modulo === m.chave,
              href: hrefCom("/verificacoes", {
                ...base,
                modulo: m.chave,
                cursor: undefined,
              }),
            })),
          ]}
        />
        <Chips
          rotulo="Resultado"
          opcoes={[
            {
              chave: "todos",
              rotulo: "Todos",
              ativo: !resumo,
              href: hrefCom("/verificacoes", { modulo }),
            },
            ...RESUMOS.map((r) => ({
              chave: r,
              rotulo: `${NOMES_RESUMO[r]} (${numero(total(modulo, r))})`,
              ativo: resumo === r,
              href: hrefCom("/verificacoes", {
                ...base,
                resumo: r,
                cursor: undefined,
              }),
            })),
          ]}
        />
      </div>

      {!lista.ok ? (
        <Erro mensagem={lista.erro} />
      ) : lista.dados.itens.length === 0 ? (
        <Vazio>Nenhum alarme com esses filtros.</Vazio>
      ) : (
        <div className="grid gap-4">
          {lista.dados.itens.map((v) => (
            <Painel key={`${v.modulo}-${v.alarme_id}`}>
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                <Link
                  href={hrefAlarme(v)}
                  className="hover:text-serie-1 font-semibold"
                >
                  {MODULOS.find((m) => m.chave === v.modulo)?.rotulo}:{" "}
                  {nomeCurto(v.nm_municipio)}/{v.sg_uf}
                  {v.nr_zona !== null && ` · zona ${v.nr_zona}`}
                  {v.nr_secao !== null && ` · seção ${v.nr_secao}`}
                </Link>
                <SeloResumo r={v.resumo} />
              </div>
              <ListaChecagens checagens={v.checagens} />
            </Painel>
          ))}
          <Paginacao
            total={lista.dados.total}
            exibidos={lista.dados.itens.length}
            proximo={lista.dados.proximo_cursor}
            montarHref={(c) =>
              hrefCom("/verificacoes", { ...base, cursor: c ?? undefined })
            }
          />
        </div>
      )}
    </>
  );
}
