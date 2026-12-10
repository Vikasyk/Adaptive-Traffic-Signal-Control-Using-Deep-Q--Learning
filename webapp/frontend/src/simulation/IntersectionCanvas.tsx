import { useEffect, useRef } from "react";
import type { Geometry } from "../types";
import type { FrameBuffer } from "../hooks/useSimulationSocket";
import { draw, pxPerMetre, type Camera } from "./renderer";

interface Props {
  geometry: Geometry | null;
  buffer: React.RefObject<FrameBuffer>;
  side: "traditional" | "ann";
  camera: Camera;
  onCamera: (c: Camera) => void;
}

/** Canvas renderer driven by requestAnimationFrame; reads the socket buffer directly. */
export function IntersectionCanvas({ geometry, buffer, side, camera, onCamera }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const camRef = useRef(camera);
  camRef.current = camera;
  const drag = useRef<{ x: number; y: number; cam: Camera } | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current!;
    const ctx = canvas.getContext("2d")!;
    let raf = 0;
    let lastKey = "";
    const loop = () => {
      raf = requestAnimationFrame(loop);
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const { clientWidth: w, clientHeight: h } = canvas;
      const b = buffer.current;
      const interpolating = b.prev !== null && performance.now() - b.currAt < b.interval;
      const c = camRef.current;
      // Redraw only when something visible changed: new frame, interpolation, camera or size.
      const key = `${b.currAt}|${c.scale}|${c.cx}|${c.cy}|${w}|${h}`;
      if (!interpolating && key === lastKey) return;
      lastKey = key;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const dims = buffer.current.curr?.vehicle_dims;
      draw(ctx, w, h, geometry, camRef.current, buffer.current, side, {
        length: dims?.length ?? 5,
        width: dims?.width ?? 1.8,
      });
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [geometry, buffer, side]);

  useEffect(() => {
    const canvas = canvasRef.current!;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const c = camRef.current;
      const factor = Math.exp(-e.deltaY * 0.0015);
      onCamera({ ...c, scale: Math.min(12, Math.max(0.15, c.scale * factor)) });
    };
    canvas.addEventListener("wheel", onWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", onWheel);
  }, [onCamera]);

  return (
    <canvas
      ref={canvasRef}
      className="h-full w-full cursor-grab touch-none rounded-lg active:cursor-grabbing"
      aria-label={`${side === "ann" ? "ANN" : "Fixed-time"} controlled intersection`}
      onPointerDown={(e) => {
        (e.target as HTMLElement).setPointerCapture(e.pointerId);
        drag.current = { x: e.clientX, y: e.clientY, cam: camRef.current };
      }}
      onPointerMove={(e) => {
        const d = drag.current;
        if (!d) return;
        const c = canvasRef.current!;
        const ppm = pxPerMetre(c.clientWidth, c.clientHeight, d.cam);
        onCamera({ ...d.cam, cx: d.cam.cx - (e.clientX - d.x) / ppm, cy: d.cam.cy + (e.clientY - d.y) / ppm });
      }}
      onPointerUp={() => (drag.current = null)}
    />
  );
}
