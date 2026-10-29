import Link from "next/link";

export function Cabecalho({
  titulo,
  sobre,
  children,
}: {
  titulo: string;
  sobre?: string;
  children?: React.ReactNode;
}) {
  return (
    <header className="mb-6">
      {sobre && (
        <p className="text-tinta-3 mb-1 text-xs tracking-wide uppercase">
          {sobre}
        </p>
      )}
      <h1 className="titulo text-3xl font-bold md:text-[2.6rem] md:leading-[1.05]">
        {titulo}
      </h1>
      {children && (
        <div className="text-tinta-2 mt-2 max-w-3xl">{children}</div>
      )}
    </header>
  );
}

export function Painel({
  titulo,
  children,
  acao,
  className = "",
}: {
  titulo?: string;
  children: React.ReactNode;
  acao?: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`border-linha bg-superficie rounded-md border p-4 md:p-5 ${className}`}
    >
      {(titulo || acao) && (
        <div className="mb-3 flex items-baseline justify-between gap-3">
          {titulo && <h2 className="text-base font-semibold">{titulo}</h2>}
          {acao}
        </div>
      )}
      {children}
    </section>
  );
}

export function Erro({ mensagem }: { mensagem: string }) {
  return (
    <div
      role="alert"
      className="border-anomalia bg-anomalia-fundo text-tinta rounded border-l-4 px-4 py-3 text-sm"
    >
      {mensagem}
    </div>
  );
}

export function Vazio({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-tinta-2 border-linha rounded border border-dashed px-4 py-6 text-center text-sm">
      {children}
    </p>
  );
}

export function SeloAnomalia({
  ativo,
  testavel = true,
}: {
  ativo: boolean;
  testavel?: boolean;
}) {
  if (!ativo && !testavel) {
    return (
      <span
        className="text-tinta-3 inline-flex items-center gap-1 text-xs"
        title="O teste não se aplica a este grupo"
      >
        <span aria-hidden>○</span> não testável
      </span>
    );
  }
  return ativo ? (
    <span className="bg-anomalia-fundo text-anomalia-texto inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium">
      <span aria-hidden>▲</span> anomalia
    </span>
  ) : (
    <span className="text-tinta-3 inline-flex items-center gap-1 text-xs">
      <span aria-hidden>·</span> dentro do esperado
    </span>
  );
}

export function LinkTexto({
  href,
  children,
}: {
  href: string;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      className="text-serie-1 underline decoration-1 underline-offset-2 hover:decoration-2"
    >
      {children}
    </Link>
  );
}

export function Tabela({
  children,
  legenda,
  compacta = false,
}: {
  children: React.ReactNode;
  legenda?: string;
  compacta?: boolean;
}) {
  return (
    <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
      <table
        className={`w-full border-collapse text-sm ${compacta ? "" : "min-w-[40rem]"}`}
      >
        {legenda && <caption className="sr-only">{legenda}</caption>}
        {children}
      </table>
    </div>
  );
}

export const th =
  "text-tinta-3 border-eixo border-b px-2 py-2 text-left text-xs font-medium whitespace-nowrap first:pl-0";
export const td = "border-linha border-b px-2 py-2 align-top first:pl-0";
export const tdNum = `${td} num text-right whitespace-nowrap`;
export const thNum = `${th} text-right`;

export function Paginacao({
  total,
  exibidos,
  proximo,
  montarHref,
}: {
  total: number;
  exibidos: number;
  proximo: string | null;
  montarHref: (cursor: string | null) => string;
}) {
  return (
    <div className="text-tinta-2 mt-3 flex items-center justify-between text-sm">
      <span className="num">
        {exibidos} de {total}
      </span>
      <span className="flex gap-3">
        <Link href={montarHref(null)} className="hover:text-tinta">
          Início
        </Link>
        {proximo && (
          <Link href={montarHref(proximo)} className="text-serie-1 font-medium">
            Próxima página →
          </Link>
        )}
      </span>
    </div>
  );
}
