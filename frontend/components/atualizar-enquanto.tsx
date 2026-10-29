"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** Recarrega os dados do servidor a cada `ms` enquanto `ativo` for verdadeiro. */
export function AtualizarEnquanto({
  ativo,
  ms = 3000,
}: {
  ativo: boolean;
  ms?: number;
}) {
  const router = useRouter();
  useEffect(() => {
    if (!ativo) return;
    const t = setInterval(() => router.refresh(), ms);
    return () => clearInterval(t);
  }, [ativo, ms, router]);
  return null;
}
