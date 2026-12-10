import { Download } from "lucide-react";
import type { ComparisonRow, Summary } from "../types";
import { fmt } from "../services/api";

export function Improvement({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted">n/a</span>;
  const good = value > 0;
  const cls = Math.abs(value) < 0.05 ? "text-slate-300" : good ? "text-emerald-300" : "text-red-300";
  return (
    <span className={`font-semibold tabular ${cls}`}>
      {value > 0 ? "+" : ""}
      {value.toFixed(1)}%
    </span>
  );
}

const digits = (r: ComparisonRow) => (["completed", "phase_changes", "total_stopped_time", "max_queue"].includes(r.key) ? 0 : 2);

export function ComparisonTable({ summary }: { summary: Summary }) {
  return (
    <div className="card p-4">
      <div className="mb-1 flex flex-wrap items-center gap-3">
        <h2 className="font-semibold">Final comparison: this live run</h2>
        <span className="text-[12px] text-muted">
          {summary.params.n_vehicles.toLocaleString()} vehicles · seed {summary.params.seed} · fixed-time {summary.params.fixed_green} s ·{" "}
          {summary.params.max_steps} s simulated
        </span>
        <div className="ml-auto flex gap-2">
          <a className="btn" href="/api/simulation/export?fmt=csv"><Download size={14} /> CSV</a>
          <a className="btn" href="/api/simulation/export?fmt=json"><Download size={14} /> JSON</a>
        </div>
      </div>
      <p className="mb-3 text-[12px] text-muted">
        Improvement is the reduction for lower-is-better metrics, (traditional − ANN) / traditional × 100, and the increase
        for completed journeys. Negative values mean the ANN did worse. Identical demand:{" "}
        <span className={summary.identical_departed_vehicle_ids ? "text-emerald-300" : "text-red-300"}>
          {summary.identical_departed_vehicle_ids ? "same vehicle IDs departed in both runs" : "vehicle sets differ"}
        </span>
        , route file sha256 {summary.route_sha256.slice(0, 12)}…
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="border-b border-line text-left text-[11px] uppercase tracking-wide text-muted">
              <th className="py-2 pr-3 font-medium">Metric</th>
              <th className="px-3 text-right font-medium text-[#f0a070]">Fixed-time</th>
              <th className="px-3 text-right font-medium text-cyan-300">ANN (DQN)</th>
              <th className="pl-3 text-right font-medium">Improvement</th>
            </tr>
          </thead>
          <tbody>
            {summary.comparison.map((r) => (
              <tr key={r.key} className="border-b border-line/60">
                <td className="py-2 pr-3 text-slate-200">
                  {r.label} <span className="text-muted">({r.unit})</span>
                </td>
                <td className="px-3 text-right tabular">{fmt(r.traditional, digits(r))}</td>
                <td className="px-3 text-right tabular">{fmt(r.ann, digits(r))}</td>
                <td className="pl-3 text-right">{r.better === "info" ? <span className="text-muted">n/a</span> : <Improvement value={r.improvement_pct} />}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
