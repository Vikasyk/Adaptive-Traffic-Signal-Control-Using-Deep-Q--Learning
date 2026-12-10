import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt } from "../services/api";

interface Layer { index: number; type: string; in_features?: number; out_features?: number; parameters?: number }
interface Arch {
  checkpoint: string;
  checkpoint_sha256: string;
  checkpoint_bytes: number;
  module_class: string;
  layers: Layer[];
  input_dim: number;
  output_dim: number;
  hidden_layers: number;
  hidden_width: number;
  hidden_activation: string;
  output_activation: string;
  total_parameters: number;
  loss_function: string;
  optimizer: string;
  settings: Record<string, number | string | boolean>;
  torch_version: string;
}
interface Training {
  source_dir: string;
  episodes: number;
  history: { episode: number; reward: number | null; cumulative_delay: number | null; avg_queue: number | null; epsilon: number | null }[];
  loss_recorded: boolean;
  loss_note: string;
  log: { available: boolean; start?: string; end?: string; duration_seconds?: number; episodes_logged?: number };
  plots: string[];
}

const ACTIONS = ["NS", "NS-left", "EW", "EW-left"];
const AXIS = { stroke: "#5b6b8c", fontSize: 11, tickLine: false };

function NetworkDiagram({ arch }: { arch: Arch }) {
  const [hover, setHover] = useState<number | null>(null);
  const linear = arch.layers.filter((l) => l.type === "Linear");
  const cols = [
    { label: "Input", n: arch.input_dim, sub: "occupancy cells", act: "", params: 0 },
    ...linear.slice(0, -1).map((l, i) => ({ label: `Hidden ${i + 1}`, n: l.out_features!, sub: `${l.in_features}→${l.out_features}`, act: "ReLU", params: l.parameters! })),
    { label: "Output", n: arch.output_dim, sub: "Q-values", act: "linear", params: linear[linear.length - 1].parameters! },
  ];
  const W = 1000;
  const H = 300;
  const x = (i: number) => 60 + (i * (W - 120)) / (cols.length - 1);
  const nodeYs = (n: number, ci: number) => {
    const shown = ci === cols.length - 1 ? n : Math.min(n, 9);
    return Array.from({ length: shown }, (_, k) => 40 + ((k + 0.5) * (H - 90)) / shown);
  };
  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} className="min-w-[760px]">
        {cols.slice(0, -1).map((c, ci) =>
          nodeYs(c.n, ci).flatMap((y1, a) =>
            nodeYs(cols[ci + 1].n, ci + 1).map((y2, b) => (
              <line key={`${ci}-${a}-${b}`} x1={x(ci)} y1={y1} x2={x(ci + 1)} y2={y2}
                stroke={hover === ci + 1 ? "#22d3ee" : "#1e2b47"} strokeWidth={hover === ci + 1 ? 0.8 : 0.6} />
            )),
          ),
        )}
        {cols.map((c, ci) => {
          const ys = nodeYs(c.n, ci);
          return (
            <g key={ci} onMouseEnter={() => setHover(ci)} onMouseLeave={() => setHover(null)} className="cursor-default">
              <rect x={x(ci) - 34} y={20} width={68} height={H - 50} rx={10} fill={hover === ci ? "rgba(34,211,238,0.07)" : "transparent"} />
              {ys.map((y, k) => (
                <circle key={k} cx={x(ci)} cy={y} r={ci === cols.length - 1 ? 9 : 7}
                  fill={ci === 0 ? "#0e7490" : ci === cols.length - 1 ? "#16a6bf" : "#334766"} stroke="#0a1020" strokeWidth={2} />
              ))}
              {c.n > ys.length && <text x={x(ci)} y={H - 42} textAnchor="middle" fill="#8a9abb" fontSize={11}>⋮ {c.n} total</text>}
              {ci === cols.length - 1 && ys.map((y, k) => <text key={k} x={x(ci) + 16} y={y + 4} fill="#cbd5e1" fontSize={11}>{ACTIONS[k]}</text>)}
              <text x={x(ci)} y={14} textAnchor="middle" fill="#e8eefc" fontSize={12} fontWeight={600}>{c.label}</text>
              <text x={x(ci)} y={H - 22} textAnchor="middle" fill="#8a9abb" fontSize={11}>{c.n} {c.act && `· ${c.act}`}</text>
              <text x={x(ci)} y={H - 6} textAnchor="middle" fill="#5b6b8c" fontSize={10}>{c.params ? `${c.params.toLocaleString()} params` : c.sub}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function TrainChart({ data, k, title, unit, color = "#16a6bf" }: { data: Training["history"]; k: keyof Training["history"][number]; title: string; unit: string; color?: string }) {
  return (
    <div className="card p-4">
      <div className="text-[14px] font-semibold">{title}</div>
      <div className="mb-2 text-[11px] text-muted">{unit}</div>
      <div className="h-48">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 4, right: 8, left: -6, bottom: 0 }}>
            <CartesianGrid stroke="#1c2843" vertical={false} />
            <XAxis dataKey="episode" {...AXIS} />
            <YAxis {...AXIS} width={56} />
            <Tooltip
              contentStyle={{ background: "#0b1324", border: "1px solid #22304d", borderRadius: 8, fontSize: 12 }}
              labelFormatter={(e) => `Episode ${e}`}
              formatter={(v: any) => [Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }), title]}
            />
            <Line dataKey={k as string} stroke={color} strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

const CONCEPTS: [string, string][] = [
  ["Artificial neuron", "Computes a weighted sum of its inputs plus a bias, then applies an activation function. Each of the 400 units in a hidden layer is one neuron."],
  ["Forward propagation", "The 80-value traffic state passes layer by layer: z = W·x + b, a = ReLU(z). The final layer outputs four numbers, one Q-value per signal phase."],
  ["Weights and biases", "The learnable parameters (675,604 here). They were fitted during the 100 training episodes and are only read, never changed, by this application."],
  ["ReLU activation", "ReLU(z) = max(0, z). It lets the network model non-linear relations between queue patterns and good phase choices."],
  ["Deep Q-Network (DQN)", "A neural network that approximates Q(s, a), the expected discounted future reward of taking action a in state s. The controller picks the action with the highest Q."],
  ["Experience replay", "Each transition (s, a, r, s′) is stored in a memory of up to 50,000 samples. Training draws random minibatches of 100, which breaks the correlation between consecutive steps."],
  ["Bellman equation", "Training target: y = r + γ · maxₐ′ Q(s′, a′), with γ = 0.75. The network learns to make Q(s, a) consistent with this one-step look-ahead."],
  ["Reward function", "r = W(t−1) − W(t), the decrease in total accumulated waiting time of the vehicles on the incoming roads. Positive when the action relieves congestion."],
  ["Mean Squared Error", "Loss = mean((Q(s, a) − y)²) over the minibatch: how far predictions are from the Bellman targets."],
  ["Backpropagation", "Computes the gradient of the loss with respect to every weight by the chain rule, layer by layer from output to input."],
  ["Adam optimizer", "Updates weights with per-parameter adaptive step sizes (learning rate 0.001), using running averages of gradients and squared gradients."],
  ["Action selection", "Training used ε-greedy exploration with ε decaying 1.0 → 0.01. Evaluation and this app use ε = 0: always the arg-max Q-value."],
];

export function AnnModel() {
  const [arch, setArch] = useState<Arch | null>(null);
  const [train, setTrain] = useState<Training | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.get<Arch>("/api/model/architecture").then(setArch).catch((e) => setError(e.message));
    api.get<Training>("/api/model/training-results").then(setTrain).catch((e) => setError(e.message));
  }, []);
  if (error) return <div className="card p-4 text-red-300">{error}</div>;
  if (!arch || !train) return <div className="card p-4 text-muted">Loading model…</div>;

  const s = arch.settings;
  const dur = train.log.duration_seconds;
  const facts: [string, string][] = [
    ["Input dimensions", `${arch.input_dim} (binary occupancy)`],
    ["Hidden layers", `${arch.hidden_layers} × ${arch.hidden_width} neurons`],
    ["Output dimensions", `${arch.output_dim} Q-values (NS, NS-left, EW, EW-left)`],
    ["Activations", `${arch.hidden_activation} (hidden) · ${arch.output_activation}`],
    ["Trainable parameters", arch.total_parameters.toLocaleString()],
    ["Loss function", arch.loss_function],
    ["Optimizer", arch.optimizer],
    ["Learning rate", String(s.learning_rate)],
    ["Discount factor γ", String(s.gamma)],
    ["Replay memory", `${Number(s.memory_size_min).toLocaleString()} min · ${Number(s.memory_size_max).toLocaleString()} max samples`],
    ["Batch size", String(s.batch_size)],
    ["Updates per episode", String(s.training_epochs)],
    ["Training episodes", `${train.episodes} (log: ${train.log.episodes_logged ?? "n/a"})`],
    ["Training duration", dur ? `${Math.floor(dur / 60)} min ${Math.round(dur % 60)} s (CPU)` : "not available"],
    ["Episode length", `${s.max_steps} s simulated, ${s.n_cars_generated} vehicles`],
    ["Checkpoint", "model/run-01/trained_model.pt"],
    ["Checkpoint size / sha256", `${(arch.checkpoint_bytes / 1e6).toFixed(2)} MB · ${arch.checkpoint_sha256.slice(0, 16)}…`],
  ];

  return (
    <div className="space-y-4">
      <div className="card p-4">
        <div className="flex flex-wrap items-baseline gap-3">
          <h1 className="text-lg font-semibold">Trained Deep Q-Network</h1>
          <span className="text-[12px] text-muted">read from the saved checkpoint ({arch.module_class}, PyTorch {arch.torch_version}, CPU)</span>
        </div>
        <p className="mt-1 text-[13px] text-slate-300">
          The configuration value <code>num_layers = {String(s.num_layers)}</code> counts the extra 400→400 layers. Including the first
          80→400 layer, the checkpoint has <b>{arch.hidden_layers} hidden layers</b>. Hover a layer to highlight its incoming weights.
        </p>
        <div className="mt-3"><NetworkDiagram arch={arch} /></div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_1.4fr]">
        <div className="card p-4">
          <h2 className="mb-2 font-semibold">Model and training configuration</h2>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[13px]">
            {facts.map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted">{k}</dt>
                <dd className="tabular text-slate-100">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="card p-4">
          <h2 className="mb-2 font-semibold">Layer-by-layer</h2>
          <table className="w-full text-[13px]">
            <thead><tr className="border-b border-line text-left text-[11px] uppercase text-muted"><th className="py-1.5">#</th><th>Layer</th><th>Shape</th><th className="text-right">Parameters</th></tr></thead>
            <tbody>
              {arch.layers.map((l) => (
                <tr key={l.index} className="border-b border-line/50">
                  <td className="py-1 text-muted">{l.index}</td>
                  <td>{l.type}</td>
                  <td className="tabular">{l.type === "Linear" ? `${l.in_features} → ${l.out_features}` : "element-wise max(0, z)"}</td>
                  <td className="text-right tabular">{l.parameters?.toLocaleString() ?? "0"}</td>
                </tr>
              ))}
              <tr><td /><td className="py-1.5 font-semibold">Total</td><td /><td className="text-right font-semibold tabular">{arch.total_parameters.toLocaleString()}</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <div className="mb-2 flex flex-wrap items-baseline gap-3">
          <h2 className="font-semibold">Training history</h2>
          <span className="text-[12px] text-muted">
            from {train.source_dir}/plot_*_data.txt and run-01-train.log
            {train.log.start && ` · ${train.log.start.replace("T", " ")} → ${train.log.end?.slice(11)}`}
          </span>
        </div>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <TrainChart data={train.history} k="reward" title="Cumulative negative reward" unit="per episode (higher is better)" />
          <TrainChart data={train.history} k="cumulative_delay" title="Cumulative waiting time" unit="vehicle-seconds per episode" />
          <TrainChart data={train.history} k="avg_queue" title="Average queue length" unit="vehicles per episode" />
          <TrainChart data={train.history} k="epsilon" title="Exploration rate ε" unit="from training log" color="#9887ef" />
        </div>
        <p className="mt-2 text-[12px] text-muted">
          Training loss: <span className="text-slate-300">not recorded.</span> {train.loss_note} Training averages ({fmt(train.history.slice(0, 10).reduce((a, r) => a + (r.avg_queue ?? 0), 0) / 10, 2)} veh
          queue in the first 10 episodes vs. {fmt(train.history.slice(-10).reduce((a, r) => a + (r.avg_queue ?? 0), 0) / 10, 2)} in the last 10) include exploration.
        </p>
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          {train.plots.map((p) => (
            <a key={p} href={`/static/training/${p}`} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-lg bg-white p-1">
              <img src={`/static/training/${p}`} alt={p} className="w-full" loading="lazy" />
            </a>
          ))}
        </div>
      </div>

      <div className="card p-4">
        <h2 className="mb-3 font-semibold">ANN concepts used in this project</h2>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {CONCEPTS.map(([t, d]) => (
            <div key={t} className="rounded-lg border border-line bg-panel-2/50 p-3">
              <div className="text-[13px] font-semibold text-cyan-200">{t}</div>
              <p className="mt-1 text-[12.5px] leading-relaxed text-slate-300">{d}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
