import type { LaudoResumo } from "@/lib/tipos";

export function SeloLaudo({ l }: { l: LaudoResumo }) {
  if (l.status === "gerando")
    return <span className="text-tinta-2 text-xs">● gerando…</span>;
  if (l.status === "erro")
    return (
      <span className="text-anomalia-texto text-xs font-medium">✕ erro</span>
    );
  return l.grounding?.aprovado ? (
    <span className="text-conforme-texto text-xs font-medium">
      ✓ números conferidos
    </span>
  ) : (
    <span className="text-anomalia-texto text-xs font-medium">
      ▲ números não conferidos
    </span>
  );
}
