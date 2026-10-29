import { api, tentar } from "@/lib/api";
import { FaixaProcedencia } from "./faixa-procedencia";
import { Navegacao } from "./navegacao";

/** Estrutura comum: trilho de navegação + faixa de procedência + conteúdo. */
export async function Casca({ children }: { children: React.ReactNode }) {
  const meta = await tentar(api.meta());
  return (
    <div className="min-h-screen md:grid md:grid-cols-[13.5rem_1fr]">
      <Navegacao />
      <div className="min-w-0">
        <FaixaProcedencia meta={meta.ok ? meta.dados : null} />
        <main className="mx-auto max-w-[100rem] px-4 pt-6 pb-16 md:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
