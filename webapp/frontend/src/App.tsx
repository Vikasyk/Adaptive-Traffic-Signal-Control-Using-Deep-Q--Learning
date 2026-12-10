import { Activity, BarChart3, BrainCircuit, Info, TrafficCone } from "lucide-react";
import { useEffect, useState } from "react";
import { useSimulationSocket } from "./hooks/useSimulationSocket";
import { About } from "./pages/About";
import { AnnModel } from "./pages/AnnModel";
import { LiveSimulation } from "./pages/LiveSimulation";
import { PerformanceAnalysis } from "./pages/PerformanceAnalysis";

const PAGES = [
  { id: "live", label: "Live Simulation", icon: Activity },
  { id: "analysis", label: "Performance Analysis", icon: BarChart3 },
  { id: "model", label: "ANN Model", icon: BrainCircuit },
  { id: "about", label: "About Project", icon: Info },
] as const;
type PageId = (typeof PAGES)[number]["id"];

const fromHash = (): PageId => {
  const h = location.hash.replace("#/", "") as PageId;
  return PAGES.some((p) => p.id === h) ? h : "live";
};

export default function App() {
  const [page, setPage] = useState<PageId>(fromHash);
  const socket = useSimulationSocket(4);

  useEffect(() => {
    const on = () => setPage(fromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  return (
    <div className="min-h-full">
      <header className="sticky top-0 z-20 border-b border-line bg-[#0a1020]/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1680px] flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/15 ring-1 ring-cyan-400/40">
              <TrafficCone size={18} className="text-cyan-300" />
            </div>
            <div>
              <div className="text-[15px] font-bold leading-tight tracking-tight">TrafficFlow AI</div>
              <div className="text-[11px] leading-tight text-muted">Fixed-time vs. trained DQN · SUMO</div>
            </div>
          </div>
          <nav className="flex gap-1">
            {PAGES.map((p) => {
              const Icon = p.icon;
              const active = page === p.id;
              return (
                <a
                  key={p.id}
                  href={`#/${p.id}`}
                  className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition ${
                    active ? "bg-cyan-500/15 text-cyan-200 ring-1 ring-cyan-500/40" : "text-slate-300 hover:bg-panel-2"
                  }`}
                >
                  <Icon size={15} /> {p.label}
                </a>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-2 text-[12px] text-muted">
            <span className={`h-2 w-2 rounded-full ${socket.connected ? "bg-emerald-400" : "bg-red-400"}`} />
            {socket.connected ? "Backend connected" : "Backend offline"}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1680px] px-5 py-5">
        {page === "live" && <LiveSimulation socket={socket} />}
        {page === "analysis" && <PerformanceAnalysis />}
        {page === "model" && <AnnModel />}
        {page === "about" && <About />}
      </main>
      <footer className="mx-auto max-w-[1680px] px-5 pb-6 text-[11px] text-muted">
        Simulation-generated traffic (SUMO), not real-world road data. Agent and environment from A. Vidali,
        Deep-QLearning-Agent-for-Traffic-Signal-Control (MIT).
      </footer>
    </div>
  );
}
