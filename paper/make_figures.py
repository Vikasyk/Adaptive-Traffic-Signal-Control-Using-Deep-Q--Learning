"""Build the paper's figures and LaTeX result tables from the real run outputs.

Run from the project root after training and paper/evaluate.py have finished:

    .venv\\Scripts\\python.exe paper\\make_figures.py --model-path model\\run-01
"""

import argparse
import csv
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

OUT = Path("paper/figures")
RES = Path("paper/results")

TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e5e5e5"
RAW = "#b8b8b8"
# Categorical slots 1-6 of the reference palette, in fixed order (validated: adjacent CVD
# delta E >= 11.8). Several sit below 3:1 on white, so Table I carries the exact values.
COLORS = {
    "DQN": "#257de0",
    "FT-10": "#f47230",
    "FT-20": "#00b894",
    "FT-30": "#f2a600",
    "Webster": "#ee7fac",
    "Actuated": "#008a17",
}
ORDER = ["DQN", "FT-10", "FT-20", "FT-30", "Webster", "Actuated"]

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
        "font.size": 8,
        "axes.edgecolor": TEXT2,
        "axes.labelcolor": TEXT,
        "xtick.color": TEXT2,
        "ytick.color": TEXT2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "legend.frameon": False,
        "pdf.fonttype": 42,
    }
)
COL_W = 3.5  # IEEE single column width (in)


def read_series(path: Path) -> list[float]:
    return [float(x) for x in path.read_text().split()]


def moving_avg(x: list[float], k: int = 10) -> np.ndarray:
    a = np.asarray(x)
    return np.array([a[max(0, i - k + 1) : i + 1].mean() for i in range(len(a))])


def training_figure(model_path: Path) -> dict:
    panels = [
        ("reward", "Sum of neg. rewards"),
        ("delay", "Total halting time (veh·s)"),
        ("queue", "Avg. queue (veh)"),
    ]
    fig, axes = plt.subplots(3, 1, figsize=(COL_W, 4.2), sharex=True)
    summary = {}
    for ax, (key, label) in zip(axes, panels, strict=True):
        y = read_series(model_path / f"plot_{key}_data.txt")
        x = np.arange(1, len(y) + 1)
        ax.plot(x, y, color=RAW, linewidth=1, label="Per episode")
        ax.plot(x, moving_avg(y), color=COLORS["DQN"], linewidth=2, label="10-episode mean")
        ax.set_ylabel(label)
        summary[key] = y
    axes[0].legend(loc="lower right", fontsize=7)
    axes[-1].set_xlabel("Training episode")
    axes[-1].set_xlim(1, len(summary["queue"]))
    fig.align_ylabels(axes)
    fig.tight_layout()
    fig.savefig(OUT / "fig_training.pdf")
    fig.savefig(OUT / "fig_training.png", dpi=200)
    plt.close(fig)
    return summary


def load_results() -> list[dict]:
    with (RES / "results.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def aggregate(rows: list[dict]) -> dict:
    g = defaultdict(lambda: defaultdict(list))
    for r in rows:
        key = (r["controller"], int(r["load"]))
        for m in ("total_delay_s", "avg_queue", "max_queue", "mean_halt_per_vehicle_s", "arrived"):
            g[key][m].append(float(r[m]))
    return g


def comparison_figure(agg: dict, loads: list[int]) -> None:
    fig, ax = plt.subplots(figsize=(COL_W, 2.5))
    width = 0.84 / len(ORDER)
    x = np.arange(len(loads))
    for i, c in enumerate(ORDER):
        means = [st.mean(agg[(c, ld)]["mean_halt_per_vehicle_s"]) for ld in loads]
        sds = [st.stdev(agg[(c, ld)]["mean_halt_per_vehicle_s"]) for ld in loads]
        ax.bar(
            x + (i - (len(ORDER) - 1) / 2) * width,
            means,
            width * 0.92,
            yerr=sds,
            color=COLORS[c],
            label=c,
            error_kw={"elinewidth": 0.8, "capsize": 1.5, "ecolor": TEXT2},
        )
    ax.set_xticks(x, [f"{ld} vehicles" for ld in loads])
    ax.set_ylabel("Mean halting time per vehicle (s)")
    ax.grid(axis="x", visible=False)
    ax.legend(ncol=3, loc="lower left", fontsize=7, bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    fig.savefig(OUT / "fig_comparison.pdf")
    fig.savefig(OUT / "fig_comparison.png", dpi=200)
    plt.close(fig)


def trace_figure(best_baseline: str) -> None:
    with (RES / "queue_traces.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    steps = np.array([int(r["step"]) for r in rows]) / 60.0
    fig, ax = plt.subplots(figsize=(COL_W, 1.9))
    for c in (best_baseline, "DQN"):
        y = np.array([float(r[c]) for r in rows])
        y = np.convolve(y, np.ones(60) / 60, mode="same")  # 1-min rolling mean
        ax.plot(steps, y, color=COLORS[c], linewidth=1.6, label=c)
    ax.set_xlabel("Simulation time (min)")
    ax.set_ylabel("Queue length (veh)")
    ax.set_xlim(0, steps[-1])
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper right", fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "fig_queue_trace.pdf")
    fig.savefig(OUT / "fig_queue_trace.png", dpi=200)
    plt.close(fig)


def results_table(agg: dict, loads: list[int]) -> str:
    lines = [
        r"\begin{tabular}{llrrrr}",
        r"\toprule",
        r"Load & Controller & Avg. queue & Max queue & Halt/veh (s) & Arrived \\",
        r"\midrule",
    ]
    metrics = ("avg_queue", "max_queue", "mean_halt_per_vehicle_s")
    for ld in loads:
        # Bold the best controller in each metric column separately.
        best = {m: min(ORDER, key=lambda c, m=m: st.mean(agg[(c, ld)][m])) for m in metrics}
        for j, c in enumerate(ORDER):
            d = agg[(c, ld)]
            cells = [
                f"{st.mean(d['avg_queue']):.2f} $\\pm$ {st.stdev(d['avg_queue']):.2f}",
                f"{st.mean(d['max_queue']):.1f}",
                f"{st.mean(d['mean_halt_per_vehicle_s']):.1f}",
                f"{st.mean(d['arrived']):.0f}",
            ]
            cells = [
                rf"\textbf{{{v}}}" if k < len(metrics) and best[metrics[k]] == c else v
                for k, v in enumerate(cells)
            ]
            first = str(ld) if j == 0 else ""
            lines.append(f"{first} & {c} & " + " & ".join(cells) + r" \\")
        if ld != loads[-1]:
            lines.append(r"\midrule")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def webster_table(info: dict) -> str:
    lines = [
        r"\begin{tabular}{rrrrrr}",
        r"\toprule",
        r"Load & Peak flow (veh/h) & $Y$ & $C_0$ (s) & $G_\text{through}$ (s) & $G_\text{left}$ (s) \\",
        r"\midrule",
    ]
    for load, plan in info["webster"].items():
        g = plan["greens_s"]
        lines.append(
            f"{load} & {plan['peak_flow_veh_h']:.0f} & {plan['Y']:.3f} & {plan['cycle_s']:.1f} "
            f"& {g[0]} & {g[1]} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def tuning_table(log_file: Path) -> str:
    """Grid of mean total halting time (veh·s) from paper/tune_actuated.log."""
    pattern = re.compile(r"min green\s+(\d+) s, max gap ([\d.]+) s: mean halting\s+(\d+)")
    grid: dict[tuple[int, float], int] = {}
    for line in log_file.read_text(encoding="utf-8").splitlines():
        m = pattern.search(line)
        if m:
            grid[(int(m.group(1)), float(m.group(2)))] = int(m.group(3))
    mins = sorted({k[0] for k in grid})
    gaps = sorted({k[1] for k in grid})
    best = min(grid, key=grid.get)
    lines = [
        r"\begin{tabular}{r" + "r" * len(gaps) + "}",
        r"\toprule",
        r"Min.\ green & \multicolumn{" + str(len(gaps)) + r"}{c}{Maximum gap (s)} \\",
        r"\cmidrule(l){2-" + str(len(gaps) + 1) + "}",
        "(s) & " + " & ".join(f"{g:.0f}" for g in gaps) + r" \\",
        r"\midrule",
    ]
    for mg in mins:
        cells = []
        for g in gaps:
            v = f"{grid[(mg, g)]:,}".replace(",", r"\,")
            cells.append(rf"\textbf{{{v}}}" if (mg, g) == best else v)
        lines.append(f"{mg} & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


PAIRED_LABELS = {"Actuated": r"Actuated (2\,s)", "Actuated-5s": r"Actuated (5\,s)"}


def paired_table(rows: list[dict], loads: list[int], baselines: list[str]) -> str:
    """Per-scenario reduction in total halting time of the DQN agent relative to each baseline."""
    delay = {
        (r["controller"], int(r["load"]), int(r["seed"])): float(r["total_delay_s"]) for r in rows
    }
    seeds = sorted({int(r["seed"]) for r in rows})
    lines = [
        r"\begin{tabular}{llrcc}",
        r"\toprule",
        r"Baseline & Load & Mean (\%) & Per-seed range (\%) & Agent better \\",
        r"\midrule",
    ]
    for i, b in enumerate(baselines):
        for j, ld in enumerate(loads):
            reds = [100 * (1 - delay[("DQN", ld, s)] / delay[(b, ld, s)]) for s in seeds]
            mean = 100 * (
                1
                - sum(delay[("DQN", ld, s)] for s in seeds) / sum(delay[(b, ld, s)] for s in seeds)
            )
            wins = sum(x > 0 for x in reds)
            name = PAIRED_LABELS.get(b, b) if j == 0 else ""
            lines.append(
                f"{name} & {ld} & {mean:+.1f} & [{min(reds):+.1f}, {max(reds):+.1f}] "
                f"& {wins}/{len(seeds)} \\\\"
            )
        if i != len(baselines) - 1:
            lines.append(r"\midrule")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def min_green_table(rows: list[dict], loads: list[int]) -> str:
    """Mean halting time per vehicle of the actuated controller with 2 s and 5 s minimum greens."""
    cols = [("Actuated", r"Act.\ (2\,s)"), ("Actuated-5s", r"Act.\ (5\,s)"),
            ("Webster", "Webster"), ("DQN", "DQN")]
    lines = [
        r"\begin{tabular}{r" + "r" * len(cols) + "}",
        r"\toprule",
        "Load & " + " & ".join(label for _, label in cols) + r" \\",
        r"\midrule",
    ]
    for ld in loads:
        vals = [
            st.mean(float(r["mean_halt_per_vehicle_s"]) for r in rows
                    if r["controller"] == c and int(r["load"]) == ld)
            for c, _ in cols
        ]
        lines.append(f"{ld} & " + " & ".join(f"{v:.1f}" for v in vals) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def policy_table(path: Path) -> str:
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    controllers = ["DQN", "FT-10", "Webster", "Actuated"]
    lines = [
        r"\begin{tabular}{rlrrrrr}",
        r"\toprule",
        r"Load & Controller & Left-turn & \multicolumn{2}{c}{Mean green (s)} & Empty & Changes \\",
        r"\cmidrule(lr){4-5}",
        r" & & green (\%) & through & left & start (\%) & per h \\",
        r"\midrule",
    ]
    loads = sorted({int(r["load"]) for r in rows})
    for ld in loads:
        for j, c in enumerate(controllers):
            sel = [r for r in rows if r["controller"] == c and int(r["load"]) == ld]
            m = lambda k, sel=sel: st.mean(float(r[k]) for r in sel)
            left = 100 * (m("green_share_NSL") + m("green_share_EWL"))
            first = str(ld) if j == 0 else ""
            lines.append(
                f"{first} & {c} & {left:.1f} & {m('mean_green_through_s'):.1f} & "
                f"{m('mean_green_left_s'):.1f} & {100 * m('empty_start_share'):.1f} & "
                f"{m('phase_changes_per_h'):.0f} \\\\"
            )
        if ld != loads[-1]:
            lines.append(r"\midrule")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-path", type=Path, default=Path("model/run-01"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    tr = training_figure(args.model_path)
    rows = load_results()
    agg = aggregate(rows)
    loads = sorted({int(r["load"]) for r in rows})
    comparison_figure(agg, loads)
    best_baseline = min(
        (c for c in ORDER if c != "DQN"), key=lambda c: st.mean(agg[(c, 1000)]["avg_queue"])
    )
    trace_figure(best_baseline)
    (RES / "table_results.tex").write_text(results_table(agg, loads), encoding="utf-8")
    min5 = RES / "results_actuated_min5.csv"
    paired_rows, paired_baselines = rows, ["FT-10", "Webster", "Actuated"]
    if min5.exists():
        with min5.open(encoding="utf-8") as f:
            paired_rows = rows + list(csv.DictReader(f))
        paired_baselines = [*paired_baselines, "Actuated-5s"]
        (RES / "table_min_green.tex").write_text(
            min_green_table(paired_rows, loads), encoding="utf-8"
        )
    (RES / "table_paired.tex").write_text(
        paired_table(paired_rows, loads, paired_baselines), encoding="utf-8"
    )
    info = json.loads((RES / "baselines.json").read_text(encoding="utf-8"))
    (RES / "table_webster.tex").write_text(webster_table(info), encoding="utf-8")
    (RES / "table_tuning.tex").write_text(
        tuning_table(Path("paper/tune_actuated.log")), encoding="utf-8"
    )
    if (RES / "policy_analysis.csv").exists():
        (RES / "table_policy.tex").write_text(
            policy_table(RES / "policy_analysis.csv"), encoding="utf-8"
        )

    # Print numbers to quote in the text.
    q = tr["queue"]
    print(f"Training avg queue: first10={st.mean(q[:10]):.2f} last10={st.mean(q[-10:]):.2f}")
    d = tr["delay"]
    print(f"Training delay: first10={st.mean(d[:10]):.0f} last10={st.mean(d[-10:]):.0f}")
    print(f"Best baseline at 1000: {best_baseline}")
    for ld in loads:
        for c in ORDER:
            a = agg[(c, ld)]
            print(
                f"{ld:5d} {c:6s} avgQ={st.mean(a['avg_queue']):7.2f}±{st.stdev(a['avg_queue']):.2f} "
                f"halt/veh={st.mean(a['mean_halt_per_vehicle_s']):7.1f} "
                f"maxQ={st.mean(a['max_queue']):6.1f} arrived={st.mean(a['arrived']):.0f}"
            )


if __name__ == "__main__":
    main()
