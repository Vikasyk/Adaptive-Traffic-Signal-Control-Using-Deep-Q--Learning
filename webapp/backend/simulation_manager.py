"""Two synchronised, independent SUMO instances (fixed-time vs. trained ANN) on identical demand.

Design
------
* One route file per comparison, generated once with the repository's own generator
  (`tlcs.generator.generate_routefile`) into webapp/results/live_experiments/<id>/.
  Both SUMO processes load that same file, so departure times, IDs, routes and vehicle
  types are identical. The original intersection/episode_routes.rou.xml is never touched.
* Each instance is a `tlcs.env.Environment` subclass with its own labelled TraCI
  connection and its own output directory.
* Signal actions are applied with the same semantics as `Environment.execute`
  (yellow only when the phase changes, then green), but advanced one simulation second at
  a time so both instances can be stepped in lock-step and streamed live.
  The state, queue and reward functions are the repository's own methods.
* All TraCI calls happen on a single worker thread; the FastAPI event loop only reads the
  latest snapshot, so the web server never blocks on SUMO.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path

import traci
import traci.constants as tc

import tlcs.generator as tlcs_generator
from tlcs.constants import ACTION_TO_TL_PHASE, INCOMING_EDGES, TL_GREEN_TO_YELLOW, TRAFFIC_LIGHT_ID
from tlcs.env import Environment

from .config import (
    ACTION_NAMES,
    ANN_GREEN_DURATION,
    HISTORY_INTERVAL,
    LIVE_RESULTS_DIR,
    NET_FILE,
    PHASE_NAMES,
    SUMOCFG_FILE,
    TURN_CHANCE,
    YELLOW_DURATION,
)
from .controllers import AnnController, FixedTimeController
from .metrics import MetricsTracker, compare

log = logging.getLogger("trafficflow.sim")

_route_lock = threading.Lock()
VEHICLE_VARS = [tc.VAR_POSITION, tc.VAR_ANGLE, tc.VAR_SPEED, tc.VAR_LANE_ID, tc.VAR_ROUTE_ID]
HALT_SPEED = 0.1  # SUMO's halting threshold (m/s), same as getLastStepHaltingNumber


def generate_routes(path: Path, seed: int, n_cars: int, max_steps: int) -> str:
    """Run the repository's route generator, redirected to `path`. Returns the file's sha256."""
    with _route_lock:
        original = tlcs_generator.ROUTES_FILE
        tlcs_generator.ROUTES_FILE = path
        try:
            tlcs_generator.generate_routefile(
                seed=seed, n_cars_generated=n_cars, max_steps=max_steps, turn_chance=TURN_CHANCE
            )
        finally:
            tlcs_generator.ROUTES_FILE = original
    return hashlib.sha256(path.read_bytes()).hexdigest()


class LiveEnvironment(Environment):
    """Repository Environment bound to a labelled TraCI connection and a private route file."""

    def __init__(self, label: str, routes_file: Path, out_dir: Path, **kwargs) -> None:
        super().__init__(**kwargs)
        self.label = label
        self.routes_file = routes_file
        self.out_dir = out_dir

    def build_sumo_cmd(self) -> list[str]:
        cmd = super().build_sumo_cmd()  # binary + --no-step-log + --waiting-time-memory
        binary, rest = cmd[0], cmd[3:]  # drop "-c sumo_config.sumocfg"
        # Same options as intersection/sumo_config.sumocfg, but with this run's route file.
        return [
            binary,
            "-n", str(NET_FILE),
            "-r", str(self.routes_file),
            "--begin", "0",
            "--time-to-teleport", "-1",
            *rest,
            "--tripinfo-output", str(self.out_dir / "tripinfo.xml"),
            "--duration-log.disable", "true",
            "--no-warnings", "true",
        ]  # fmt: skip

    def activate(self) -> None:
        traci.start(self.build_sumo_cmd(), label=self.label)

    def use(self) -> None:
        traci.switch(self.label)

    def deactivate(self) -> None:
        try:
            traci.switch(self.label)
            traci.close()
        except traci.exceptions.TraCIException:
            pass
        except Exception:  # noqa: BLE001 - connection may already be gone
            log.debug("connection %s already closed", self.label)


class SimulationInstance:
    """One controller driving one SUMO process, advanced one simulation second at a time."""

    def __init__(  # noqa: PLR0913
        self,
        name: str,
        label: str,
        controller: FixedTimeController | AnnController,
        green: int,
        routes_file: Path,
        out_dir: Path,
        n_cars: int,
        max_steps: int,
    ) -> None:
        self.name = name
        self.controller = controller
        self.green = green
        out_dir.mkdir(parents=True, exist_ok=True)
        self.env = LiveEnvironment(
            label=label,
            routes_file=routes_file,
            out_dir=out_dir,
            n_cars_generated=n_cars,
            max_steps=max_steps,
            yellow_duration=YELLOW_DURATION,
            green_duration=green,
            turn_chance=TURN_CHANCE,
            sumocfg_file=SUMOCFG_FILE,
            gui=False,
        )
        self.metrics = MetricsTracker(n_generated=n_cars)
        self.segments: deque[list] = deque()  # [phase_code, steps_remaining, started]
        self.current_phase = 0
        self.prev_action: int | None = None
        self.last_action: int | None = None
        self.action_open = False
        self.prev_total_wait = 0.0
        self.last_reward: float | None = None
        self.decisions: list[dict] = []
        self.last_decision: dict | None = None
        self.departed_ids: set[str] = set()
        self.active = False

    # --- lifecycle -------------------------------------------------------------------------
    def start(self) -> None:
        self.env.activate()
        self.active = True

    def close(self) -> None:
        if self.active:
            self.env.deactivate()
            self.active = False

    @property
    def done(self) -> bool:
        return self.env.is_over()

    # --- control ---------------------------------------------------------------------------
    def _finish_action(self) -> None:
        """Reward of the action just completed: W_{t-1} - W_t (episode.run_episode)."""
        current = self.env.get_cumulated_waiting_time()
        self.last_reward = self.prev_total_wait - current
        self.prev_total_wait = current
        self.action_open = False
        if self.decisions:
            self.decisions[-1]["reward"] = self.last_reward

    def _decide(self) -> None:
        state = self.env.get_state() if self.controller.needs_state else None
        decision = self.controller.decide(state)
        action = decision.action
        next_green = ACTION_TO_TL_PHASE[action]
        current = traci.trafficlight.getPhase(TRAFFIC_LIGHT_ID)
        if next_green != current:
            self.segments.append([TL_GREEN_TO_YELLOW[current], self.env.yellow_duration, False])
        self.segments.append([next_green, self.env.green_duration, False])
        if self.prev_action is not None and action != self.prev_action:
            self.metrics.phase_changes += 1
        record = {
            "index": len(self.decisions),
            "sim_time": self.env.step,
            "action": action,
            "action_name": ACTION_NAMES[action],
            "previous_action": self.prev_action,
            "previous_action_name": ACTION_NAMES[self.prev_action]
            if self.prev_action is not None
            else None,
            "phase_change": next_green != current,
            "q_values": decision.q_values,
            "inference_ms": decision.inference_ms,
            "previous_reward": self.last_reward,
            "reward": None,
        }
        if state is not None:
            record["state"] = [int(v) for v in state]
        self.decisions.append(record)
        self.last_decision = record
        self.prev_action = action
        self.action_open = True

    def advance(self) -> None:
        """Advance exactly one simulation step (1 s)."""
        self.env.use()
        if not self.segments:
            if self.action_open:
                self._finish_action()
            self._decide()
        seg = self.segments[0]
        if not seg[2]:
            traci.trafficlight.setPhase(TRAFFIC_LIGHT_ID, seg[0])
            self.current_phase = seg[0]
            seg[2] = True
        traci.simulationStep()
        self.env.step += 1
        seg[1] -= 1
        if seg[1] == 0:
            self.segments.popleft()

        departed = traci.simulation.getDepartedIDList()
        for vid in departed:
            traci.vehicle.subscribe(vid, VEHICLE_VARS)
        self.departed_ids.update(departed)
        arrived = traci.simulation.getArrivedIDList()
        queue = self.env.get_queue_length()
        self.metrics.on_step(
            self.env.step, queue, departed, arrived, traci.vehicle.getIDCount()
        )

    def finalize(self) -> None:
        if self.active:
            self.env.use()
            if self.action_open:
                self._finish_action()

    # --- snapshot --------------------------------------------------------------------------
    def snapshot(self, include_vehicles: bool) -> dict:
        self.env.use()
        self.metrics.queue_by_edge = {
            e: traci.edge.getLastStepHaltingNumber(e) for e in INCOMING_EDGES
        }
        data = {
            "name": self.name,
            "green_duration": self.green,
            "phase": self.current_phase,
            "phase_name": PHASE_NAMES.get(self.current_phase, str(self.current_phase)),
            "tl_state": traci.trafficlight.getRedYellowGreenState(TRAFFIC_LIGHT_ID),
            "metrics": self.metrics.snapshot(),
            "last_reward": self.last_reward,
            "decision_count": len(self.decisions),
        }
        if include_vehicles:
            vehicles = []
            for vid, v in traci.vehicle.getAllSubscriptionResults().items():
                x, y = v[tc.VAR_POSITION]
                speed = v[tc.VAR_SPEED]
                vehicles.append(
                    [
                        vid,
                        round(x, 2),
                        round(y, 2),
                        round(v[tc.VAR_ANGLE], 1),
                        round(speed, 2),
                        v[tc.VAR_LANE_ID],
                        v[tc.VAR_ROUTE_ID],
                        1 if speed < HALT_SPEED else 0,
                    ]
                )
            data["vehicles"] = vehicles
        return data


class SimulationManager:
    """Owns at most one comparison run and its worker thread."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.status = "idle"
        self.error: str | None = None
        self.sim_id: str | None = None
        self.params: dict | None = None
        self.run_dir: Path | None = None
        self.route_sha256: str | None = None
        self.instances: dict[str, SimulationInstance] = {}
        self.history: list[dict] = []
        self.latest: dict | None = None
        self.version = 0
        self.summary: dict | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._running = threading.Event()  # set = not paused
        self._speed: float | None = 5.0
        self._anchor: tuple[float, int] = (0.0, 0)
        self.vehicle_dims: dict = {}

    # --- public API ------------------------------------------------------------------------
    def start(self, params: dict) -> dict:
        self.reset()  # outside the lock: reset joins the worker, which may need the lock
        with self._lock:
            self.sim_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
            self.params = params
            self.run_dir = LIVE_RESULTS_DIR / self.sim_id
            self.run_dir.mkdir(parents=True, exist_ok=True)
            routes = self.run_dir / "routes.rou.xml"
            self.route_sha256 = generate_routes(
                routes, params["seed"], params["n_vehicles"], params["max_steps"]
            )
            self.instances = {
                "traditional": SimulationInstance(
                    name=f"Fixed-time {params['fixed_green']} s",
                    label=f"ft-{self.sim_id}",
                    controller=FixedTimeController(),
                    green=params["fixed_green"],
                    routes_file=routes,
                    out_dir=self.run_dir / "traditional",
                    n_cars=params["n_vehicles"],
                    max_steps=params["max_steps"],
                ),
                "ann": SimulationInstance(
                    name="Trained DQN (model/run-01)",
                    label=f"ann-{self.sim_id}",
                    controller=AnnController(),
                    green=ANN_GREEN_DURATION,
                    routes_file=routes,
                    out_dir=self.run_dir / "ann",
                    n_cars=params["n_vehicles"],
                    max_steps=params["max_steps"],
                ),
            }
            self.history = []
            self.summary = None
            self.error = None
            self._speed = params.get("speed")
            self._stop.clear()
            self._running.set()
            self.status = "starting"
            (self.run_dir / "params.json").write_text(
                json.dumps({**params, "route_sha256": self.route_sha256}, indent=2)
            )
            self._thread = threading.Thread(target=self._worker, name="sumo-worker", daemon=True)
            self._thread.start()
            return self.get_status()

    def pause(self) -> dict:
        with self._lock:
            if self.status == "running":
                self._running.clear()
                self.status = "paused"
                self._bump()
            return self.get_status()

    def resume(self) -> dict:
        with self._lock:
            if self.status == "paused":
                self.status = "running"
                self._reset_anchor()
                self._running.set()
                self._bump()
            return self.get_status()

    def set_speed(self, speed: float | None) -> dict:
        with self._lock:
            self._speed = speed
            if self.params is not None:
                self.params["speed"] = speed
            self._reset_anchor()
            self._bump()
            return self.get_status()

    def reset(self) -> dict:
        with self._lock:
            thread = self._thread
            self._stop.set()
            self._running.set()
        if thread is not None and thread.is_alive():
            thread.join(timeout=15)
        with self._lock:
            for inst in self.instances.values():
                inst.close()
            self._thread = None
            self.instances = {}
            self.status = "idle"
            self.latest = None
            self.history = []
            self.summary = None
            self.sim_id = None
            self.params = None
            self.error = None
            self._bump()
            return self.get_status()

    def shutdown(self) -> None:
        self.reset()

    def get_status(self) -> dict:
        t = self.instances["ann"].env.step if self.instances else 0
        return {
            "status": self.status,
            "sim_id": self.sim_id,
            "params": self.params,
            "sim_time": t,
            "max_steps": self.params["max_steps"] if self.params else None,
            "speed": self._speed,
            "route_sha256": self.route_sha256 if self.sim_id else None,
            "run_dir": str(self.run_dir) if self.sim_id and self.run_dir else None,
            "error": self.error,
        }

    # --- worker ----------------------------------------------------------------------------
    def _bump(self) -> None:
        self.version += 1

    def _reset_anchor(self) -> None:
        t = self.instances["ann"].env.step if self.instances else 0
        self._anchor = (time.perf_counter(), t)

    def _worker(self) -> None:  # noqa: C901, PLR0912, PLR0915
        insts = self.instances
        ft, ann = insts["traditional"], insts["ann"]
        max_steps = self.params["max_steps"]
        try:
            for inst in (ft, ann):
                inst.start()
            ann.env.use()
            self.vehicle_dims = {
                "length": traci.vehicletype.getLength("standard_car"),
                "width": traci.vehicletype.getWidth("standard_car"),
            }
            with self._lock:
                if self._stop.is_set():
                    return
                self.status = "running"
            self._reset_anchor()
            self._publish(include_vehicles=True)
            last_pub = time.perf_counter()
            window = {"traditional": 0, "ann": 0}
            step = 0
            while step < max_steps:
                if self._stop.is_set():
                    return
                if not self._running.is_set():
                    self._running.wait()
                    continue
                ft.advance()
                ann.advance()
                step += 1
                window["traditional"] += ft.metrics.queue_now
                window["ann"] += ann.metrics.queue_now
                if step % HISTORY_INTERVAL == 0 or step == max_steps:
                    n = HISTORY_INTERVAL if step % HISTORY_INTERVAL == 0 else step % HISTORY_INTERVAL
                    self._record_history(step, window, n)
                    window = {"traditional": 0, "ann": 0}

                speed = self._speed
                now = time.perf_counter()
                if speed is not None and speed <= 20 or now - last_pub >= 0.05:
                    self._publish(include_vehicles=True)
                    last_pub = now
                if speed is not None:
                    a_real, a_sim = self._anchor
                    target = a_real + (step - a_sim) / speed
                    delay = target - time.perf_counter()
                    if delay > 0:
                        self._stop.wait(delay)
                    elif delay < -1.0:
                        self._reset_anchor()  # fell behind: don't burst to catch up

            for inst in (ft, ann):
                inst.finalize()
            self._publish(include_vehicles=True)
            for inst in (ft, ann):
                inst.close()
            self._write_results()
            with self._lock:
                self.status = "finished"
                self._bump()
        except Exception as exc:  # noqa: BLE001
            log.exception("simulation failed")
            with self._lock:
                self.status = "error"
                self.error = f"{type(exc).__name__}: {exc}"
                self._bump()
        finally:
            for inst in (ft, ann):
                inst.close()

    def _record_history(self, step: int, window: dict, n: int) -> None:
        point = {"t": step}
        for key, inst in self.instances.items():
            m = inst.metrics
            point[f"{key}_queue"] = window[key] / n  # mean queue over the interval
            point[f"{key}_total_stopped"] = m.total_stopped
            point[f"{key}_avg_stopped"] = m.total_stopped / m.departed if m.departed else None
            point[f"{key}_completed"] = m.arrived
        self.history.append(point)

    def _publish(self, include_vehicles: bool) -> None:
        frame = {
            "sim_time": self.instances["ann"].env.step,
            "traditional": self.instances["traditional"].snapshot(include_vehicles),
            "ann": self.instances["ann"].snapshot(include_vehicles),
            "ann_decision": self.instances["ann"].last_decision,
        }
        self.latest = frame
        self._bump()

    # --- results ---------------------------------------------------------------------------
    def _write_results(self) -> None:
        ft = self.instances["traditional"].metrics.snapshot()
        ann = self.instances["ann"].metrics.snapshot()
        ft.pop("queue_by_edge", None)
        ann.pop("queue_by_edge", None)
        same_departures = (
            self.instances["traditional"].departed_ids == self.instances["ann"].departed_ids
        )
        self.summary = {
            "sim_id": self.sim_id,
            "params": self.params,
            "route_file": str(self.run_dir / "routes.rou.xml"),
            "route_sha256": self.route_sha256,
            "identical_departed_vehicle_ids": same_departures,
            "traditional": ft,
            "ann": ann,
            "comparison": compare(ft, ann),
            "ann_decisions": len(self.instances["ann"].decisions),
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        (self.run_dir / "summary.json").write_text(json.dumps(self.summary, indent=2))
        if self.history:
            with (self.run_dir / "timeseries.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(self.history[0]))
                w.writeheader()
                w.writerows(self.history)
        (self.run_dir / "ann_decisions.json").write_text(
            json.dumps(self.instances["ann"].decisions)
        )


manager = SimulationManager()
