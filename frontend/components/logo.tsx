/**
 * Logo do Escrutínio: a tecla da urna eletrônica (quadrado arredondado) com as
 * contagens de votos por seção (barras) sob uma lupa; pela lente aparece, em
 * laranja de alarme, a barra fora da curva que o escrutínio procura.
 * Usa `currentColor` e os tokens do tema: funciona no claro e no escuro.
 */
export function Logo({
  tamanho = 32,
  className = "",
  titulo = "Escrutínio",
}: {
  tamanho?: number;
  className?: string;
  titulo?: string;
}) {
  return (
    <svg
      viewBox="0 0 48 48"
      width={tamanho}
      height={tamanho}
      {...(titulo
        ? { role: "img", "aria-label": titulo }
        : { "aria-hidden": true })}
      className={className}
    >
      <rect
        x="3"
        y="3"
        width="34"
        height="34"
        rx="8"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
      />
      <rect x="8" y="23" width="4" height="8" rx="1" fill="currentColor" />
      <rect x="14" y="14" width="4" height="17" rx="1" fill="currentColor" />
      <rect x="20" y="19" width="4" height="12" rx="1" fill="currentColor" />
      <circle
        cx="32"
        cy="32"
        r="8"
        fill="var(--superficie, #fbfcfc)"
        stroke="currentColor"
        strokeWidth="3"
      />
      <rect
        x="30"
        y="27"
        width="4"
        height="9"
        rx="1"
        fill="var(--anomalia, #eb6834)"
      />
      <line
        x1="37.8"
        y1="37.8"
        x2="44"
        y2="44"
        stroke="currentColor"
        strokeWidth="4"
        strokeLinecap="round"
      />
    </svg>
  );
}
