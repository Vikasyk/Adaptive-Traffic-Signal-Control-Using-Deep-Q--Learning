"""Stronger baselines for the paper: a Webster fixed-time plan and SUMO's actuated controller.

Used by paper/evaluate.py and paper/tune_actuated.py. Run everything from the project root.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import traci
from sumolib import checkBinary

from tlcs.constants import (
    PHASE_EW_GREEN,
    PHASE_EWL_GREEN,
    PHASE_NS_GREEN,
    PHASE_NSL_GREEN,
    ROUTES_FILE_HEADER,
    TRAFFIC_LIGHT_ID,
)

NET_FILE = Path("intersection/environment.net.xml")
ACTUATED_PROGRAM_ID = "actuated"
YELLOW = 4
MAX_STEPS = 5400
TURN_CHANCE = 0.25

# Expected share of all generated vehicles per arm, from tlcs.generator: a vehicle goes straight
# with probability 0.75 (4 straight routes) and turns with probability 0.25 (8 turn routes, half
# of them left turns). Through and right-turning vehicles share the three right-hand lanes; left
# turners use the single left-turn lane.
THROUGH_RIGHT_SHARE_PER_ARM = (1 - TURN_CHANCE) / 4 + TURN_CHANCE / 8
LEFT_SHARE_PER_ARM = TURN_CHANCE / 8
THROUGH_LANES = 3

# Part of the yellow interval that vehicles still use to cross (HCM default extension of
# effective green), so the clearance lost time per phase is YELLOW - END_GAIN.
END_GAIN = 2.0
N_PHASES = 4


def measure_saturation_flow(
    work_dir: Path, red_s: int = 300, n_cars: int = 240, skip_s: int = 10, window_s: int = 30
) -> dict:
    """Measure the saturation flow and start-up lost time of the through lanes in this network.

    A queue of through vehicles builds up on the three through lanes of the north arm during a
    long red. The light then turns green and the discharge rate over `window_s` seconds, after
    skipping the first `skip_s` seconds of start-up, gives the saturation flow per lane. With the
    slow acceleration of the vehicle type (1 m/s^2) the discharge rate keeps rising for about a
    minute, so the default window (seconds 10-40 of green) is chosen to match the short greens
    of the plans compared here.

    Returns:
        Dict with the saturation flow (veh/h per lane), the start-up lost time (s) and the
        number of vehicles still queued at the end of the measurement.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    routes = work_dir / "saturation.rou.xml"
    rows = [ROUTES_FILE_HEADER]
    for i in range(n_cars):
        depart = i * red_s / n_cars
        rows.append(
            f'    <vehicle id="q{i}" type="standard_car" route="N_S" depart="{depart:.2f}" '
            f'departLane="{i % THROUGH_LANES}" departSpeed="10" />'
        )
    rows.append("</routes>")
    routes.write_text("\n".join(rows), encoding="utf-8")

    traci.start(
        [
            checkBinary("sumo"),
            "-n",
            str(NET_FILE),
            "-r",
            str(routes),
            "--no-step-log",
            "true",
            "--time-to-teleport",
            "-1",
        ]
    )
    try:
        traci.trafficlight.setPhase(TRAFFIC_LIGHT_ID, PHASE_EW_GREEN)  # north arm is red
        traci.trafficlight.setPhaseDuration(TRAFFIC_LIGHT_ID, 10_000)
        for _ in range(red_s):
            traci.simulationStep()

        traci.trafficlight.setPhase(TRAFFIC_LIGHT_ID, PHASE_NS_GREEN)
        traci.trafficlight.setPhaseDuration(TRAFFIC_LIGHT_ID, 10_000)
        on_edge = set(traci.edge.getLastStepVehicleIDs("N2TL"))
        discharged = []
        for _ in range(skip_s + window_s):
            traci.simulationStep()
            now = set(traci.edge.getLastStepVehicleIDs("N2TL"))
            discharged.append(len(on_edge - now))
            on_edge = now
        still_queued = traci.edge.getLastStepHaltingNumber("N2TL")
    finally:
        traci.close()

    rate_per_s = sum(discharged[skip_s:]) / window_s  # all three lanes
    total_s = skip_s + window_s
    return {
        "saturation_flow_veh_h_lane": rate_per_s * 3600 / THROUGH_LANES,
        "startup_lost_time_s": total_s - sum(discharged) / rate_per_s,
        "still_queued": still_queued,
    }


def peak_flow(n_cars: int, seeds: range = range(100), window_s: int = 900) -> float:
    """Mean peak 15-minute flow rate (veh/h, all arms) produced by the route generator.

    Mirrors the departure-time code in tlcs.generator.generate_routefile. The default seeds are
    the training seeds, which are disjoint from the test seeds.
    """
    rates = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        timings = np.sort(rng.weibull(2.0, size=n_cars))
        departs = np.rint(np.interp(timings, (timings.min(), timings.max()), (0, MAX_STEPS)))
        counts = np.searchsorted(departs, np.arange(0, MAX_STEPS) + window_s, side="left") - (
            np.searchsorted(departs, np.arange(0, MAX_STEPS), side="left")
        )
        rates.append(counts.max() * 3600 / window_s)
    return float(np.mean(rates))


def webster_plan(n_cars: int, saturation_flow: float, startup_lost_time: float) -> dict:
    """Webster's optimal cycle and green splits for the peak flow at a given demand level.

    Lost time per phase is the start-up lost time plus the unused part of the yellow interval.
    Webster's formula gives effective greens; the displayed green of each phase is its
    effective green plus its lost time, minus the yellow interval.

    Returns:
        Dict with the design flow, the critical flow ratios, the lost time, the cycle length
        and the displayed green time (whole seconds) of each phase in the order NS, NSL, EW, EWL.
    """
    q = peak_flow(n_cars)
    y_through = q * THROUGH_RIGHT_SHARE_PER_ARM / THROUGH_LANES / saturation_flow
    y_left = q * LEFT_SHARE_PER_ARM / saturation_flow
    ys = [y_through, y_left, y_through, y_left]  # NS and SN (or EW and WE) are symmetric
    y_total = sum(ys)

    lost_per_phase = startup_lost_time + YELLOW - END_GAIN
    lost_per_cycle = N_PHASES * lost_per_phase
    cycle = (1.5 * lost_per_cycle + 5) / (1 - y_total)
    effective_green = cycle - lost_per_cycle
    greens = [
        max(1, round(effective_green * y / y_total + lost_per_phase - YELLOW)) for y in ys
    ]
    return {
        "peak_flow_veh_h": q,
        "y_through": y_through,
        "y_left": y_left,
        "Y": y_total,
        "lost_time_per_cycle_s": lost_per_cycle,
        "cycle_s": cycle,
        "greens_s": greens,
    }


def write_actuated_program(
    path: Path, min_green: int, max_green_through: int, max_green_left: int, max_gap: float
) -> None:
    """Write a SUMO additional file with a gap-based actuated program for the intersection.

    The phase sequence and signal states are copied from the static program in the network
    file. Detector placement and the other actuation parameters use SUMO's defaults.
    """
    root = ET.parse(NET_FILE).getroot()
    tl = root.find(f"tlLogic[@id='{TRAFFIC_LIGHT_ID}']")
    if tl is None:
        msg = f"Traffic light '{TRAFFIC_LIGHT_ID}' not found in {NET_FILE}"
        raise ValueError(msg)
    states = [phase.get("state") for phase in tl.findall("phase")]

    lines = [
        "<additional>",
        f'    <tlLogic id="{TRAFFIC_LIGHT_ID}" type="actuated" '
        f'programID="{ACTUATED_PROGRAM_ID}" offset="0">',
        f'        <param key="max-gap" value="{max_gap}"/>',
    ]
    for i, state in enumerate(states):
        if i in (PHASE_NS_GREEN, PHASE_EW_GREEN, PHASE_NSL_GREEN, PHASE_EWL_GREEN):
            left = i in (PHASE_NSL_GREEN, PHASE_EWL_GREEN)
            max_green = max_green_left if left else max_green_through
            lines.append(
                f'        <phase duration="{min_green}" minDur="{min_green}" '
                f'maxDur="{max_green}" state="{state}"/>'
            )
        else:
            lines.append(f'        <phase duration="{YELLOW}" state="{state}"/>')
    lines += ["    </tlLogic>", "</additional>"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
