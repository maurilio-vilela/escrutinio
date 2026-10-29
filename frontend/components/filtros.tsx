/** Barra de filtros como formulário GET: o estado vive na URL. */
export function BarraFiltros({
  children,
  acao,
}: {
  children: React.ReactNode;
  acao: string;
}) {
  return (
    <form
      action={acao}
      method="get"
      className="border-linha bg-superficie mb-5 flex flex-wrap items-end gap-3 rounded-md border p-3"
    >
      {children}
      <button
        type="submit"
        className="bg-tinta text-plano rounded px-3 py-1.5 text-sm font-medium hover:opacity-90"
      >
        Aplicar filtros
      </button>
    </form>
  );
}

export function Campo({
  rotulo,
  children,
}: {
  rotulo: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex min-w-[8rem] flex-col gap-1 text-xs">
      <span className="text-tinta-3">{rotulo}</span>
      {children}
    </label>
  );
}

export const classeSelect =
  "border-linha bg-superficie-2 text-tinta rounded border px-2 py-1.5 text-sm";

export function Selecao({
  nome,
  valor,
  opcoes,
  vazio = "Todos",
}: {
  nome: string;
  valor?: string;
  opcoes: { valor: string; rotulo: string }[];
  vazio?: string | null;
}) {
  return (
    <select name={nome} defaultValue={valor ?? ""} className={classeSelect}>
      {vazio !== null && <option value="">{vazio}</option>}
      {opcoes.map((o) => (
        <option key={o.valor} value={o.valor}>
          {o.rotulo}
        </option>
      ))}
    </select>
  );
}

export function Marcador({
  nome,
  rotulo,
  marcado,
}: {
  nome: string;
  rotulo: string;
  marcado: boolean;
}) {
  return (
    <label className="text-tinta-2 flex items-center gap-2 py-1.5 text-sm">
      <input
        type="checkbox"
        name={nome}
        value="true"
        defaultChecked={marcado}
        className="accent-[var(--anomalia)]"
      />
      {rotulo}
    </label>
  );
}

/** Lê um parâmetro de busca (string única). */
export function param(
  sp: Record<string, string | string[] | undefined>,
  k: string,
): string | undefined {
  const v = sp[k];
  return Array.isArray(v) ? v[0] : v || undefined;
}

export function inteiro(v: string | undefined): number | undefined {
  if (!v) return undefined;
  const n = Number.parseInt(v, 10);
  return Number.isFinite(n) ? n : undefined;
}

export function hrefCom(
  base: string,
  params: Record<string, string | number | boolean | undefined | null>,
) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "" && v !== false)
      q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `${base}?${s}` : base;
}
