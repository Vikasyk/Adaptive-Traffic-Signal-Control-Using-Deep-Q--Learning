"""Backend tests. Run from the repository root:

    .venv\\Scripts\\python.exe -m pytest webapp/backend/tests -v
"""

import csv
import hashlib
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import traci
from fastapi.testclient import TestClient

from webapp.backend import model_loader
from webapp.backend.config import MODEL_FILE, RESEARCH_RESULTS_CSV, ROOT
from webapp.backend.main import app
from webapp.backend.metrics import compare, increase_pct, reduction_pct
from webapp.backend.network_parser import parse_network
from webapp.backend.simulation_manager import generate_routes, manager

ORIGINAL_ROUTES = ROOT / "intersection" / "episode_routes.rou.xml"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture(scope="session", autouse=True)
def protected_files():
    """Fingerprint existing project files and assert they are unchanged after all tests."""
    files = [MODEL_FILE, RESEARCH_RESULTS_CSV, ORIGINAL_ROUTES]
    files += sorted((ROOT / "model" / "run-01").glob("*"))
    before = {f: sha(f) for f in files if f.is_file()}
    yield
    after = {f: sha(f) for f in before}
    assert before == after, "an existing project file was modified"


def wait_for(cond, timeout=60.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.1)
    return False


# --- model ------------------------------------------------------------------------------
def test_model_loads_and_outputs_four_q_values():
    arch = model_loader.architecture()
    assert arch["input_dim"] == 80
    assert arch["output_dim"] == 4
    assert arch["hidden_layers"] == 5
    assert arch["hidden_width"] == 400
    assert arch["total_parameters"] == 675604
    rng = np.random.default_rng(0)
    for _ in range(20):
        state = rng.integers(0, 2, 80).astype(float)
        q, action, ms = model_loader.predict_q(state)
        assert len(q) == 4
        assert action == int(np.argmax(q))
        # identical to the repository's own evaluation policy (epsilon=0)
        assert action == model_loader.get_agent().choose_action(state)
        assert ms >= 0


def test_weights_not_trainable():
    net = model_loader.get_agent().model.model
    assert not net.training
    assert all(not p.requires_grad for p in net.parameters())


# --- network / routes -------------------------------------------------------------------
def test_geometry_from_net_file():
    g = parse_network()
    assert len(g["lanes"]) == 32  # 8 edges x 4 lanes
    assert len(g["tl_links"]) == 20
    assert [lk["link_index"] for lk in g["tl_links"]] == list(range(20))
    assert all(len(s) == 20 for s in g["tl_phase_states"])


def test_route_generation_is_deterministic_and_private(tmp_path):
    before = sha(ORIGINAL_ROUTES) if ORIGINAL_ROUTES.is_file() else None
    h1 = generate_routes(tmp_path / "a.rou.xml", 123, 500, 5400)
    h2 = generate_routes(tmp_path / "b.rou.xml", 123, 500, 5400)
    h3 = generate_routes(tmp_path / "c.rou.xml", 124, 500, 5400)
    assert h1 == h2 != h3
    after = sha(ORIGINAL_ROUTES) if ORIGINAL_ROUTES.is_file() else None
    assert after == before
    n = len(ET.parse(tmp_path / "a.rou.xml").getroot().findall("vehicle"))
    assert n == 500


# --- metrics ----------------------------------------------------------------------------
def test_improvement_formulas():
    assert reduction_pct(20, 15) == pytest.approx(25)
    assert reduction_pct(10, 12) == pytest.approx(-20)  # worse ANN shown as negative
    assert reduction_pct(0, 5) is None
    assert reduction_pct(None, 5) is None
    assert increase_pct(100, 110) == pytest.approx(10)
    rows = {r["key"]: r for r in compare({"avg_queue": 4, "completed": 90}, {"avg_queue": 3})}
    assert rows["avg_queue"]["improvement_pct"] == pytest.approx(25)
    assert rows["completed"]["improvement_pct"] is None


# --- end-to-end equivalence with paper/evaluate.py ---------------------------------------
def research_row(controller: str, load: int, seed: int) -> dict:
    with RESEARCH_RESULTS_CSV.open() as f:
        for r in csv.DictReader(f):
            if (r["controller"], int(r["load"]), int(r["seed"])) == (controller, load, seed):
                return r
    raise KeyError((controller, load, seed))


@pytest.mark.parametrize(("load", "seed", "green"), [(1000, 10000, 10), (1500, 10002, 30)])
def test_live_run_reproduces_historical_evaluation(load, seed, green):
    manager.start(
        {"traffic_level": "custom", "n_vehicles": load, "seed": seed, "fixed_green": green,
         "max_steps": 5400, "speed": None}
    )  # fmt: skip
    assert wait_for(lambda: manager.status in ("finished", "error"), 300)
    assert manager.status == "finished", manager.error
    s = manager.summary
    run_dir = Path(s["route_file"]).parent

    assert s["identical_departed_vehicle_ids"]
    params = json.loads((run_dir / "params.json").read_text())
    assert params["route_sha256"] == sha(run_dir / "routes.rou.xml")

    for key, controller in (("ann", "DQN"), ("traditional", f"FT-{green}")):
        ref = research_row(controller, load, seed)
        live = s[key]
        assert live["total_stopped_time"] == int(ref["total_delay_s"])
        assert live["max_queue"] == int(ref["max_queue"])
        assert live["phase_changes"] == int(ref["phase_changes"])
        assert live["completed"] == int(ref["arrived"])
        assert live["avg_queue"] == pytest.approx(float(ref["avg_queue"]))
        assert live["mean_halt_per_generated"] == pytest.approx(
            float(ref["mean_halt_per_vehicle_s"])
        )
        # independent SUMO record: tripinfo written by this controller's own process
        trips = ET.parse(run_dir / key / "tripinfo.xml").getroot().findall("tripinfo")
        assert len(trips) == live["completed"]
        mean_dur = sum(float(t.get("duration")) for t in trips) / len(trips)
        assert live["avg_travel_time"] == pytest.approx(mean_dur)

    decisions = json.loads((run_dir / "ann_decisions.json").read_text())
    assert len(decisions) == s["ann_decisions"]
    for d in decisions:
        assert d["action"] == int(np.argmax(d["q_values"]))
        assert len(d["state"]) == 80
    # q-values recomputed from the logged state match the logged ones
    for d in decisions[::50]:
        q, a, _ = model_loader.predict_q(np.array(d["state"], dtype=float))
        assert a == d["action"]
        assert q == pytest.approx(d["q_values"], rel=1e-5)
    manager.reset()


# --- controls ---------------------------------------------------------------------------
def test_pause_resume_speed_reset():
    manager.start(
        {"traffic_level": "low", "n_vehicles": 600, "seed": 10001, "fixed_green": 20,
         "max_steps": 5400, "speed": 10}
    )  # fmt: skip
    assert wait_for(lambda: manager.status == "running" and manager.get_status()["sim_time"] > 5)
    labels = [i.env.label for i in manager.instances.values()]
    assert set(labels) <= set(traci.connection._connections)  # noqa: SLF001

    # speed 10x -> about 10 sim-seconds per real second
    t0, s0 = time.time(), manager.get_status()["sim_time"]
    time.sleep(2)
    rate = (manager.get_status()["sim_time"] - s0) / (time.time() - t0)
    assert 7 <= rate <= 12, rate

    manager.pause()
    time.sleep(0.3)
    paused_at = manager.get_status()["sim_time"]
    time.sleep(1.5)
    assert manager.get_status()["sim_time"] == paused_at  # no hidden steps while paused

    manager.resume()
    manager.set_speed(50)
    assert wait_for(lambda: manager.get_status()["sim_time"] > paused_at + 20, 10)

    frame = manager.latest
    for side in ("traditional", "ann"):
        assert len(frame[side]["tl_state"]) == 20
        for v in frame[side]["vehicles"]:
            assert -760 <= v[1] <= 760 and -760 <= v[2] <= 760

    manager.reset()
    assert manager.status == "idle"
    assert not set(labels) & set(traci.connection._connections)  # noqa: SLF001


# --- API --------------------------------------------------------------------------------
def test_api_endpoints_and_websocket():
    with TestClient(app) as client:
        h = client.get("/api/health").json()
        assert h["sumo_available"] and h["model_available"]
        assert client.get("/api/model/status").json()["loaded"]
        assert client.get("/api/model/architecture").json()["output_dim"] == 4
        tr = client.get("/api/model/training-results").json()
        assert tr["episodes"] == 100 and tr["loss_recorded"] is False
        assert len(client.get("/api/network/geometry").json()["lanes"]) == 32
        rr = client.get("/api/research/results").json()
        assert len(rr["raw"]) == 90 and len(rr["reductions"]) == 3
        assert set(rr["controllers"]) == {"DQN", "FT-10", "FT-20", "FT-30", "Webster", "Actuated"}
        assert set(rr["queue_trace"]["columns"]) == set(rr["controllers"])
        for reduction in rr["reductions"]:
            assert reduction["best_fixed"] == "FT-10"
            assert set(reduction["per_controller_halt_reduction_pct"]) == {"FT-10", "FT-20", "FT-30"}
        assert client.get("/api/research/download?fmt=csv").status_code == 200
        assert client.post("/api/simulation/start", json={"fixed_green": 15}).status_code == 422

        r = client.post(
            "/api/simulation/start",
            json={"traffic_level": "heavy", "seed": 10003, "fixed_green": 10, "speed": 20},
        )
        assert r.status_code == 200, r.text
        assert r.json()["params"]["n_vehicles"] == 1500
        with client.websocket_connect("/ws/simulation") as ws:
            got_vehicles = False
            for _ in range(200):
                msg = json.loads(ws.receive_text())
                ws.send_text("ack")
                if msg["ann"] and msg["ann"]["vehicles"] and msg["ann_decision"]:
                    got_vehicles = True
                    assert len(msg["ann_decision"]["q_values"]) == 4
                    assert msg["traditional"]["vehicles"]
                    break
            assert got_vehicles
        assert client.post("/api/simulation/reset").json()["status"] == "idle"
