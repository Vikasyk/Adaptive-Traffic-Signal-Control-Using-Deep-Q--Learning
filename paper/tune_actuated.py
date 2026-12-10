"""Choose the settings of the SUMO actuated baseline on training traffic.

Tries a small grid of minimum green and maximum gap on training seeds at the training demand
(1000 vehicles) and prints the total halting time of each setting. The test seeds used in
paper/evaluate.py are not touched. Run from the project root:

    .venv\\Scripts\\python.exe paper\\tune_actuated.py
"""

import itertools
import statistics as st
from pathlib import Path

from baselines import write_actuated_program
from evaluate import run_actuated

WORK = Path("paper/results/work")
SEEDS = (0, 1, 2, 3, 4)  # training seeds
LOAD = 1000
MIN_GREENS = (2, 3, 5, 8)
MAX_GAPS = (2.0, 3.0, 4.0, 5.0)
MAX_GREEN_THROUGH = 60
MAX_GREEN_LEFT = 30


def main() -> None:
    results = []
    for min_green, max_gap in itertools.product(MIN_GREENS, MAX_GAPS):
        program = WORK / f"actuated_min{min_green}_gap{max_gap}.add.xml"
        write_actuated_program(program, min_green, MAX_GREEN_THROUGH, MAX_GREEN_LEFT, max_gap)
        delays = [run_actuated(LOAD, seed, program)["total_delay_s"] for seed in SEEDS]
        results.append((st.mean(delays), min_green, max_gap))
        print(f"min green {min_green:2d} s, max gap {max_gap:.1f} s: mean halting {st.mean(delays):8.0f} veh*s", flush=True)
    best = min(results)
    print(f"Best: min green {best[1]} s, max gap {best[2]} s ({best[0]:.0f} veh*s)")


if __name__ == "__main__":
    main()
