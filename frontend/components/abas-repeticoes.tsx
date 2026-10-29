import Link from "next/link";

export function AbasRepeticoes({ atual }: { atual: "zona" | "brasil" }) {
  const abas = [
    { id: "zona", rotulo: "Por zona", href: "/repeticoes" },
    { id: "brasil", rotulo: "Brasil inteiro", href: "/repeticoes/nacional" },
  ] as const;
  return (
    <div
      role="tablist"
      aria-label="Abrangência"
      className="border-linha mb-4 flex gap-4 border-b"
    >
      {abas.map((a) => (
        <Link
          key={a.id}
          role="tab"
          aria-selected={a.id === atual}
          href={a.href}
          className={`-mb-px border-b-2 px-1 pb-2 text-sm ${
            a.id === atual
              ? "border-tinta text-tinta font-medium"
              : "text-tinta-2 hover:text-tinta border-transparent"
          }`}
        >
          {a.rotulo}
        </Link>
      ))}
    </div>
  );
}
