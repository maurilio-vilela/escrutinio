"use client";

import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface PontoHistograma {
  valor: number;
  secoes: number;
  esperado: number | null;
  anomalia: boolean;
  z: number | null;
}

const n = (v: number) =>
  v.toLocaleString("pt-BR", { maximumFractionDigits: 1 });

function Dica({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: PontoHistograma }[];
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="bg-superficie border-linha rounded border px-3 py-2 text-xs shadow-sm">
      <div className="mb-1 font-semibold">
        {p.valor} votos{" "}
        {p.anomalia && <span className="text-anomalia-texto">▲ alarme</span>}
      </div>
      <div className="num">
        <b>{n(p.secoes)}</b> seções
      </div>
      {p.esperado !== null ? (
        <div className="num text-tinta-2">
          esperado pelos vizinhos: {n(p.esperado)}
          {p.z !== null && ` · ${p.z > 0 ? "+" : ""}${n(p.z)} desvios`}
        </div>
      ) : (
        <div className="text-tinta-3">não testado (vizinhança pequena)</div>
      )}
    </div>
  );
}

/**
 * Histograma nacional: seções por número exato de votos (barras), esperado
 * pelos valores vizinhos (linha) e alarmes em laranja. Os números vêm da API.
 */
export function HistogramaNacional({ dados }: { dados: PontoHistograma[] }) {
  return (
    <div
      className="h-80 w-full"
      role="img"
      aria-label="Seções por número exato de votos"
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={dados}
          margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
          barCategoryGap={0}
        >
          <CartesianGrid vertical={false} stroke="var(--linha)" />
          <XAxis
            dataKey="valor"
            tickLine={false}
            axisLine={{ stroke: "var(--eixo)" }}
            tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
            interval="preserveStartEnd"
            minTickGap={28}
          />
          <YAxis
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--tinta-3)", fontSize: 12 }}
            tickFormatter={(v: number) => v.toLocaleString("pt-BR")}
            width={56}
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
            dataKey="secoes"
            name="Seções com esse número de votos"
            fill="var(--serie-1)"
            isAnimationActive={false}
          >
            {dados.map((d) => (
              <Cell
                key={d.valor}
                fill={d.anomalia ? "var(--anomalia)" : "var(--serie-1)"}
              />
            ))}
          </Bar>
          <Line
            dataKey="esperado"
            name="Esperado pelos valores vizinhos"
            stroke="var(--tinta)"
            strokeWidth={2}
            strokeDasharray="5 4"
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
