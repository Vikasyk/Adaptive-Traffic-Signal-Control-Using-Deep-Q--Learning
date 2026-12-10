import { Gauge, Pause, Play, RotateCcw, Square } from "lucide-react";
import { useState } from "react";
import { api, fmtTime } from "../services/api";
import type { SimStatus } from "../types";

const LEVELS = [
  { key: "low", label: "Low", n: 600 },
  { key: "medium", label: "Medium", n: 1000 },
  { key: "heavy", label: "Heavy", n: 1500 },
  { key: "custom", label: "Custom", n: null },
] as const;
const SPEEDS: (number | null)[] = [0.5, 1, 2, 5, 10, 20, 50, null];
const DURATIONS = [
  { s: 5400, label: "90 min (training setting)" },
  { s: 3600, label: "60 min" },
  { s: 1800, label: "30 min" },
];

interface Props {
  status: SimStatus;
  simTime: number;
  maxSteps: number | null;
  speed: number | null;
  connected: boolean;
  onError: (msg: string | null) => void;
}

export function ControlPanel({ status, simTime, maxSteps, speed, connected, onError }: Props) {
  const [level, setLevel] = useState<(typeof LEVELS)[number]["key"]>("medium");
  const [custom, setCustom] = useState(800);
  const [seed, setSeed] = useState(10000);
  const [green, setGreen] = useState(10);
  const [duration, setDuration] = useState(5400);
  const [selSpeed, setSelSpeed] = useState<number | null>(10);
  const [busy, setBusy] = useState(false);

  const active = status === "running" || status === "paused" || status === "starting";
  const call = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    onError(null);
    try {
      await fn();
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const start = () =>
    call(() =>
      api.post("/api/simulation/start", {
        traffic_level: level,
        n_vehicles: level === "custom" ? custom : undefined,
        seed,
        fixed_green: green,
        max_steps: duration,
        speed: selSpeed,
      }),
    );

  const changeSpeed = (s: number | null) => {
    setSelSpeed(s);
    if (active) call(() => api.post("/api/simulation/speed", { speed: s }));
  };

  const progress = maxSteps ? Math.min(100, (simTime / maxSteps) * 100) : 0;
  const shownSpeed = active ? speed : selSpeed;

  return (
    <div className="card p-4">
      <div className="flex flex-wrap items-end gap-x-5 gap-y-3">
        <div>
          <div className="label mb-1.5">Traffic level</div>
          <div className="flex overflow-hidden rounded-lg border border-line">
            {LEVELS.map((l) => (
              <button
                key={l.key}
                disabled={active}
                onClick={() => setLevel(l.key)}
                className={`px-3 py-1.5 text-[13px] font-medium transition disabled:cursor-not-allowed ${
                  level === l.key ? "bg-cyan-700 text-white" : "bg-panel-2 text-slate-300 hover:bg-[#1a2642]"
                }`}
              >
                {l.label}
                {l.n && <span className="ml-1 text-[11px] opacity-70">{l.n.toLocaleString()}</span>}
              </button>
            ))}
          </div>
        </div>
        <label className="flex flex-col">
          <span className="label mb-1.5">Vehicles</span>
          <input
            type="number"
            min={1}
            max={4000}
            className="field w-24 tabular"
            disabled={active || level !== "custom"}
            value={level === "custom" ? custom : LEVELS.find((l) => l.key === level)!.n!}
            onChange={(e) => setCustom(Number(e.target.value))}
          />
        </label>
        <label className="flex flex-col">
          <span className="label mb-1.5">Random seed</span>
          <input type="number" className="field w-24 tabular" disabled={active} value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
        </label>
        <label className="flex flex-col">
          <span className="label mb-1.5">Fixed-time green</span>
          <select className="field" disabled={active} value={green} onChange={(e) => setGreen(Number(e.target.value))}>
            {[10, 20, 30].map((g) => (
              <option key={g} value={g}>{g} s</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col">
          <span className="label mb-1.5">Duration</span>
          <select className="field" disabled={active} value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
            {DURATIONS.map((d) => (
              <option key={d.s} value={d.s}>{d.label}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col">
          <span className="label mb-1.5 flex items-center gap-1"><Gauge size={12} /> Playback</span>
          <select
            className="field"
            value={shownSpeed === null ? "max" : String(shownSpeed)}
            onChange={(e) => changeSpeed(e.target.value === "max" ? null : Number(e.target.value))}
          >
            {SPEEDS.map((s) => (
              <option key={String(s)} value={s === null ? "max" : String(s)}>{s === null ? "Maximum" : `${s}×`}</option>
            ))}
          </select>
        </label>

        <div className="ml-auto flex items-center gap-2">
          <button className="btn btn-primary" disabled={busy || active || !connected} onClick={start}>
            <Play size={15} /> Start
          </button>
          {status === "paused" ? (
            <button className="btn" disabled={busy} onClick={() => call(() => api.post("/api/simulation/resume"))}>
              <Play size={15} /> Resume
            </button>
          ) : (
            <button className="btn" disabled={busy || status !== "running"} onClick={() => call(() => api.post("/api/simulation/pause"))}>
              <Pause size={15} /> Pause
            </button>
          )}
          <button className="btn" disabled={busy || status === "idle"} onClick={() => call(() => api.post("/api/simulation/reset"))}>
            {active ? <Square size={14} /> : <RotateCcw size={14} />} Reset
          </button>
        </div>
      </div>

      <div className="mt-4 flex items-center gap-3 text-[12px] text-muted">
        <StatusBadge status={status} connected={connected} />
        <span className="tabular text-slate-200">{fmtTime(simTime)}</span>
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-panel-2">
          <div className="h-full rounded-full bg-cyan-500 transition-[width] duration-300" style={{ width: `${progress}%` }} />
        </div>
        <span className="tabular">{maxSteps ? fmtTime(maxSteps) : "—"}</span>
        <span className="hidden md:inline">
          Playback changes only pacing. Both simulations always advance 1 simulated second per step.
        </span>
      </div>
    </div>
  );
}

function StatusBadge({ status, connected }: { status: SimStatus; connected: boolean }) {
  if (!connected) return <span className="rounded-full bg-red-500/15 px-2 py-0.5 font-semibold text-red-300">Backend offline</span>;
  const map: Record<SimStatus, string> = {
    idle: "bg-slate-500/20 text-slate-300",
    starting: "bg-cyan-500/15 text-cyan-300",
    running: "bg-emerald-500/15 text-emerald-300",
    paused: "bg-amber-500/15 text-amber-300",
    finished: "bg-sky-500/15 text-sky-300",
    error: "bg-red-500/15 text-red-300",
  };
  return <span className={`rounded-full px-2 py-0.5 font-semibold capitalize ${map[status]}`}>{status}</span>;
}
