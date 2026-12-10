"""Broadcast the latest simulation snapshot to WebSocket clients at a bounded rate."""

import asyncio
import json
import logging
import time

from fastapi import WebSocket

from .simulation_manager import SimulationManager

log = logging.getLogger("trafficflow.ws")
MAX_FPS = 25
ACK_TIMEOUT = 5.0  # resend anyway if a client never acknowledges (e.g. old tab)


class Client:
    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.version = -1
        self.history_cursor = 0
        self.sim_id: str | None = None
        # Flow control: one frame in flight per client. The browser replies "ack" after it
        # has processed a frame, so a slow or throttled tab never builds a backlog; it
        # simply receives the most recent state next.
        self.ready = True
        self.sent_at = 0.0


class Broadcaster:
    def __init__(self, manager: SimulationManager) -> None:
        self.manager = manager
        self.clients: set[Client] = set()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def connect(self, ws: WebSocket) -> Client:
        await ws.accept()
        client = Client(ws)
        self.clients.add(client)
        return client

    def disconnect(self, client: Client) -> None:
        self.clients.discard(client)

    def _message(self, client: Client) -> dict:
        m = self.manager
        status = m.get_status()
        if client.sim_id != m.sim_id:  # new run: resend full history
            client.sim_id = m.sim_id
            client.history_cursor = 0
        history = m.history[client.history_cursor :]
        client.history_cursor += len(history)
        frame = m.latest or {}
        return {
            "type": "frame",
            "simulation_id": m.sim_id,
            "status": status["status"],
            "error": status["error"],
            "sim_time": frame.get("sim_time", 0),
            "max_steps": status["max_steps"],
            "speed": status["speed"],
            "params": status["params"],
            "vehicle_dims": m.vehicle_dims,
            "traditional": frame.get("traditional"),
            "ann": frame.get("ann"),
            "ann_decision": frame.get("ann_decision"),
            "history": history,
            "history_reset": client.history_cursor == len(history),
            "summary": m.summary if status["status"] == "finished" else None,
        }

    def ack(self, client: Client) -> None:
        client.ready = True

    async def _send(self, client: Client) -> None:
        try:
            client.ready = False
            client.sent_at = time.monotonic()
            client.version = self.manager.version
            await client.ws.send_text(json.dumps(self._message(client)))
        except Exception:  # noqa: BLE001 - client went away
            self.disconnect(client)

    async def _loop(self) -> None:
        while True:
            try:
                version = self.manager.version
                now = time.monotonic()
                stale = [
                    c
                    for c in self.clients
                    if c.version != version and (c.ready or now - c.sent_at > ACK_TIMEOUT)
                ]
                if stale:
                    await asyncio.gather(*(self._send(c) for c in stale))
            except Exception:
                log.exception("broadcast failed")
            await asyncio.sleep(1 / MAX_FPS)
