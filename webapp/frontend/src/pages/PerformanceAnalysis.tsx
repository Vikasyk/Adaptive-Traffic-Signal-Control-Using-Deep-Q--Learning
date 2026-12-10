import { Archive, Download } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Improvement } from "../components/ComparisonTable";
import { api, fmt } from "../services/api";

const COLORS: Record<string, string> = {
  DQN: "#16a6bf", "FT-10": "#e8742f", "FT-20": "#9887ef", "FT-30": "#e24d8b",
  Webster: "#eac553", Actuated: "#54c483",
};
const NAME: Record<string, string> = {
  DQN: "ANN (DQN)", "FT-10": "Fixed 10 s", "FT-20": "Fixed 20 s", "FT-30": "Fixed 30 s",
  Webster: "Webster", Actuated: "Detector-actuated",
};
const ORDER = ["DQN", "FT-10", "FT-20", "FT-30", "Webster", "Actuated"];
const AXIS = { stroke: "#5b6b8c", fontSize: 11, tickLine: false };

interface Research {
  source: string;
  generated_by: string;
  controllers: string[];
  loads: number[];
  seeds: number[];
  raw: Record<string, number | string>[];
  summary: Record<string, number | string>[];
  reductions: {
    load: number;
    best_fixed: string;
    dqn_halt: number;
    best_fixed_halt: number;
    halt_reduction_pct: number | null;
    queue_reduction_pct: number | null;
    per_controller_halt_reduction_pct: Record<string, number | null>;
  }[];
  queue_trace: { columns: string[]; rows: Record<string, number>[] } | null;
}

function Tip({ active, payload, label, unit, digits = 1, labelFmt }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line bg-[#0b1324]/95 px-3 py-2 text-[12px] shadow-xl">
      <div className="mb-1 text-muted">{labelFmt ? labelFmt(label) : label}</div>
      {payload.map((p: any) => {
        const sd = p.payload[`${p.dataKey}_sd`];
        return (
          <div key={p.dataKey} className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full" style={{ background: p.color }} />
            <span className="text-slate-300">{p.name}</span>
            <span className="ml-auto pl-3 font-semibold tabular text-white">
              {Number(p.value).toFixed(digits)}
              {sd !== undefined ? ` ± ${Number(sd).toFixed(digits)}` : ""}
            </span>
          </div>
        );
      })}
      {unit && <div className="mt-1 text-[10px] text-muted">{unit}</div>}
    </div>
  );
}

export function PerformanceAnalysis() {
  const [data, setData] = useState<Research | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [seedLoad, setSeedLoad] = useState(1000);

  useEffect(() => {
    api.get<Research>("/api/research/results").then(setData).catch((e) => setError(e.message));
  }, []);

  const byLoad = (metric: string) =>
    useMemo(() => {
      if (!data) return [];
      return data.loads.map((load) => {
        const row: Record<string, number | string> = { load: `${load} vehicles` };
        for (const s of data.summary.filter((s) => s.load === load)) {
          row[s.controller as string] = s[`${metric}_mean`] as number;
          row[`${s.controller}_sd`] = s[`${metric}_std`] as number;
        }
        return row;
      });
    }, [data]);
  const haltData = byLoad("mean_halt_per_vehicle_s");
  const queueData = byLoad("avg_queue");

  const seedData = useMemo(() => {
    if (!data) return [];
    return data.seeds.map((seed) => {
      const row: Record<string, number> = { seed };
      for (const r of data.raw.filter((r) => r.load === seedLoad && r.seed === seed)) row[r.controller as string] = r.mean_halt_per_vehicle_s as number;
      return row;
    });
  }, [data, seedLoad]);

  if (error) return <div className="card p-4 text-red-300">Could not load research results: {error}</div>;
  if (!data) return <div className="card p-4 text-muted">Loading research results…</div>;

  const bars = (rows: Record<string, number | string>[], unit: string, digits: number) => (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} margin={{ top: 8, right: 8, left: -8, bottom: 0 }} barGap={2}>
        <CartesianGrid stroke="#1c2843" vertical={false} />
        <XAxis dataKey="load" {...AXIS} />
        <YAxis {...AXIS} />
        <Tooltip cursor={{ fill: "rgba(148,163,184,0.06)" }} content={<Tip unit={`${unit} · mean ± std over ${data.seeds.length} seeds`} digits={digits} />} />
        <Legend formatter={(v) => <span className="text-[12px] text-slate-300">{v}</span>} />
        {ORDER.filter((c) => data.controllers.includes(c)).map((c) => (
          <Bar key={c} dataKey={c} name={NAME[c]} fill={COLORS[c]} radius={[4, 4, 0, 0]} isAnimationActive={false}>
            <ErrorBar dataKey={`${c}_sd`} width={4} stroke="#94a3b8" strokeWidth={1} />
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );

  return (
    <div className="space-y-4">
      <div className="card flex flex-wrap items-center gap-3 border-amber-500/30 bg-amber-500/[0.04] px-4 py-3">
        <Archive size={18} className="text-amber-300" />
        <div>
          <h1 className="font-semibold">Previously Completed Experiments</h1>
          <p className="text-[12px] text-muted">
            Loaded from <code className="text-slate-300">{data.source}</code> (produced by {data.generated_by}). Statistics are computed
            from the raw rows on every load. Charts include all six controllers. The reduction cards compare the DQN against the
            three equal-green fixed cycles used in Live Simulation.
          </p>
        </div>
        <div className="ml-auto flex gap-2">
          <a className="btn" href="/api/research/download?fmt=csv"><Download size={14} /> CSV</a>
          <a className="btn" href="/api/research/download?fmt=json"><Download size={14} /> JSON</a>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {data.reductions.map((r) => (
          <div key={r.load} className="card p-4">
            <div className="label">{r.load.toLocaleString()} vehicles · {data.seeds.length} unseen seeds</div>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-3xl font-bold tabular text-white">{r.halt_reduction_pct === null ? "n/a" : `${r.halt_reduction_pct.toFixed(1)}%`}</span>
              <span className="text-[13px] text-muted">less stopped time per vehicle</span>
            </div>
            <div className="mt-2 text-[13px] text-slate-300">
              ANN <b className="tabular text-cyan-200">{fmt(r.dqn_halt, 1)} s</b> vs. best equal-green cycle ({NAME[r.best_fixed]}){" "}
              <b className="tabular text-[#f0a070]">{fmt(r.best_fixed_halt, 1)} s</b>
            </div>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
              <span>Avg-queue reduction <Improvement value={r.queue_reduction_pct} /></span>
              {Object.entries(r.per_controller_halt_reduction_pct).map(([k, v]) => (
                <span key={k}>vs {NAME[k]} <Improvement value={v} /></span>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <div className="card p-4">
          <h2 className="font-semibold">Average stopped time per vehicle</h2>
          <p className="mb-2 text-[12px] text-muted">Total stopped time ÷ vehicles generated · error bars = 1 std across seeds</p>
          <div className="h-72">{bars(haltData, "seconds per vehicle", 1)}</div>
        </div>
        <div className="card p-4">
          <h2 className="font-semibold">Average queue length</h2>
          <p className="mb-2 text-[12px] text-muted">Halted vehicles on the approaches, averaged over 5400 s · error bars = 1 std</p>
          <div className="h-72">{bars(queueData, "vehicles", 2)}</div>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <div className="card p-4">
          <div className="flex items-center gap-3">
            <h2 className="font-semibold">Results across the five unseen scenarios</h2>
            <select className="field ml-auto" value={seedLoad} onChange={(e) => setSeedLoad(Number(e.target.value))}>
              {data.loads.map((l) => <option key={l} value={l}>{l} vehicles</option>)}
            </select>
          </div>
          <p className="mb-2 text-[12px] text-muted">Stopped time per vehicle for each random seed (route file)</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={seedData} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                <CartesianGrid stroke="#1c2843" vertical={false} />
                <XAxis dataKey="seed" {...AXIS} />
                <YAxis {...AXIS} />
                <Tooltip content={<Tip unit="seconds per vehicle" labelFmt={(s: number) => `seed ${s}`} />} />
                <Legend formatter={(v) => <span className="text-[12px] text-slate-300">{v}</span>} />
                {ORDER.filter((c) => data.controllers.includes(c)).map((c) => (
                  <Line key={c} dataKey={c} name={NAME[c]} stroke={COLORS[c]} strokeWidth={2} dot={{ r: 4, strokeWidth: 0, fill: COLORS[c] }} isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
        {data.queue_trace && (
          <div className="card p-4">
            <h2 className="font-semibold">Queue length during one test episode</h2>
            <p className="mb-2 text-[12px] text-muted">1000 vehicles, seed 10000, from paper/results/queue_traces.csv (every 10th second shown)</p>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.queue_trace.rows} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                  <CartesianGrid stroke="#1c2843" vertical={false} />
                  <XAxis dataKey="step" type="number" domain={["dataMin", "dataMax"]} tickFormatter={(t) => `${Math.round(t / 60)}m`} {...AXIS} />
                  <YAxis {...AXIS} />
                  <Tooltip content={<Tip unit="vehicles" digits={0} labelFmt={(t: number) => `t = ${t} s`} />} />
                  <Legend formatter={(v) => <span className="text-[12px] text-slate-300">{v}</span>} />
                  {ORDER.filter((c) => data.queue_trace!.columns.includes(c)).map((c) => (
                    <Line key={c} dataKey={c} name={NAME[c]} stroke={COLORS[c]} strokeWidth={c === "DQN" ? 2 : 1.5} dot={false} isAnimationActive={false} />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>

      <div className="card p-4">
        <h2 className="mb-3 font-semibold">Complete numerical results (mean ± std over {data.seeds.length} seeds)</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="border-b border-line text-left text-[11px] uppercase tracking-wide text-muted">
                {["Load", "Controller", "Avg queue (veh)", "Max queue (veh)", "Stopped time / vehicle (s)", "Total stopped (veh·s)", "Completed"].map((h) => (
                  <th key={h} className="py-2 pr-4 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.loads.flatMap((load) =>
                ORDER.map((c, i) => {
                  const s = data.summary.find((x) => x.load === load && x.controller === c);
                  if (!s) return null;
                  const pm = (m: string, d: number) => `${fmt(s[`${m}_mean`] as number, d)} ± ${fmt(s[`${m}_std`] as number, d)}`;
                  return (
                    <tr key={`${load}-${c}`} className={`border-b border-line/50 ${c === "DQN" ? "bg-cyan-500/[0.05]" : ""}`}>
                      <td className="py-1.5 pr-4 text-slate-300">{i === 0 ? load : ""}</td>
                      <td className="pr-4"><span className="mr-2 inline-block h-2 w-2 rounded-full" style={{ background: COLORS[c] }} />{NAME[c]}</td>
                      <td className="pr-4 tabular">{pm("avg_queue", 2)}</td>
                      <td className="pr-4 tabular">{pm("max_queue", 1)}</td>
                      <td className="pr-4 tabular">{pm("mean_halt_per_vehicle_s", 1)}</td>
                      <td className="pr-4 tabular">{pm("total_delay_s", 0)}</td>
                      <td className="tabular">{fmt(s.arrived_mean as number, 1)}</td>
                    </tr>
                  );
                }),
              )}
            </tbody>
          </table>
        </div>
        <details className="mt-3">
          <summary className="cursor-pointer text-[13px] text-cyan-300">Show all {data.raw.length} raw rows</summary>
          <div className="mt-2 max-h-80 overflow-auto">
            <table className="w-full font-mono text-[12px]">
              <thead className="sticky top-0 bg-panel">
                <tr className="text-left text-muted">{Object.keys(data.raw[0]).map((k) => <th key={k} className="py-1 pr-3 font-medium">{k}</th>)}</tr>
              </thead>
              <tbody>
                {data.raw.map((r, i) => (
                  <tr key={i} className="border-t border-line/40">
                    {Object.values(r).map((v, j) => <td key={j} className="py-0.5 pr-3 tabular">{typeof v === "number" && !Number.isInteger(v) ? v.toFixed(3) : String(v)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>

      <div className="card p-4">
        <h2 className="mb-1 font-semibold">Figures from the research paper</h2>
        <p className="mb-3 text-[12px] text-muted">Existing images from paper/figures (generated by paper/make_figures.py)</p>
        <div className="grid gap-4 md:grid-cols-3">
          {["fig_comparison.png", "fig_queue_trace.png", "fig_training.png"].map((f) => (
            <a key={f} href={`/static/paper-figures/${f}`} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-lg bg-white p-2">
              <img src={`/static/paper-figures/${f}`} alt={f} className="w-full" loading="lazy" />
            </a>
          ))}
        </div>
      </div>
    </div>
  );
}
