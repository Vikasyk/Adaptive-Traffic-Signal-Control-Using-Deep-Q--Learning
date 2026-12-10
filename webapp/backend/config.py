"""Absolute paths and constants shared by the TrafficFlow AI backend.

All paths are resolved from the repository root so the backend works regardless of the
current working directory. Nothing here writes to the existing model or paper folders.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Existing project assets (read-only for the web app).
MODEL_DIR = ROOT / "model" / "run-01"
MODEL_FILE = MODEL_DIR / "trained_model.pt"
TRAINING_SETTINGS = MODEL_DIR / "training_settings.yaml"
TRAINING_LOG = ROOT / "model" / "run-01-train.log"
NET_FILE = ROOT / "intersection" / "environment.net.xml"
SUMOCFG_FILE = ROOT / "intersection" / "sumo_config.sumocfg"
PAPER_DIR = ROOT / "paper"
RESEARCH_RESULTS_CSV = PAPER_DIR / "results" / "results.csv"
RESEARCH_TRACES_CSV = PAPER_DIR / "results" / "queue_traces.csv"
PAPER_FIGURES = PAPER_DIR / "figures"

# New output location for live comparison runs (never inside model/ or paper/).
LIVE_RESULTS_DIR = ROOT / "webapp" / "results" / "live_experiments"

# Signal timings used by the trained agent and by paper/evaluate.py.
YELLOW_DURATION = 4
ANN_GREEN_DURATION = 10
TURN_CHANCE = 0.25
FIXED_GREEN_OPTIONS = (10, 20, 30)
DEFAULT_MAX_STEPS = 5400

TRAFFIC_LEVELS = {"low": 600, "medium": 1000, "heavy": 1500}

PHASE_NAMES = {
    0: "NS green",
    1: "NS yellow",
    2: "NS-left green",
    3: "NS-left yellow",
    4: "EW green",
    5: "EW yellow",
    6: "EW-left green",
    7: "EW-left yellow",
}
ACTION_NAMES = ["NS", "NS-left", "EW", "EW-left"]

# Metric history sampling interval (simulation seconds) for charts.
HISTORY_INTERVAL = 10
