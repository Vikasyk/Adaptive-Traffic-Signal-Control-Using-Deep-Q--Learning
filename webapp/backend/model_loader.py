"""Load the existing trained DQN (read-only) using the repository's own Agent/Model classes."""

import hashlib
import threading
import time
from functools import lru_cache

import numpy as np
import torch
from torch import nn

from tlcs.agent import Agent
from tlcs.constants import NUM_ACTIONS, STATE_SIZE
from tlcs.settings import load_training_settings

from .config import MODEL_DIR, MODEL_FILE, TRAINING_SETTINGS

_lock = threading.Lock()
_agent: Agent | None = None


def model_sha256() -> str | None:
    if not MODEL_FILE.exists():
        return None
    return hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest()


def get_agent() -> Agent:
    """Load the trained agent once, exactly as `tlcs test` does (epsilon=0, CPU)."""
    global _agent  # noqa: PLW0603
    with _lock:
        if _agent is None:
            if not MODEL_FILE.exists():
                msg = f"Trained model not found at {MODEL_FILE}"
                raise FileNotFoundError(msg)
            settings = load_training_settings(TRAINING_SETTINGS)
            agent = Agent(settings=settings, epsilon=0, model_path=MODEL_DIR)
            agent.model.model.eval()
            for p in agent.model.model.parameters():
                p.requires_grad_(False)
            _agent = agent
        return _agent


def predict_q(state: np.ndarray) -> tuple[list[float], int, float]:
    """Forward pass through the trained network.

    Returns (q_values, greedy_action, inference_ms). `Model.predict_one` already runs in
    eval mode under `torch.no_grad()`; the greedy argmax equals `Agent.choose_action`
    with epsilon=0 (the evaluation policy used by `tlcs test` and paper/evaluate.py).
    """
    agent = get_agent()
    t0 = time.perf_counter()
    q = agent.model.predict_one(state)[0]
    ms = (time.perf_counter() - t0) * 1000
    return [float(v) for v in q], int(np.argmax(q)), ms


@lru_cache(maxsize=1)
def architecture() -> dict:
    agent = get_agent()
    net: nn.Module = agent.model.model
    layers = []
    for idx, layer in enumerate(net.net):
        if isinstance(layer, nn.Linear):
            layers.append(
                {
                    "index": idx,
                    "type": "Linear",
                    "in_features": layer.in_features,
                    "out_features": layer.out_features,
                    "parameters": sum(p.numel() for p in layer.parameters()),
                }
            )
        else:
            layers.append({"index": idx, "type": layer.__class__.__name__})
    linear = [lyr for lyr in layers if lyr["type"] == "Linear"]
    settings = load_training_settings(TRAINING_SETTINGS)
    return {
        "checkpoint": str(MODEL_FILE),
        "checkpoint_sha256": model_sha256(),
        "checkpoint_bytes": MODEL_FILE.stat().st_size,
        "module_class": f"{net.__class__.__module__}.{net.__class__.__name__}",
        "layers": layers,
        "input_dim": linear[0]["in_features"],
        "output_dim": linear[-1]["out_features"],
        "hidden_layers": len(linear) - 1,
        "hidden_width": linear[0]["out_features"],
        "hidden_activation": "ReLU",
        "output_activation": "None (linear Q-values)",
        "total_parameters": sum(p.numel() for p in net.parameters()),
        "expected_state_size": STATE_SIZE,
        "expected_actions": NUM_ACTIONS,
        "loss_function": type(agent.model.loss_fn).__name__,
        "optimizer": type(agent.model.optimizer).__name__,
        "settings": settings.model_dump(mode="json"),
        "torch_version": torch.__version__,
        "device": "cpu",
    }
