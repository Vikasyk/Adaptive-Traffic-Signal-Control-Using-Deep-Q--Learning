"""Evaluate the actuated controller with a conventional 5 s minimum green on the test scenarios.

The main evaluation uses the 2 s minimum green found best on training traffic. This script
checks how much of the actuated controller's lead over the DQN agent depends on that setting.
It uses the best maximum gap for a 5 s minimum green from paper/tune_actuated.log (5 s).
Run from the project root, after paper/evaluate.py:

    .venv\\Scripts\\python.exe paper\\sensitivity_actuated.py

Writes paper/results/results_actuated_min5.csv.
"""

import csv
from pathlib import Path

from baselines import write_actuated_program
from evaluate import (
    ACTUATED_MAX_GREEN_LEFT,
    ACTUATED_MAX_GREEN_THROUGH,
    LOADS,
    SEEDS,
    WORK,
    run_actuated,
)

MIN_GREEN = 5
MAX_GAP = 5.0
OUT = Path("paper/results/results_actuated_min5.csv")


def main() -> None:
    program = WORK / "actuated_min5.add.xml"
    write_actuated_program(
        program, MIN_GREEN, ACTUATED_MAX_GREEN_THROUGH, ACTUATED_MAX_GREEN_LEFT, MAX_GAP
    )
    rows = []
    for load in LOADS:
        for seed in SEEDS:
            row = run_actuated(load, seed, program, controller="Actuated-5s")
            row.pop("_queues")
            rows.append(row)
            print(f"load={load} seed={seed} delay={row['total_delay_s']}", flush=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
