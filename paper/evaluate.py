"""Evaluate the trained DQN agent against fixed-time, Webster and actuated controllers.

Run from the project root, after training has finished (the route file is shared,
so this must not run while `tlcs train` is running):

    .venv\\Scripts\\python.exe paper\\evaluate.py --model-path model\\run-01

Writes paper/results/results.csv (one row per controller x load x seed),
paper/results/queue_traces.csv and paper/results/baselines.json (the Webster plans,
the measured saturation flow and the actuated settings).
"""

import argparse
import csv
import json
import time
from pathlib import Path

import traci

from baselines import (
    ACTUATED_PROGRAM_ID,
    measure_saturation_flow,
    webster_plan,
    write_actuated_program,
)
from tlcs.agent import Agent
from tlcs.constants import TRAFFIC_LIGHT_ID, TRAINING_SETTINGS_FILE
from tlcs.env import Environment
from tlcs.settings import load_training_settings

SUMOCFG = Path("intersection/sumo_config.sumocfg")
WORK = Path("paper/results/work")
MAX_STEPS = 5400
YELLOW = 4
TURN_CHANCE = 0.25
DQN_GREEN = 10
FIXED_GREENS = (10, 20, 30)
SEEDS = tuple(range(10000, 10005))  # training used seeds 0..99, so these are unseen
LOADS = (600, 1000, 1500)

# Actuated baseline: best setting found by paper/tune_actuated.py on training seeds 0-4
# (min green 2-8 s x max gap 2-5 s; see paper/tune_actuated.log).
ACTUATED_MIN_GREEN = 2
ACTUATED_MAX_GAP = 3.0
ACTUATED_MAX_GREEN_THROUGH = 60
ACTUATED_MAX_GREEN_LEFT = 30


def make_env(n_cars: int, green: int) -> Environment:
    return Environment(
        n_cars_generated=n_cars,
        max_steps=MAX_STEPS,
        yellow_duration=YELLOW,
        green_duration=green,
        turn_chance=TURN_CHANCE,
        sumocfg_file=SUMOCFG,
        gui=False,
    )


def result_row(
    controller: str, n_cars: int, seed: int, queues: list[int], not_arrived: int, changes: int
) -> dict:
    total_delay = sum(queues)
    return {
        "controller": controller,
        "load": n_cars,
        "seed": seed,
        "total_delay_s": total_delay,
        "avg_queue": total_delay / MAX_STEPS,
        "max_queue": max(queues),
        "mean_halt_per_vehicle_s": total_delay / n_cars,
        "arrived": n_cars - not_arrived,
        "phase_changes": changes,
        "_queues": queues,
    }


def run(
    controller: str,
    greens: tuple[int, int, int, int],
    n_cars: int,
    seed: int,
    agent: Agent | None,
) -> dict:
    """Run one episode with the DQN agent or a cyclic fixed-time plan.

    Args:
        greens: Green time of each phase (NS, NSL, EW, EWL). The agent uses greens[0] for
            every phase; a fixed-time plan cycles through the phases with these greens.
    """
    env = make_env(n_cars, greens[0])
    env.generate_routefile(seed=seed)
    env.activate()

    queues: list[int] = []
    phase_changes = 0
    prev_action = None
    cycle_pos = 0
    while not env.is_over():
        if agent is not None:
            action = agent.choose_action(env.get_state())
        else:
            action = cycle_pos % 4  # NS -> NSL -> EW -> EWL
            cycle_pos += 1
            env.green_duration = greens[action]
        if prev_action is not None and action != prev_action:
            phase_changes += 1
        prev_action = action
        queues.extend(s.queue_length for s in env.execute(action))

    not_arrived = traci.simulation.getMinExpectedNumber()
    env.deactivate()
    return result_row(controller, n_cars, seed, queues, not_arrived, phase_changes)


def run_actuated(n_cars: int, seed: int, program_file: Path, controller: str = "Actuated") -> dict:
    """Run one episode with SUMO's gap-based actuated controller."""
    env = make_env(n_cars, DQN_GREEN)  # green time is not used: SUMO controls the light
    env.generate_routefile(seed=seed)
    traci.start([*env.build_sumo_cmd(), "--additional-files", str(program_file)])
    traci.trafficlight.setProgram(TRAFFIC_LIGHT_ID, ACTUATED_PROGRAM_ID)

    queues: list[int] = []
    phase_changes = 0
    prev_phase = traci.trafficlight.getPhase(TRAFFIC_LIGHT_ID)
    for _ in range(MAX_STEPS):
        traci.simulationStep()
        queues.append(env.get_queue_length())
        phase = traci.trafficlight.getPhase(TRAFFIC_LIGHT_ID)
        if phase != prev_phase and phase % 2 == 1:  # entered a yellow phase
            phase_changes += 1
        prev_phase = phase

    not_arrived = traci.simulation.getMinExpectedNumber()
    traci.close()
    return result_row(controller, n_cars, seed, queues, not_arrived, phase_changes)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-path", type=Path, default=Path("model/run-01"))
    parser.add_argument("--out", type=Path, default=Path("paper/results/results.csv"))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    agent = Agent(
        settings=load_training_settings(args.model_path / TRAINING_SETTINGS_FILE),
        epsilon=0,
        model_path=args.model_path,
    )

    saturation = measure_saturation_flow(WORK)
    plans = {
        load: webster_plan(
            load, saturation["saturation_flow_veh_h_lane"], saturation["startup_lost_time_s"]
        )
        for load in LOADS
    }
    actuated_file = WORK / "actuated.add.xml"
    write_actuated_program(
        actuated_file,
        ACTUATED_MIN_GREEN,
        ACTUATED_MAX_GREEN_THROUGH,
        ACTUATED_MAX_GREEN_LEFT,
        ACTUATED_MAX_GAP,
    )
    info = {
        "saturation": saturation,
        "webster": {str(load): plan for load, plan in plans.items()},
        "actuated": {
            "min_green_s": ACTUATED_MIN_GREEN,
            "max_gap_s": ACTUATED_MAX_GAP,
            "max_green_through_s": ACTUATED_MAX_GREEN_THROUGH,
            "max_green_left_s": ACTUATED_MAX_GREEN_LEFT,
        },
    }
    args.out.with_name("baselines.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2), flush=True)

    rows = []
    traces: dict[str, list[int]] = {}
    t0 = time.time()
    for load in LOADS:
        jobs = [("DQN", lambda s, ld=load: run("DQN", (DQN_GREEN,) * 4, ld, s, agent))]
        jobs += [
            (f"FT-{g}", lambda s, ld=load, g=g: run(f"FT-{g}", (g,) * 4, ld, s, None))
            for g in FIXED_GREENS
        ]
        greens = tuple(plans[load]["greens_s"])
        jobs.append(("Webster", lambda s, ld=load, gr=greens: run("Webster", gr, ld, s, None)))
        jobs.append(("Actuated", lambda s, ld=load: run_actuated(ld, s, actuated_file)))

        for seed in SEEDS:
            for name, job in jobs:
                row = job(seed)
                queues = row.pop("_queues")
                if load == 1000 and seed == SEEDS[0]:
                    traces[name] = queues
                rows.append(row)
                print(
                    f"[{time.time() - t0:6.0f}s] {name:8s} load={load} seed={seed} "
                    f"delay={row['total_delay_s']} avgQ={row['avg_queue']:.2f} "
                    f"arrived={row['arrived']}",
                    flush=True,
                )
                with args.out.open("w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=list(rows[0]))
                    w.writeheader()
                    w.writerows(rows)

    trace_file = args.out.with_name("queue_traces.csv")
    with trace_file.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        names = list(traces)
        w.writerow(["step", *names])
        for i in range(MAX_STEPS):
            w.writerow([i + 1, *(traces[n][i] if i < len(traces[n]) else "" for n in names)])


if __name__ == "__main__":
    main()
