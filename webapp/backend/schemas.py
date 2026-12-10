"""Validated request/response models."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .config import DEFAULT_MAX_STEPS, FIXED_GREEN_OPTIONS, TRAFFIC_LEVELS

SPEEDS = (0.5, 1, 2, 5, 10, 20, 50)


class StartRequest(BaseModel):
    traffic_level: Literal["low", "medium", "heavy", "custom"] = "medium"
    n_vehicles: int | None = Field(default=None, ge=1, le=4000)
    seed: int = Field(default=10000, ge=0, le=2**31 - 1)
    fixed_green: int = 10
    max_steps: int = Field(default=DEFAULT_MAX_STEPS, ge=300, le=7200)
    speed: float | None = Field(default=5, description="Simulated seconds per real second; null = max")

    @model_validator(mode="after")
    def _check(self) -> "StartRequest":
        if self.fixed_green not in FIXED_GREEN_OPTIONS:
            msg = f"fixed_green must be one of {FIXED_GREEN_OPTIONS}"
            raise ValueError(msg)
        if self.traffic_level == "custom":
            if self.n_vehicles is None:
                msg = "n_vehicles is required for a custom traffic level"
                raise ValueError(msg)
        else:
            self.n_vehicles = TRAFFIC_LEVELS[self.traffic_level]
        if self.speed is not None and self.speed not in SPEEDS:
            msg = f"speed must be one of {SPEEDS} or null (maximum)"
            raise ValueError(msg)
        return self


class SpeedRequest(BaseModel):
    speed: float | None

    @model_validator(mode="after")
    def _check(self) -> "SpeedRequest":
        if self.speed is not None and self.speed not in SPEEDS:
            msg = f"speed must be one of {SPEEDS} or null (maximum)"
            raise ValueError(msg)
        return self


class SimulationStatus(BaseModel):
    status: Literal["idle", "starting", "running", "paused", "finished", "error"]
    sim_id: str | None
    params: dict | None
    sim_time: int
    max_steps: int | None
    speed: float | None
    route_sha256: str | None
    run_dir: str | None
    error: str | None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    sumo_binary: str | None
    sumo_available: bool
    model_available: bool
    simulation_status: str


class ModelStatus(BaseModel):
    checkpoint: str
    exists: bool
    loaded: bool
    sha256: str | None
    size_bytes: int | None
    input_dim: int | None = None
    output_dim: int | None = None
    error: str | None = None
