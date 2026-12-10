import type { ControllerFrame } from "../types";
import { fmt, fmtInt } from "../services/api";

const PHASE_COLOR: Record<string, string> = { green: "bg-green-500", yellow: "bg-yellow-400" };

export function MetricsPanel({ data, accent }: { data: ControllerFrame | null; accent: string }) {
  const m = data?.metrics;
  const items: { label: string; value: string; sub?: string; hint: string }[] = [
    { label: "Vehicles in network", value: fmtInt(m?.vehicles_in_sim), hint: "Vehicles currently driving in this SUMO instance" },
    { label: "Waiting now", value: fmtInt(m?.waiting_vehicles), sub: "halted on approaches", hint: "Vehicles with speed < 0.1 m/s on the four incoming roads (instantaneous)" },
    { label: "Average queue", value: fmt(m?.avg_queue, 2), sub: "veh", hint: "Mean of the per-second queue length since t = 0 (paper/evaluate.py definition)" },
    { label: "Total stopped time", value: fmtInt(m?.total_stopped_time), sub: "veh·s", hint: "Accumulated: sum over every second of the number of halted vehicles" },
    { label: "Stopped time / vehicle", value: fmt(m?.avg_stopped_per_departed, 1), sub: "s per departed", hint: "Total stopped time divided by vehicles that have entered the network so far" },
    { label: "Completed journeys", value: fmtInt(m?.completed), sub: m ? `${m.unfinished} still driving` : undefined, hint: "Vehicles that reached their destination; unfinished = departed but not arrived" },
    { label: "Avg travel time", value: fmt(m?.avg_travel_time, 1), sub: "s, completed trips", hint: "Arrival minus departure time, completed journeys only. Unavailable until a trip completes." },
  ];
  const phase = data?.phase_name ?? "—";
  const chip = phase.includes("yellow") ? PHASE_COLOR.yellow : phase.includes("green") ? PHASE_COLOR.green : "bg-slate-500";

  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {items.map((it) => (
        <div key={it.label} className="rounded-lg border border-line bg-panel-2/60 px-3 py-2" title={it.hint}>
          <div className="text-[11px] text-muted">{it.label}</div>
          <div className="tabular text-lg font-semibold text-white">{it.value}</div>
          {it.sub && <div className="text-[11px] text-muted">{it.sub}</div>}
        </div>
      ))}
      <div className="rounded-lg border border-line bg-panel-2/60 px-3 py-2" title="Signal phase currently applied through TraCI">
        <div className="text-[11px] text-muted">Active phase</div>
        <div className="mt-1 flex items-center gap-2 text-[15px] font-semibold text-white">
          <span className={`h-2.5 w-2.5 rounded-full ${chip}`} />
          {phase}
        </div>
        <div className="text-[11px]" style={{ color: accent }}>
          {data ? `${data.metrics.phase_changes} phase changes` : ""}
        </div>
      </div>
    </div>
  );
}
