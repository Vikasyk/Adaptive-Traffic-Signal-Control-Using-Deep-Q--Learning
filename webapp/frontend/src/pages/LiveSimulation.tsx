import { AlertTriangle, Info, Maximize2, Minus, Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { AnnDecisionPanel } from "../components/AnnDecisionPanel";
import { ComparisonTable, Improvement } from "../components/ComparisonTable";
import { ControlPanel } from "../components/ControlPanel";
import { MetricsPanel } from "../components/MetricsPanel";
import { ANN, LiveCharts, TRAD } from "../charts/LiveCharts";
import { api, fmtTime, reductionPct } from "../services/api";
import { IntersectionCanvas } from "../simulation/IntersectionCanvas";
import { DEFAULT_CAMERA, type Camera } from "../simulation/renderer";
import type { Geometry } from "../types";
import type { useSimulationSocket } from "../hooks/useSimulationSocket";

type Socket = ReturnType<typeof useSimulationSocket>;

export function LiveSimulation({ socket }: { socket: Socket }) {
  const { buffer, frame, history, connected } = socket;
  const [geometry, setGeometry] = useState<Geometry | null>(null);
  const [camera, setCamera] = useState<Camera>(DEFAULT_CAMERA);
  const [error, setError] = useState<string | null>(null);
  const onCamera = useCallback((c: Camera) => setCamera(c), []);

  useEffect(() => {
    api.get<Geometry>("/api/network/geometry").then(setGeometry).catch((e) => setError(`Geometry: ${e.message}`));
  }, []);

  const status = frame?.status ?? "idle";
  const trad = frame?.traditional ?? null;
  const ann = frame?.ann ?? null;
  const fixedGreen = frame?.params?.fixed_green ?? null;

  // Avg queue, total stopped time and stopped time/vehicle share the same numerator with equal
  // denominators in both runs, so one reduction covers all three.
  const tc = trad?.metrics.completed;
  const ac = ann?.metrics.completed;
  const live = [
    { label: "Stopped time & avg queue (reduction)", value: reductionPct(trad?.metrics.total_stopped_time, ann?.metrics.total_stopped_time) },
    { label: "Avg travel time (reduction)", value: reductionPct(trad?.metrics.avg_travel_time, ann?.metrics.avg_travel_time) },
    { label: "Completed journeys (increase)", value: tc && ac !== undefined ? ((ac - tc) / tc) * 100 : null },
  ];

  const zoom = (f: number) => setCamera((c) => ({ ...c, scale: Math.min(12, Math.max(0.15, c.scale * f)) }));

  return (
    <div className="space-y-4">
      <ControlPanel
        status={status}
        simTime={frame?.sim_time ?? 0}
        maxSteps={frame?.max_steps ?? null}
        speed={frame?.speed ?? null}
        connected={connected}
        onError={setError}
      />
      {(error || frame?.error) && (
        <div className="flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-[13px] text-red-200">
          <AlertTriangle size={15} /> {error ?? frame?.error}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {(["traditional", "ann"] as const).map((side) => {
          const data = side === "ann" ? ann : trad;
          const color = side === "ann" ? ANN : TRAD;
          return (
            <section key={side} className="card flex flex-col overflow-hidden">
              <header className="flex items-center gap-3 border-b border-line px-4 py-2.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />
                <div>
                  <h2 className="text-[15px] font-semibold leading-tight">
                    {side === "ann" ? "ANN-Based Intelligent Traffic Signal Control" : "Traditional Traffic Signal Control"}
                  </h2>
                  <div className="text-[12px] text-muted">
                    {side === "ann"
                      ? "Trained DQN · model/run-01 · decides every 10 s (+4 s yellow on change)"
                      : `Fixed-time cycle NS → NS-left → EW → EW-left · ${fixedGreen ?? "—"} s green + 4 s yellow`}
                  </div>
                </div>
                <div className="ml-auto text-right">
                  <div className="tabular font-mono text-[15px] text-white">{fmtTime(frame?.sim_time ?? 0)}</div>
                  <div className="text-[11px] text-muted">{data?.phase_name ?? "—"}</div>
                </div>
              </header>
              <div className="relative aspect-[4/3] max-h-[560px] w-full bg-[#0b1324]">
                <IntersectionCanvas geometry={geometry} buffer={buffer} side={side} camera={camera} onCamera={onCamera} />
                {status === "idle" && (
                  <div className="pointer-events-none absolute inset-x-0 bottom-3 text-center text-[12px] text-muted">
                    Road geometry from intersection/environment.net.xml · press Start to launch SUMO
                  </div>
                )}
                {side === "ann" && (
                  <div className="absolute right-2 top-2 flex flex-col gap-1">
                    <button className="btn !p-1.5" title="Zoom in (both panels)" onClick={() => zoom(1.4)}><Plus size={14} /></button>
                    <button className="btn !p-1.5" title="Zoom out (both panels)" onClick={() => zoom(1 / 1.4)}><Minus size={14} /></button>
                    <button className="btn !p-1.5" title="Reset view" onClick={() => setCamera(DEFAULT_CAMERA)}><Maximize2 size={14} /></button>
                  </div>
                )}
              </div>
              <div className="border-t border-line p-3">
                <MetricsPanel data={data} accent={color} />
              </div>
            </section>
          );
        })}
      </div>

      <div className="card flex flex-wrap items-center gap-x-8 gap-y-2 px-4 py-3">
        <div className="flex items-center gap-2 text-[13px] font-semibold">
          <Info size={15} className="text-cyan-300" /> Live ANN improvement so far
        </div>
        {live.map((l) => (
          <div key={l.label} className="flex items-baseline gap-2 text-[13px]">
            <span className="text-muted">{l.label}</span>
            <Improvement value={l.value} />
          </div>
        ))}
        <span className="ml-auto text-[11px] text-muted">
          Measured from the two running SUMO instances. Positive = ANN better, negative = ANN worse. Wheel/drag on a panel to zoom/pan both.
        </span>
      </div>

      <AnnDecisionPanel decision={frame?.ann_decision ?? null} />
      <LiveCharts history={history} fixedGreen={fixedGreen} />
      {status === "finished" && frame?.summary && <ComparisonTable summary={frame.summary} />}
    </div>
  );
}
