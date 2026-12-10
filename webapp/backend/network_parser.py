"""Extract drawable road geometry from the existing SUMO network file."""

import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

from .config import NET_FILE

DEFAULT_LANE_WIDTH = 3.2


def _shape(text: str) -> list[list[float]]:
    return [[float(v) for v in p.split(",")] for p in text.split()]


@lru_cache(maxsize=1)
def parse_network(net_file: Path = NET_FILE) -> dict:
    """Return lanes, internal lanes, junctions and traffic-light links from the net XML.

    Coordinates are SUMO network coordinates in metres (x east, y north).
    """
    root = ET.parse(net_file).getroot()

    lanes: list[dict] = []
    internal_lanes: list[dict] = []
    lane_by_id: dict[str, dict] = {}
    for edge in root.iter("edge"):
        internal = edge.get("function") == "internal"
        for lane in edge.iter("lane"):
            item = {
                "id": lane.get("id"),
                "edge": edge.get("id"),
                "index": int(lane.get("index", "0")),
                "width": float(lane.get("width", DEFAULT_LANE_WIDTH)),
                "speed": float(lane.get("speed", "0")),
                "length": float(lane.get("length", "0")),
                "shape": _shape(lane.get("shape", "")),
            }
            lane_by_id[item["id"]] = item
            (internal_lanes if internal else lanes).append(item)

    junctions = [
        {"id": j.get("id"), "type": j.get("type"), "shape": _shape(j.get("shape", ""))}
        for j in root.iter("junction")
        if j.get("type") != "internal" and j.get("shape")
    ]

    links = []
    for c in root.iter("connection"):
        if c.get("tl") is None:
            continue
        from_lane = f"{c.get('from')}_{c.get('fromLane')}"
        lane = lane_by_id.get(from_lane)
        links.append(
            {
                "link_index": int(c.get("linkIndex")),
                "from_lane": from_lane,
                "to_edge": c.get("to"),
                "dir": c.get("dir"),
                "stop_point": lane["shape"][-1] if lane else None,
                "lane_end_prev": lane["shape"][-2] if lane and len(lane["shape"]) > 1 else None,
            }
        )
    links.sort(key=lambda link: link["link_index"])

    tl_logic = root.find("tlLogic")
    phases = (
        [p.get("state") for p in tl_logic.iter("phase")] if tl_logic is not None else []
    )

    xs = [p[0] for ln in lanes for p in ln["shape"]]
    ys = [p[1] for ln in lanes for p in ln["shape"]]
    return {
        "source_file": str(net_file.name),
        "bounds": {"min_x": min(xs), "max_x": max(xs), "min_y": min(ys), "max_y": max(ys)},
        "lanes": lanes,
        "internal_lanes": internal_lanes,
        "junctions": junctions,
        "tl_links": links,
        "tl_phase_states": phases,
    }
