import { memo } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { HistoryPoint } from "../types";

export const TRAD = "#e8742f";
export const ANN = "#16a6bf";
const AXIS = { stroke: "#5b6b8c", fontSize: 11, tickLine: false };

const charts: { title: string; unit: string; trad: keyof HistoryPoint; ann: keyof HistoryPoint; digits: number }[] = [
  { title: "Queue length", unit: "veh (10 s mean)", trad: "traditional_queue", ann: "ann_queue", digits: 2 },
  { title: "Total stopped time", unit: "veh·s, accumulated", trad: "traditional_total_stopped", ann: "ann_total_stopped", digits: 0 },
  { title: "Average stopped time", unit: "s per departed vehicle", trad: "traditional_avg_stopped", ann: "ann_avg_stopped", digits: 1 },
  { title: "Completed journeys", unit: "vehicles, cumulative", trad: "traditional_completed", ann: "ann_completed", digits: 0 },
];

const minutes = (t: number) => `${Math.round(t / 60)}m`;

function ChartTooltip({ active, payload, label, digits, unit }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line bg-[#0b1324]/95 px-3 py-2 text-[12px] shadow-xl">
      <div className="mb-1 text-muted">t = {label} s ({(label / 60).toFixed(1)} min)</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color }} />
          <span className="text-slate-300">{p.name}</span>
          <span className="ml-auto pl-3 font-semibold tabular text-white">
            {p.value === null || p.value === undefined ? "n/a" : Number(p.value).toFixed(digits)}
          </span>
        </div>
      ))}
      <div className="mt-1 text-[10px] text-muted">{unit}</div>
    </div>
  );
}

export const LiveCharts = memo(function LiveCharts({ history, fixedGreen }: { history: HistoryPoint[]; fixedGreen: number | null }) {
  const tradName = `Fixed-time${fixedGreen ? ` ${fixedGreen} s` : ""}`;
  return (
    <div className="card p-4">
      <div className="mb-3 flex flex-wrap items-center gap-4">
        <h2 className="font-semibold">Live comparison</h2>
        <span className="flex items-center gap-1.5 text-[12px] text-slate-300">
          <span className="h-0.5 w-4 rounded" style={{ background: TRAD }} /> {tradName}
        </span>
        <span className="flex items-center gap-1.5 text-[12px] text-slate-300">
          <span className="h-0.5 w-4 rounded" style={{ background: ANN }} /> ANN (DQN)
        </span>
        <span className="ml-auto text-[11px] text-muted">Sampled every 10 simulated seconds from both SUMO instances</span>
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {charts.map((c) => (
          <div key={c.title}>
            <div className="text-[13px] font-medium text-slate-200">{c.title}</div>
            <div className="mb-1 text-[11px] text-muted">{c.unit}</div>
            <div className="h-40">
              {history.length ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={history} margin={{ top: 4, right: 6, left: -14, bottom: 0 }}>
                    <CartesianGrid stroke="#1c2843" vertical={false} />
                    <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} tickFormatter={minutes} {...AXIS} />
                    <YAxis {...AXIS} width={52} allowDecimals={c.digits > 0} />
                    <Tooltip content={<ChartTooltip digits={c.digits} unit={c.unit} />} />
                    <Line name={tradName} dataKey={c.trad} stroke={TRAD} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                    <Line name="ANN (DQN)" dataKey={c.ann} stroke={ANN} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-line text-[12px] text-muted">
                  Start a simulation to see measurements
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
});
