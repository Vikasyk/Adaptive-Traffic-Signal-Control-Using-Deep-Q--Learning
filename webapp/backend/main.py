"""TrafficFlow AI - FastAPI backend.

Run from the repository root:
    .venv\\Scripts\\python.exe -m uvicorn webapp.backend.main:app --port 8000
"""

import io
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sumolib import checkBinary

from . import model_loader
from .config import (
    ACTION_NAMES,
    ANN_GREEN_DURATION,
    FIXED_GREEN_OPTIONS,
    MODEL_DIR,
    MODEL_FILE,
    PAPER_FIGURES,
    RESEARCH_RESULTS_CSV,
    TRAFFIC_LEVELS,
    YELLOW_DURATION,
)
from .network_parser import parse_network
from .research_results import load_research_df, research_summary, training_results
from .schemas import (
    SPEEDS,
    HealthResponse,
    ModelStatus,
    SimulationStatus,
    SpeedRequest,
    StartRequest,
)
from .simulation_manager import manager
from .websocket_manager import Broadcaster

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
broadcaster = Broadcaster(manager)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        model_loader.get_agent()  # load once at startup (read-only)
    except Exception:  # noqa: BLE001 - reported via /api/model/status
        logging.exception("model failed to load")
    broadcaster.start()
    yield
    await broadcaster.stop()
    manager.shutdown()  # always close SUMO processes


app = FastAPI(title="TrafficFlow AI", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
# Read-only static access to existing plots (StaticFiles never writes).
app.mount("/static/training", StaticFiles(directory=MODEL_DIR), name="training")
app.mount("/static/paper-figures", StaticFiles(directory=PAPER_FIGURES), name="paper-figures")


def _sumo_binary() -> str | None:
    try:
        return checkBinary("sumo")
    except Exception:  # noqa: BLE001
        return None


@app.get("/api/health", response_model=HealthResponse)
def health() -> dict:
    binary = _sumo_binary()
    return {
        "status": "ok",
        "sumo_binary": binary,
        "sumo_available": binary is not None,
        "model_available": MODEL_FILE.exists(),
        "simulation_status": manager.status,
    }


@app.get("/api/config")
def config() -> dict:
    return {
        "traffic_levels": TRAFFIC_LEVELS,
        "fixed_green_options": FIXED_GREEN_OPTIONS,
        "ann_green_duration": ANN_GREEN_DURATION,
        "yellow_duration": YELLOW_DURATION,
        "speeds": SPEEDS,
        "action_names": ACTION_NAMES,
    }


@app.get("/api/model/status", response_model=ModelStatus)
def model_status() -> dict:
    out = {
        "checkpoint": str(MODEL_FILE),
        "exists": MODEL_FILE.exists(),
        "loaded": False,
        "sha256": None,
        "size_bytes": MODEL_FILE.stat().st_size if MODEL_FILE.exists() else None,
    }
    try:
        arch = model_loader.architecture()
        out.update(
            loaded=True,
            sha256=arch["checkpoint_sha256"],
            input_dim=arch["input_dim"],
            output_dim=arch["output_dim"],
        )
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


@app.get("/api/model/architecture")
def model_architecture() -> dict:
    try:
        return model_loader.architecture()
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/model/training-results")
def model_training_results() -> dict:
    return training_results()


@app.get("/api/network/geometry")
def network_geometry() -> dict:
    return parse_network()


@app.get("/api/research/results")
def research_results() -> dict:
    if not RESEARCH_RESULTS_CSV.exists():
        raise HTTPException(404, f"{RESEARCH_RESULTS_CSV} not found")
    return research_summary()


@app.get("/api/research/download")
def research_download(fmt: str = Query("csv", pattern="^(csv|json)$")) -> Response:
    if fmt == "csv":
        return FileResponse(RESEARCH_RESULTS_CSV, filename="research_results.csv")
    data = research_summary()
    data.pop("queue_trace", None)
    return Response(
        json.dumps(data, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=research_results.json"},
    )


@app.get("/api/research/raw-csv")
def research_raw() -> list[dict]:
    return load_research_df().to_dict(orient="records")


# --- simulation -------------------------------------------------------------------------
def _require_sumo() -> None:
    if _sumo_binary() is None:
        raise HTTPException(503, "SUMO binary not found (SUMO_HOME / eclipse-sumo)")
    if not MODEL_FILE.exists():
        raise HTTPException(503, f"Trained model missing: {MODEL_FILE}")


@app.post("/api/simulation/start", response_model=SimulationStatus)
def simulation_start(req: StartRequest) -> dict:
    _require_sumo()
    try:
        return manager.start(req.model_dump())
    except Exception as exc:
        manager.reset()
        raise HTTPException(500, f"Failed to start simulation: {exc}") from exc


@app.post("/api/simulation/pause", response_model=SimulationStatus)
def simulation_pause() -> dict:
    return manager.pause()


@app.post("/api/simulation/resume", response_model=SimulationStatus)
def simulation_resume() -> dict:
    return manager.resume()


@app.post("/api/simulation/reset", response_model=SimulationStatus)
def simulation_reset() -> dict:
    return manager.reset()


@app.post("/api/simulation/speed", response_model=SimulationStatus)
def simulation_speed(req: SpeedRequest) -> dict:
    return manager.set_speed(req.speed)


@app.get("/api/simulation/status", response_model=SimulationStatus)
def simulation_status() -> dict:
    return manager.get_status()


@app.get("/api/simulation/results")
def simulation_results() -> dict:
    if manager.summary is None:
        raise HTTPException(404, "No finished simulation yet")
    return {**manager.summary, "history": manager.history}


@app.get("/api/simulation/export")
def simulation_export(fmt: str = Query("json", pattern="^(csv|json)$")) -> Response:
    if manager.summary is None:
        raise HTTPException(404, "No finished simulation yet")
    sid = manager.summary["sim_id"]
    if fmt == "json":
        return Response(
            json.dumps({**manager.summary, "history": manager.history}, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=trafficflow_{sid}.json"},
        )
    buf = io.StringIO()
    buf.write("metric,unit,traditional,ann,improvement_pct\n")
    for r in manager.summary["comparison"]:
        buf.write(
            f"{r['label']},{r['unit']},{r['traditional']},{r['ann']},{r['improvement_pct']}\n"
        )
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=trafficflow_{sid}.csv"},
    )


@app.websocket("/ws/simulation")
async def ws_simulation(ws: WebSocket) -> None:
    client = await broadcaster.connect(ws)
    try:
        while True:
            msg = await ws.receive_text()  # control goes through REST; "ack" = frame processed
            if msg == "ack":
                broadcaster.ack(client)
    except WebSocketDisconnect:
        pass
    finally:
        broadcaster.disconnect(client)
