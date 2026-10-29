import { getMeta, type Meta } from "@/lib/api";

// Página renderizada a cada requisição: depende do estado da API.
export const dynamic = "force-dynamic";

async function carregarMeta(): Promise<Meta | null> {
  try {
    return await getMeta();
  } catch {
    return null;
  }
}

export default async function Home() {
  const meta = await carregarMeta();

  return (
    <main className="mx-auto max-w-3xl px-4 py-12">
      <h1 className="text-2xl font-semibold">
        Auditoria Estatística — Eleições 2026
      </h1>
      <p className="mt-2 text-sm opacity-70">
        Votação por seção, cargo Presidente, 1º e 2º turnos (dados abertos do
        TSE).
      </p>

      <section className="mt-8 rounded-lg border border-black/10 p-4 dark:border-white/15">
        <h2 className="font-medium">Status do sistema</h2>
        {meta ? (
          <dl className="mt-3 grid grid-cols-2 gap-y-1 text-sm">
            <dt className="opacity-70">API</dt>
            <dd>online (v{meta.versao})</dd>
            <dt className="opacity-70">Ambiente</dt>
            <dd>{meta.ambiente}</dd>
            <dt className="opacity-70">Banco analítico</dt>
            <dd>
              {meta.banco_disponivel ? "disponível" : "ainda não carregado"}
            </dd>
          </dl>
        ) : (
          <p className="mt-3 text-sm text-red-600 dark:text-red-400">
            API indisponível. Inicie o back-end com <code>make api</code>.
          </p>
        )}
      </section>

      <p className="mt-6 text-sm opacity-70">
        {meta?.ressalva ??
          "Anomalias estatísticas indicam onde olhar, não o que concluir."}
      </p>
    </main>
  );
}
