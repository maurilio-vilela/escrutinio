"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface PontoDigito {
  digito: number;
  observado: number;
  esperado: number;
  contagem: number;
}

const pct = (v: number) =>
  `${(v * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;

function Dica({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: PontoDigito }[];
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="bg-superficie border-linha rounded border px-3 py-2 text-xs shadow-sm">
      <div className="mb-1 font-semibold">Dígito {p.digito}</div>
      <div className="num">
        Observado <b>{pct(p.observado)}</b> (
        {p.contagem.toLocaleString("pt-BR")})
      </div>
      <div className="num text-tinta-2">Esperado {pct(p.esperado)}</div>
    </div>
  );
}

/** Frequência observada (barras) contra a esperada (linha tracejada) por dígito. */
export function GraficoDigitos({
  dados,
  rotuloEsperado,
}: {
  dados: PontoDigito[];
  rotuloEsperado: string;
}) {
  const max = Math.max(...dados.map((d) => Math.max(d.observado, d.esperado)));
  const topo = Math.ceil(max * 20) / 20;
  const ticks = Array.from(
    { length: Math.round(topo / 0.05) + 1 },
    (_, i) => i * 0.05,
  );
  return (
    <div
      className="h-72 w-full"
      role="img"
      aria-label="Frequência observada e esperada por dígito"
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={dados}
          margin={{ top: 8, right: 8, bottom: 0, left: -8 }}
          barCategoryGap="22%"
        >
          <CartesianGrid vertical={false} stroke="var(--linha)" />
          <XAxis
            dataKey="digito"
            tickLine={false}
            axisLine={{ stroke: "var(--eixo)" }}
            tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
          />
          <YAxis
            tickFormatter={pct}
            domain={[0, topo]}
            ticks={ticks}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
            width={52}
          />
          <Tooltip
            content={<Dica />}
            cursor={{ fill: "var(--superficie-2)" }}
          />
          <Legend
            verticalAlign="top"
            height={28}
            iconSize={10}
            wrapperStyle={{ fontSize: 12, color: "var(--tinta-2)" }}
          />
          <Bar
            dataKey="observado"
            name="Observado"
            fill="var(--serie-1)"
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
          <Line
            dataKey="esperado"
            name={rotuloEsperado}
            stroke="var(--tinta)"
            strokeWidth={2}
            strokeDasharray="5 4"
            dot={{
              r: 4,
              fill: "var(--superficie)",
              stroke: "var(--tinta)",
              strokeWidth: 2,
            }}
            activeDot={{ r: 5 }}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
