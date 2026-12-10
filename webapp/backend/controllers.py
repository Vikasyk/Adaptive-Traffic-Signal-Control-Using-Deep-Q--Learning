"""Signal controllers.

Both controllers return an *action* index (0=NS, 1=NS-left, 2=EW, 3=EW-left) that is applied
through the repository's own phase mapping (`ACTION_TO_TL_PHASE`) with a yellow transition
whenever the phase changes, exactly like `tlcs.env.Environment.execute`.
"""

from dataclasses import dataclass, field

import numpy as np

from .model_loader import predict_q


@dataclass
class Decision:
    action: int
    q_values: list[float] | None = None
    inference_ms: float | None = None


class FixedTimeController:
    """Cycles NS -> NS-left -> EW -> EW-left regardless of traffic.

    Same policy as the fixed-time baseline in paper/evaluate.py (`action = cycle_pos % 4`).
    The green duration is set on the simulation instance (10, 20 or 30 s).
    """

    kind = "fixed_time"

    def __init__(self) -> None:
        self.cycle_pos = 0

    def decide(self, _state: np.ndarray | None) -> Decision:
        action = self.cycle_pos % 4
        self.cycle_pos += 1
        return Decision(action=action)

    @property
    def needs_state(self) -> bool:
        return False


@dataclass
class AnnController:
    """Greedy policy of the existing trained DQN (epsilon = 0, no exploration)."""

    kind: str = "ann"
    decisions: int = field(default=0)

    def decide(self, state: np.ndarray | None) -> Decision:
        q, action, ms = predict_q(state)
        self.decisions += 1
        return Decision(action=action, q_values=q, inference_ms=ms)

    @property
    def needs_state(self) -> bool:
        return True
