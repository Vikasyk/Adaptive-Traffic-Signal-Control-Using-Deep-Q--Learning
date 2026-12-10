import type { Geometry, Lane, Pt, Vehicle } from "../types";
import type { FrameBuffer } from "../hooks/useSimulationSocket";

export interface Camera {
  /** zoom multiplier relative to the default fit */
  scale: number;
  /** world point (m) at the panel centre */
  cx: number;
  cy: number;
}

export const DEFAULT_CAMERA: Camera = { scale: 1, cx: 0, cy: 0 };
/** default view spans this many metres across the shorter panel side */
const FIT_METRES = 230;

export const pxPerMetre = (w: number, h: number, cam: Camera) => (Math.min(w, h) / FIT_METRES) * cam.scale;

const ROUTE_COLORS: Record<string, string> = {
  W_E: "#60a5fa", W_N: "#93c5fd", W_S: "#3b82f6",
  E_W: "#f472b6", E_N: "#f9a8d4", E_S: "#db2777",
  N_S: "#a3e635", N_E: "#bef264", N_W: "#65a30d",
  S_N: "#c084fc", S_E: "#d8b4fe", S_W: "#9333ea",
};

const SIGNAL = { G: "#22c55e", g: "#22c55e", y: "#facc15", Y: "#facc15", r: "#ef4444", R: "#ef4444", o: "#64748b", O: "#64748b", s: "#ef4444" } as Record<string, string>;

const APPROACHES = [
  { edge: "N2TL", label: "N", dir: [0, 1] },
  { edge: "S2TL", label: "S", dir: [0, -1] },
  { edge: "E2TL", label: "E", dir: [1, 0] },
  { edge: "W2TL", label: "W", dir: [-1, 0] },
];

function laneSignalChar(geom: Geometry, laneId: string, tlState: string | undefined): string | null {
  if (!tlState) return null;
  const links = geom.tl_links.filter((l) => l.from_lane === laneId);
  if (!links.length) return null;
  const straight = links.find((l) => l.dir === "s") ?? links[0];
  return tlState[straight.link_index] ?? null;
}

function unit(a: Pt, b: Pt): [number, number] {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const n = Math.hypot(dx, dy) || 1;
  return [dx / n, dy / n];
}

function lerpAngle(a: number, b: number, t: number) {
  let d = ((b - a + 540) % 360) - 180;
  return a + d * t;
}

export function draw(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  geom: Geometry | null,
  cam: Camera,
  buffer: FrameBuffer,
  side: "traditional" | "ann",
  dims: { length: number; width: number },
) {
  const ppm = pxPerMetre(w, h, cam);
  const toS = (p: Pt | [number, number]): [number, number] => [
    w / 2 + (p[0] - cam.cx) * ppm,
    h / 2 - (p[1] - cam.cy) * ppm,
  ];

  ctx.fillStyle = "#0b1324";
  ctx.fillRect(0, 0, w, h);
  if (!geom) return;

  const curr = buffer.curr?.[side] ?? null;
  const tlState = curr?.tl_state;

  // --- road surface -----------------------------------------------------------------------
  ctx.lineCap = "butt";
  ctx.strokeStyle = "#2b3345";
  for (const lane of geom.lanes) {
    ctx.lineWidth = lane.width * ppm + 0.5;
    ctx.beginPath();
    lane.shape.forEach((p, i) => (i ? ctx.lineTo(...toS(p)) : ctx.moveTo(...toS(p))));
    ctx.stroke();
  }
  const tlJ = geom.junctions.find((j) => j.type === "traffic_light");
  if (tlJ) {
    ctx.fillStyle = "#2b3345";
    ctx.beginPath();
    tlJ.shape.forEach((p, i) => (i ? ctx.lineTo(...toS(p)) : ctx.moveTo(...toS(p))));
    ctx.closePath();
    ctx.fill();
  }

  // --- lane markings --------------------------------------------------------------------
  const lanesByEdge = new Map<string, Lane[]>();
  for (const l of geom.lanes) lanesByEdge.set(l.edge, [...(lanesByEdge.get(l.edge) ?? []), l]);
  for (const lane of geom.lanes) {
    const [a, b] = [lane.shape[0], lane.shape[lane.shape.length - 1]];
    const [dx, dy] = unit(a, b);
    const nx = -dy;
    const ny = dx; // left normal
    const half = lane.width / 2;
    const siblings = lanesByEdge.get(lane.edge) ?? [];
    const hasLeft = siblings.some((s) => s.index === lane.index + 1);
    const line = (off: number, color: string, dash: number[], lw: number) => {
      ctx.strokeStyle = color;
      ctx.setLineDash(dash.map((d) => d * ppm));
      ctx.lineWidth = Math.max(1, lw * ppm);
      ctx.beginPath();
      ctx.moveTo(...toS([a[0] + nx * off, a[1] + ny * off]));
      ctx.lineTo(...toS([b[0] + nx * off, b[1] + ny * off]));
      ctx.stroke();
    };
    if (hasLeft) line(half, "rgba(226,232,240,0.55)", [3, 6], 0.15);
    else line(half - 0.1, "#d4a72c", [], 0.18); // centre divider
    if (lane.index === 0) line(-half + 0.1, "rgba(226,232,240,0.7)", [], 0.15); // edge line
  }
  ctx.setLineDash([]);

  // --- stop lines + signals -------------------------------------------------------------
  for (const lane of geom.lanes) {
    if (!lane.edge.endsWith("2TL")) continue;
    const a = lane.shape[lane.shape.length - 2];
    const b = lane.shape[lane.shape.length - 1];
    const [dx, dy] = unit(a, b);
    const nx = -dy;
    const ny = dx;
    const half = lane.width / 2 - 0.15;
    // white stop line
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = Math.max(1, 0.4 * ppm);
    ctx.beginPath();
    ctx.moveTo(...toS([b[0] - dx * 0.3 + nx * half, b[1] - dy * 0.3 + ny * half]));
    ctx.lineTo(...toS([b[0] - dx * 0.3 - nx * half, b[1] - dy * 0.3 - ny * half]));
    ctx.stroke();
    // signal head for this lane, just inside the junction edge
    const ch = laneSignalChar(geom, lane.id, tlState);
    const color = ch ? SIGNAL[ch] ?? "#64748b" : "#475569";
    const [sx, sy] = toS([b[0] + dx * 1.2, b[1] + dy * 1.2]);
    const r = Math.max(2.5, 0.9 * ppm);
    ctx.fillStyle = "#020617";
    ctx.beginPath();
    ctx.arc(sx, sy, r + 1.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = color;
    ctx.shadowColor = color;
    ctx.shadowBlur = ch && ch !== "r" ? 10 : 4;
    ctx.beginPath();
    ctx.arc(sx, sy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
  }

  // --- vehicles (actual SUMO positions, interpolated between successive frames) ----------
  const vehicles = curr?.vehicles ?? [];
  const prevSide = buffer.prev?.[side];
  const prevMap = new Map<string, Vehicle>();
  const smooth =
    buffer.prev && buffer.curr && buffer.curr.sim_time - buffer.prev.sim_time === 1 && prevSide?.vehicles;
  if (smooth) for (const v of prevSide!.vehicles!) prevMap.set(v[0], v);
  const t = smooth ? Math.min(1, (performance.now() - buffer.currAt) / buffer.interval) : 1;

  const L = dims.length * ppm;
  const W = dims.width * ppm;
  for (const v of vehicles) {
    let [x, y, ang] = [v[1], v[2], v[3]];
    const p = prevMap.get(v[0]);
    if (p && t < 1) {
      x = p[1] + (x - p[1]) * t;
      y = p[2] + (y - p[2]) * t;
      ang = lerpAngle(p[3], ang, t);
    }
    const [sx, sy] = toS([x, y]);
    if (sx < -20 || sy < -20 || sx > w + 20 || sy > h + 20) continue;
    ctx.save();
    ctx.translate(sx, sy);
    ctx.rotate((ang * Math.PI) / 180); // SUMO: 0° = north, clockwise; screen y points down
    // body: front bumper at origin, extends backwards (+y on screen)
    ctx.fillStyle = ROUTE_COLORS[v[6]] ?? "#cbd5e1";
    const rad = Math.min(W, L) * 0.25;
    ctx.beginPath();
    ctx.roundRect(-W / 2, 0, W, L, rad);
    ctx.fill();
    if (L > 6) {
      ctx.fillStyle = "rgba(15,23,42,0.55)"; // windscreen
      ctx.fillRect(-W / 2 + W * 0.15, L * 0.18, W * 0.7, L * 0.18);
    }
    if (v[7]) {
      ctx.fillStyle = "#ff3b3b"; // brake lights while halted
      const bl = Math.max(1.5, W * 0.22);
      ctx.fillRect(-W / 2, L - bl * 0.8, bl, bl * 0.8);
      ctx.fillRect(W / 2 - bl, L - bl * 0.8, bl, bl * 0.8);
    }
    ctx.restore();
  }

  // --- approach labels with live queue counts ------------------------------------------
  const q = curr?.metrics.queue_by_edge ?? {};
  ctx.font = "600 12px Inter, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const ap of APPROACHES) {
    const [ox, oy] = toS([0, 0]);
    const margin = 22;
    let px = ox + ap.dir[0] * 1e4;
    let py = oy - ap.dir[1] * 1e4;
    px = Math.min(w - margin - 30, Math.max(margin + 30, px));
    py = Math.min(h - margin, Math.max(margin, py));
    if (ap.dir[0] === 0) px = ox + (ap.dir[1] > 0 ? -38 : 38);
    else py = oy + (ap.dir[0] > 0 ? -34 : 34);
    const count = q[ap.edge];
    const text = count === undefined ? ap.label : `${ap.label} · ${count} waiting`;
    const tw = ctx.measureText(text).width + 14;
    ctx.fillStyle = "rgba(10,16,32,0.82)";
    ctx.strokeStyle = "#22304d";
    ctx.beginPath();
    ctx.roundRect(px - tw / 2, py - 11, tw, 22, 6);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = count ? "#fde68a" : "#cbd5e1";
    ctx.fillText(text, px, py + 0.5);
  }

  // scale bar
  const metres = [10, 20, 50, 100, 200, 500].find((m) => m * ppm > 60) ?? 500;
  ctx.strokeStyle = "#94a3b8";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(14, h - 14);
  ctx.lineTo(14 + metres * ppm, h - 14);
  ctx.stroke();
  ctx.fillStyle = "#94a3b8";
  ctx.font = "11px Inter, Segoe UI, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText(`${metres} m`, 14, h - 24);
}
