/**
 * Bloco "Como funciona" no topo de uma página: explicação longa, em
 * linguagem leiga, recolhível (aberta por padrão) para não atrapalhar quem
 * já conhece a página.
 */
export function ComoFunciona({
  titulo,
  children,
  aberto = true,
}: {
  titulo: string;
  children: React.ReactNode;
  aberto?: boolean;
}) {
  return (
    <details
      open={aberto}
      className="border-linha bg-superficie group mb-6 rounded-md border"
    >
      <summary className="hover:bg-superficie-2 flex cursor-pointer list-none items-center justify-between gap-3 rounded-md px-4 py-3 md:px-5">
        <span className="font-semibold">{titulo}</span>
        <span className="text-tinta-3 text-xs">
          <span className="group-open:hidden">mostrar ▾</span>
          <span className="hidden group-open:inline">recolher ▴</span>
        </span>
      </summary>
      <div className="text-tinta-2 [&_h3]:text-tinta grid max-w-5xl gap-5 px-4 pb-5 text-sm leading-relaxed md:px-5 [&_h3]:mb-1.5 [&_h3]:font-semibold [&_li]:mb-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:pl-5">
        {children}
      </div>
    </details>
  );
}

/** Tabela simples de duas colunas para dentro do "Como funciona". */
export function TabelaExplicativa({
  linhas,
  cabecalho,
}: {
  linhas: [string, React.ReactNode][];
  cabecalho: [string, string];
}) {
  return (
    <table className="w-full border-collapse text-sm">
      <thead>
        <tr>
          {cabecalho.map((c) => (
            <th
              key={c}
              className="text-tinta-3 border-eixo border-b py-1.5 pr-3 text-left text-xs font-medium"
            >
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {linhas.map(([a, b]) => (
          <tr key={a}>
            <td className="border-linha text-tinta border-b py-1.5 pr-3 align-top font-medium whitespace-nowrap">
              {a}
            </td>
            <td className="border-linha border-b py-1.5 align-top">{b}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
