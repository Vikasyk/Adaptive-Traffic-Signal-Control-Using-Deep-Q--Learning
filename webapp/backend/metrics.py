"""Live metric bookkeeping and improvement calculations.

Definitions follow paper/evaluate.py:
  * queue length q_t = halted vehicles on the four incoming edges (Environment.get_queue_length)
  * total stopped time = sum_t q_t  (vehicle-seconds; evaluate.py's `total_delay_s`)
  * average queue = total stopped time / elapsed steps
  * mean halt per vehicle (paper definition) = total stopped time / vehicles generated
The live view additionally reports stopped time per *departed* vehicle, because not all
generated vehicles have entered the network mid-run.
"""

from dataclasses import dataclass, field


@dataclass
class MetricsTracker:
    n_generated: int
    step: int = 0
    queue_now: int = 0
    total_stopped: int = 0
    max_queue: int = 0
    departed: int = 0
    arrived: int = 0
    travel_time_sum: float = 0.0
    vehicles_now: int = 0
    phase_changes: int = 0
    queue_by_edge: dict[str, int] = field(default_factory=dict)
    depart_time: dict[str, int] = field(default_factory=dict)

    def on_step(self, step: int, queue: int, departed_ids, arrived_ids, vehicles_now: int) -> None:
        self.step = step
        self.queue_now = queue
        self.total_stopped += queue
        self.max_queue = max(self.max_queue, queue)
        self.vehicles_now = vehicles_now
        for vid in departed_ids:
            self.depart_time[vid] = step
        self.departed += len(departed_ids)
        for vid in arrived_ids:
            t0 = self.depart_time.pop(vid, None)
            if t0 is not None:
                self.travel_time_sum += step - t0
            self.arrived += 1

    def snapshot(self) -> dict:
        s = self.step
        return {
            "step": s,
            "vehicles_in_sim": self.vehicles_now,
            "waiting_vehicles": self.queue_now,
            "queue_by_edge": self.queue_by_edge,
            "avg_queue": self.total_stopped / s if s else None,
            "max_queue": self.max_queue if s else None,
            "total_stopped_time": self.total_stopped,
            "avg_stopped_per_departed": self.total_stopped / self.departed
            if self.departed
            else None,
            "mean_halt_per_generated": self.total_stopped / self.n_generated,
            "departed": self.departed,
            "completed": self.arrived,
            "unfinished": self.departed - self.arrived,
            "not_yet_departed": self.n_generated - self.departed,
            "avg_travel_time": self.travel_time_sum / self.arrived if self.arrived else None,
            "phase_changes": self.phase_changes,
        }


def reduction_pct(traditional: float | None, ann: float | None) -> float | None:
    """(traditional - ann) / traditional * 100 for lower-is-better metrics. None if undefined."""
    if traditional is None or ann is None or traditional == 0:
        return None
    return (traditional - ann) / traditional * 100


def increase_pct(traditional: float | None, ann: float | None) -> float | None:
    """(ann - traditional) / traditional * 100 for higher-is-better metrics. None if undefined."""
    if traditional is None or ann is None or traditional == 0:
        return None
    return (ann - traditional) / traditional * 100


COMPARISON_METRICS = [
    # key, label, unit, better
    ("avg_queue", "Average queue length", "veh", "lower"),
    ("max_queue", "Maximum queue length", "veh", "lower"),
    ("total_stopped_time", "Total stopped time", "veh·s", "lower"),
    ("mean_halt_per_generated", "Stopped time per vehicle (paper definition)", "s", "lower"),
    ("avg_stopped_per_departed", "Stopped time per departed vehicle", "s", "lower"),
    ("avg_travel_time", "Average travel time (completed trips)", "s", "lower"),
    ("completed", "Completed journeys", "veh", "higher"),
    ("phase_changes", "Phase changes", "count", "info"),
]


def compare(ft: dict, ann: dict) -> list[dict]:
    rows = []
    for key, label, unit, better in COMPARISON_METRICS:
        a, b = ft.get(key), ann.get(key)
        if better == "lower":
            imp = reduction_pct(a, b)
        elif better == "higher":
            imp = increase_pct(a, b)
        else:
            imp = None
        rows.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "better": better,
                "traditional": a,
                "ann": b,
                "improvement_pct": imp,
            }
        )
    return rows
