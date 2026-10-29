"use client";

import { useRouter } from "next/navigation";
import {
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface PontoDelta {
  x: number;
  y: number;
  rotulo: string;
  valores: string;
  href: string;
}

function Dica({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: PontoDelta }[];
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="bg-superficie border-linha max-w-64 rounded border px-3 py-2 text-xs shadow-sm">
      <div className="font-semibold">{p.rotulo}</div>
      <div className="num text-tinta-2">{p.valores}</div>
      <div className="num text-tinta-2">
        z robusto {p.y.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}
      </div>
    </div>
  );
}

/** Variação entre turnos (x) contra o z robusto no grupo de referência (y). */
export function DispersaoDeltas({
  alarmes,
  outros,
  rotuloX,
  formatoX,
  zMin,
}: {
  alarmes: PontoDelta[];
  outros: PontoDelta[];
  rotuloX: string;
  formatoX: "pp" | "num";
  zMin: number;
}) {
  const router = useRouter();
  const fmt = (v: number) =>
    formatoX === "pp"
      ? `${(v * 100).toLocaleString("pt-BR", { maximumFractionDigits: 0 })}`
      : v.toLocaleString("pt-BR", { maximumFractionDigits: 0 });
  const ir = (p: unknown) => {
    const href = (p as { payload?: PontoDelta })?.payload?.href;
    if (href) router.push(href);
  };
  return (
    <div
      className="h-80 w-full"
      role="img"
      aria-label={`Dispersão: ${rotuloX} contra z robusto`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 12, bottom: 24, left: 0 }}>
          <CartesianGrid stroke="var(--linha)" />
          <XAxis
            type="number"
            dataKey="x"
            tickFormatter={fmt}
            tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
            axisLine={{ stroke: "var(--eixo)" }}
            tickLine={false}
            label={{
              value: rotuloX,
              position: "insideBottom",
              offset: -16,
              fill: "var(--tinta-2)",
              fontSize: 12,
            }}
          />
          <YAxis
            type="number"
            dataKey="y"
            tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
            axisLine={false}
            tickLine={false}
            width={44}
            label={{
              value: "z robusto",
              angle: -90,
              position: "insideLeft",
              offset: 12,
              fill: "var(--tinta-2)",
              fontSize: 12,
            }}
          />
          <ReferenceLine y={zMin} stroke="var(--eixo)" strokeDasharray="4 4" />
          <ReferenceLine y={-zMin} stroke="var(--eixo)" strokeDasharray="4 4" />
          <Tooltip content={<Dica />} cursor={{ stroke: "var(--eixo)" }} />
          <Legend
            verticalAlign="top"
            height={28}
            iconSize={10}
            wrapperStyle={{ fontSize: 12, color: "var(--tinta-2)" }}
          />
          <Scatter
            name="Abaixo do limiar"
            data={outros}
            fill="var(--tinta-3)"
            fillOpacity={0.55}
            shape="circle"
            onClick={ir}
            isAnimationActive={false}
          />
          <Scatter
            name="Alarme"
            data={alarmes}
            fill="var(--anomalia)"
            stroke="var(--superficie)"
            strokeWidth={2}
            shape="circle"
            onClick={ir}
            isAnimationActive={false}
            className="cursor-pointer"
          />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}
