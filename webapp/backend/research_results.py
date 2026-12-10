"""Load previously completed experiments (paper/results) and training histories (model/run-01).

Every number is computed from the raw files at request time; nothing is hard-coded.
"""

import re
from datetime import datetime

import pandas as pd

from .config import (
    FIXED_GREEN_OPTIONS,
    MODEL_DIR,
    RESEARCH_RESULTS_CSV,
    RESEARCH_TRACES_CSV,
    TRAINING_LOG,
)
from .metrics import reduction_pct

METRICS = ["avg_queue", "max_queue", "mean_halt_per_vehicle_s", "total_delay_s", "arrived"]
FIXED_CYCLE_NAMES = {f"FT-{green}" for green in FIXED_GREEN_OPTIONS}


def load_research_df() -> pd.DataFrame:
    return pd.read_csv(RESEARCH_RESULTS_CSV)


def research_summary() -> dict:
    df = load_research_df()
    grouped = df.groupby(["load", "controller"])[METRICS].agg(["mean", "std", "count"])
    summary = []
    for (load, controller), row in grouped.iterrows():
        item = {"load": int(load), "controller": controller}
        for m in METRICS:
            item[f"{m}_mean"] = float(row[(m, "mean")])
            item[f"{m}_std"] = float(row[(m, "std")])
        item["n_seeds"] = int(row[(METRICS[0], "count")])
        summary.append(item)

    reductions = []
    for load in sorted(df["load"].unique()):
        rows = {s["controller"]: s for s in summary if s["load"] == load}
        fixed = {name: row for name, row in rows.items() if name in FIXED_CYCLE_NAMES}
        if not fixed:
            continue
        best_name = min(fixed, key=lambda k: fixed[k]["mean_halt_per_vehicle_s_mean"])
        dqn = rows.get("DQN")
        entry = {
            "load": int(load),
            "best_fixed": best_name,
            "dqn_halt": dqn["mean_halt_per_vehicle_s_mean"] if dqn else None,
            "best_fixed_halt": fixed[best_name]["mean_halt_per_vehicle_s_mean"],
            "halt_reduction_pct": reduction_pct(
                fixed[best_name]["mean_halt_per_vehicle_s_mean"],
                dqn["mean_halt_per_vehicle_s_mean"] if dqn else None,
            ),
            "queue_reduction_pct": reduction_pct(
                fixed[best_name]["avg_queue_mean"], dqn["avg_queue_mean"] if dqn else None
            ),
            "per_controller_halt_reduction_pct": {
                k: reduction_pct(
                    v["mean_halt_per_vehicle_s_mean"],
                    dqn["mean_halt_per_vehicle_s_mean"] if dqn else None,
                )
                for k, v in fixed.items()
            },
        }
        reductions.append(entry)

    return {
        "source": str(RESEARCH_RESULTS_CSV.relative_to(RESEARCH_RESULTS_CSV.parents[2])),
        "generated_by": "paper/evaluate.py",
        "label": "Previously completed experiments",
        "controllers": sorted(df["controller"].unique().tolist()),
        "loads": sorted(int(v) for v in df["load"].unique()),
        "seeds": sorted(int(v) for v in df["seed"].unique()),
        "raw": df.to_dict(orient="records"),
        "summary": summary,
        "reductions": reductions,
        "queue_trace": load_queue_trace(),
    }


def load_queue_trace(stride: int = 10) -> dict | None:
    if not RESEARCH_TRACES_CSV.exists():
        return None
    df = pd.read_csv(RESEARCH_TRACES_CSV)
    df = df.iloc[::stride]
    return {
        "description": "Per-step queue length, 1000 vehicles, seed 10000 (every 10th step)",
        "columns": [c for c in df.columns if c != "step"],
        "rows": df.to_dict(orient="records"),
    }


def _read_series(name: str) -> list[float] | None:
    path = MODEL_DIR / f"plot_{name}_data.txt"
    if not path.exists():
        return None
    return [float(x) for x in path.read_text().split()]


def training_results() -> dict:
    reward = _read_series("reward")
    delay = _read_series("delay")
    queue = _read_series("queue")
    episodes = len(queue or delay or reward or [])

    log_info: dict = {"available": TRAINING_LOG.exists()}
    epsilons: list[float] = []
    if TRAINING_LOG.exists():
        text = TRAINING_LOG.read_text(encoding="utf-8-sig", errors="replace")
        m_start = re.search(r"Start time: ([\d\-: .]+)", text)
        m_end = re.search(r"End time: ([\d\-: .]+)", text)
        epsilons = [float(v) for v in re.findall(r"Epsilon: ([\d.]+)", text)]
        if m_start and m_end:
            t0 = datetime.fromisoformat(m_start.group(1).strip())
            t1 = datetime.fromisoformat(m_end.group(1).strip())
            log_info.update(
                start=t0.isoformat(timespec="seconds"),
                end=t1.isoformat(timespec="seconds"),
                duration_seconds=(t1 - t0).total_seconds(),
            )
        log_info["episodes_logged"] = len(re.findall(r"Episode \d+ of \d+", text))

    rows = [
        {
            "episode": i + 1,
            "reward": reward[i] if reward else None,
            "cumulative_delay": delay[i] if delay else None,
            "avg_queue": queue[i] if queue else None,
            "epsilon": epsilons[i] if i < len(epsilons) else None,
        }
        for i in range(episodes)
    ]
    return {
        "source_dir": "model/run-01",
        "episodes": episodes,
        "history": rows,
        "loss_recorded": False,
        "loss_note": "The training code (tlcs.model.Model.train_batch) does not record the "
        "loss, so no loss curve is available.",
        "log": log_info,
        "plots": [p.name for p in sorted(MODEL_DIR.glob("plot_*.png"))],
    }
