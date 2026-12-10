import { BrainCircuit, ChevronDown } from "lucide-react";
import { useState } from "react";
import type { AnnDecision } from "../types";
import { fmt } from "../services/api";

const GROUPS = [
  "West · through/right",
  "West · left",
  "North · through/right",
  "North · left",
  "East · through/right",
  "East · left",
  "South · through/right",
  "South · left",
];
const CELL_EDGES = [0, 7, 14, 21, 28, 40, 60, 100, 160, 400, 750];
const ACTIONS = ["NS", "NS-left", "EW", "EW-left"];
const ACTION_DESC = ["North–South through + right", "North–South left turn", "East–West through + right", "East–West left turn"];

export function AnnDecisionPanel({ decision }: { decision: AnnDecision | null }) {
  const [open, setOpen] = useState(true);
  const q = decision?.q_values ?? null;
  const qMin = q ? Math.min(0, ...q) : 0;
  const qMax = q ? Math.max(0, ...q) : 1;
  const span = qMax - qMin || 1;

  return (
    <div className="card overflow-hidden">
      <button className="flex w-full items-center gap-2 px-4 py-3 text-left" onClick={() => setOpen(!open)}>
        <BrainCircuit size={17} className="text-cyan-300" />
        <span className="font-semibold">How the ANN decided</span>
        <span className="text-[12px] text-muted">
          {decision ? `decision #${decision.index + 1} at t = ${decision.sim_time} s` : "waiting for the first decision"}
        </span>
        <ChevronDown size={16} className={`ml-auto transition ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="grid gap-5 border-t border-line px-4 py-4 lg:grid-cols-[1.25fr_1fr]">
          <div>
            <div className="label mb-2">Input: 80 binary occupancy cells (state vector)</div>
            <div className="space-y-[3px]">
              {GROUPS.map((g, gi) => (
                <div key={g} className="flex items-center gap-2">
                  <div className="w-36 shrink-0 text-[11px] text-muted">{g}</div>
                  <div className="grid flex-1 grid-cols-10 gap-[3px]">
                    {Array.from({ length: 10 }, (_, ci) => {
                      const v = decision?.state?.[gi * 10 + ci] ?? 0;
                      return (
                        <div
                          key={ci}
                          title={`input[${gi * 10 + ci}] = ${v} · ${CELL_EDGES[ci]}–${CELL_EDGES[ci + 1]} m from stop line`}
                          className={`h-4 rounded-[3px] ${v ? "bg-cyan-400 shadow-[0_0_6px_rgba(34,211,238,.6)]" : "bg-panel-2 ring-1 ring-line"}`}
                        />
                      );
                    })}
                  </div>
                </div>
              ))}
              <div className="flex items-center gap-2 pt-1">
                <div className="w-36 shrink-0" />
                <div className="flex flex-1 justify-between text-[10px] text-muted">
                  <span>← stop line (7 m cells)</span>
                  <span>far end (750 m) →</span>
                </div>
              </div>
            </div>
            <div className="mt-2 break-all font-mono text-[10px] leading-relaxed text-slate-400">
              [{decision?.state?.join("") ?? "—"}]
            </div>
          </div>

          <div>
            <div className="label mb-2">Output: Q-values from the trained network</div>
            <div className="space-y-2">
              {ACTIONS.map((a, i) => {
                const v = q?.[i];
                const chosen = decision?.action === i;
                const zero = ((0 - qMin) / span) * 100;
                const pos = v === undefined ? zero : ((v - qMin) / span) * 100;
                return (
                  <div key={a} className={`rounded-lg px-2 py-1.5 ${chosen ? "bg-cyan-500/10 ring-1 ring-cyan-500/50" : ""}`}>
                    <div className="flex items-center justify-between text-[12px]">
                      <span className={chosen ? "font-semibold text-cyan-200" : "text-slate-300"}>
                        {i} · {a} <span className="text-muted">({ACTION_DESC[i]})</span>
                      </span>
                      <span className="tabular font-mono text-slate-200">{v === undefined ? "—" : v.toFixed(3)}</span>
                    </div>
                    <div className="relative mt-1 h-2 rounded bg-panel-2">
                      <div className="absolute top-[-2px] h-3 w-px bg-slate-500" style={{ left: `${zero}%` }} />
                      <div
                        className={`absolute h-2 rounded ${chosen ? "bg-cyan-400" : "bg-slate-500"}`}
                        style={{ left: `${Math.min(zero, pos)}%`, width: `${Math.abs(pos - zero)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-muted">
              Q-values are the network's predicted discounted future reward for each action. They are not
              probabilities and need not sum to 1. The controller takes the arg-max (ε = 0, no exploration).
            </p>
            <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-[12px]">
              <dt className="text-muted">Selected action</dt>
              <dd className="font-semibold text-cyan-200">{decision ? `${decision.action} · ${decision.action_name}` : "—"}</dd>
              <dt className="text-muted">Previous action</dt>
              <dd>{decision?.previous_action_name ?? "—"}</dd>
              <dt className="text-muted">Signal change</dt>
              <dd>{decision ? (decision.phase_change ? "yes: 4 s yellow, then 10 s green" : "no: green extended 10 s") : "—"}</dd>
              <dt className="text-muted" title="Reward of the previous action: change in total accumulated waiting time on the approaches">
                Reward (previous action)
              </dt>
              <dd className="tabular">{fmt(decision?.previous_reward, 1)}</dd>
              <dt className="text-muted">Inference time</dt>
              <dd className="tabular">{decision ? `${decision.inference_ms.toFixed(2)} ms (CPU)` : "—"}</dd>
            </dl>
          </div>
        </div>
      )}
    </div>
  );
}
