"""Analyse how each controller allocates green time on the test scenarios.

For the DQN agent, FT-10, the Webster plan and the actuated controller, records every green
period (a run of consecutive green time for one phase) and reports:
  - the share of all green time given to each phase,
  - the mean length of a green period for through and left-turn phases,
  - the share of green periods that started with no vehicle within 100 m of the stop line on
    the lanes they serve (judged when the controller commits to the phase, i.e. at the start of
    the preceding yellow),
  - the number of phase changes per hour,
  - for the DQN agent, the CPU time per decision.

Run from the project root after paper/evaluate.py (it reads paper/results/baselines.json):

    .venv\\Scripts\\python.exe paper\\analyze_policy.py --model-path model\\run-01

Writes paper/results/policy_analysis.csv (one row per controller x load x seed).
"""

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
import traci

from baselines import ACTUATED_PROGRAM_ID
from evaluate import DQN_GREEN, LOADS, MAX_STEPS, SEEDS, WORK, make_env
from tlcs.agent import Agent
from tlcs.constants import (
    ACTION_TO_TL_PHASE,
    CELLS_PER_LANE_GROUP,
    TRAFFIC_LIGHT_ID,
    TRAINING_SETTINGS_FILE,
)
from tlcs.settings import load_training_settings

# Lane groups served by each green phase (see LANE_ID_TO_GROUP in tlcs.constants).
SERVED_GROUPS = {0: (2, 6), 1: (3, 7), 2: (0, 4), 3: (1, 5)}  # NS, NSL, EW, EWL
NEAR_CELLS = 7  # cells 0-6 cover the last 100 m before the stop line
LEFT_PHASES = (1, 3)


def served_lanes_empty(state: np.ndarray, phase: int) -> bool:
    return all(
        state[g * CELLS_PER_LANE_GROUP : g * CELLS_PER_LANE_GROUP + NEAR_CELLS].sum() == 0
        for g in SERVED_GROUPS[phase]
    )


def summarise(
    controller: str, load: int, seed: int, periods: list[tuple[int, int, bool]], changes: int
) -> dict:
    """periods: (phase, green seconds, served lanes empty at commitment) per green period."""
    green = np.zeros(4)
    for phase, secs, _ in periods:
        green[phase] += secs
    through = [s for p, s, _ in periods if p not in LEFT_PHASES]
    left = [s for p, s, _ in periods if p in LEFT_PHASES]
    return {
        "controller": controller,
        "load": load,
        "seed": seed,
        **{f"green_share_{n}": green[i] / green.sum() for i, n in enumerate(("NS", "NSL", "EW", "EWL"))},
        "mean_green_through_s": float(np.mean(through)) if through else 0.0,
        "mean_green_left_s": float(np.mean(left)) if left else 0.0,
        "empty_start_share": float(np.mean([e for _, _, e in periods])),
        "phase_changes_per_h": changes * 3600 / MAX_STEPS,
    }


def run_cyclic_or_agent(
    controller: str, greens: tuple[int, int, int, int], load: int, seed: int, agent: Agent | None
) -> tuple[dict, list[float]]:
    env = make_env(load, greens[0])
    env.generate_routefile(seed=seed)
    env.activate()
    periods: list[list] = []
    decision_times: list[float] = []
    changes = 0
    prev = None
    cycle_pos = 0
    while not env.is_over():
        state = env.get_state()
        if agent is not None:
            t0 = time.perf_counter()
            action = agent.choose_action(state)
            decision_times.append(time.perf_counter() - t0)
        else:
            action = cycle_pos % 4
            cycle_pos += 1
            env.green_duration = greens[action]
        if action != prev:
            if prev is not None:
                changes += 1
            periods.append([action, 0, served_lanes_empty(state, action)])
        prev = action
        needs_yellow = traci.trafficlight.getPhase(TRAFFIC_LIGHT_ID) != ACTION_TO_TL_PHASE[action]
        stats = env.execute(action)
        yellow = env.yellow_duration if needs_yellow else 0
        periods[-1][1] += max(0, len(stats) - yellow)
    env.deactivate()
    return summarise(controller, load, seed, [tuple(p) for p in periods], changes), decision_times


def run_actuated(load: int, seed: int, program_file: Path) -> dict:
    env = make_env(load, DQN_GREEN)
    env.generate_routefile(seed=seed)
    traci.start([*env.build_sumo_cmd(), "--additional-files", str(program_file)])
    traci.trafficlight.setProgram(TRAFFIC_LIGHT_ID, ACTUATED_PROGRAM_ID)
    periods: list[list] = [[0, 0, served_lanes_empty(env.get_state(), 0)]]
    changes = 0
    prev_phase = traci.trafficlight.getPhase(TRAFFIC_LIGHT_ID)
    committed_empty = None
    for _ in range(MAX_STEPS):
        traci.simulationStep()
        phase = traci.trafficlight.getPhase(TRAFFIC_LIGHT_ID)
        if phase != prev_phase:
            if phase % 2 == 1:  # entered yellow: the controller has committed to the next phase
                changes += 1
                next_green = ((phase + 1) % 8) // 2
                committed_empty = served_lanes_empty(env.get_state(), next_green)
            else:  # a new green phase starts
                periods.append([phase // 2, 0, committed_empty])
        if phase % 2 == 0:
            periods[-1][1] += 1
        prev_phase = phase
    traci.close()
    return summarise("Actuated", load, seed, [tuple(p) for p in periods], changes)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-path", type=Path, default=Path("model/run-01"))
    parser.add_argument("--out", type=Path, default=Path("paper/results/policy_analysis.csv"))
    args = parser.parse_args()

    agent = Agent(
        settings=load_training_settings(args.model_path / TRAINING_SETTINGS_FILE),
        epsilon=0,
        model_path=args.model_path,
    )
    info = json.loads(args.out.with_name("baselines.json").read_text(encoding="utf-8"))
    actuated_file = WORK / "actuated.add.xml"  # written by paper/evaluate.py

    rows = []
    all_times: list[float] = []
    for load in LOADS:
        webster = tuple(info["webster"][str(load)]["greens_s"])
        for seed in SEEDS:
            row, times = run_cyclic_or_agent("DQN", (DQN_GREEN,) * 4, load, seed, agent)
            all_times += times
            rows.append(row)
            rows.append(run_cyclic_or_agent("FT-10", (10,) * 4, load, seed, None)[0])
            rows.append(run_cyclic_or_agent("Webster", webster, load, seed, None)[0])
            rows.append(run_actuated(load, seed, actuated_file))
            print(f"load={load} seed={seed} done", flush=True)

    with args.out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    ms = np.array(all_times) * 1000
    timing = {"decisions": len(ms), "mean_ms": float(ms.mean()), "p95_ms": float(np.percentile(ms, 95))}
    args.out.with_name("dqn_timing.json").write_text(json.dumps(timing, indent=2), encoding="utf-8")
    print(json.dumps(timing, indent=2))


if __name__ == "__main__":
    main()
