import { useEffect, useRef, useState } from "react";
import type { Frame, HistoryPoint } from "../types";

export interface FrameBuffer {
  prev: Frame | null;
  curr: Frame | null;
  /** performance.now() when `curr` arrived */
  currAt: number;
  /** measured interval between the last two frames (ms) */
  interval: number;
}

/**
 * Connects to /ws/simulation. The raw frame stream goes into a ref (read by the canvas
 * render loop, no React re-render per frame); React state is refreshed at most `uiHz`
 * times per second for metrics, charts and the ANN panel.
 */
export function useSimulationSocket(uiHz = 4) {
  const buffer = useRef<FrameBuffer>({ prev: null, curr: null, currAt: 0, interval: 1000 });
  const historyRef = useRef<HistoryPoint[]>([]);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const [connected, setConnected] = useState(false);
  const dirty = useRef(false);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let closed = false;
    let retry: number | undefined;

    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/ws/simulation`);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!closed) retry = window.setTimeout(connect, 1500);
      };
      ws.onerror = () => ws?.close();
      ws.onmessage = (ev) => {
        const f = JSON.parse(ev.data) as Frame;
        const b = buffer.current;
        const now = performance.now();
        const sameRun = b.curr?.simulation_id === f.simulation_id;
        if (f.history_reset || !sameRun) historyRef.current = [];
        if (f.history.length) historyRef.current = historyRef.current.concat(f.history);
        if (b.curr && sameRun && f.sim_time !== b.curr.sim_time) {
          b.interval = Math.min(2000, Math.max(16, now - b.currAt));
          b.prev = b.curr;
        } else if (!sameRun) {
          b.prev = null;
        }
        if (!b.curr || f.sim_time !== b.curr.sim_time || !sameRun) b.currAt = now;
        b.curr = f;
        dirty.current = true;
        if (ws?.readyState === WebSocket.OPEN) ws.send("ack"); // ready for the next frame
      };
    };
    connect();

    const timer = window.setInterval(() => {
      if (!dirty.current) return;
      dirty.current = false;
      setFrame(buffer.current.curr);
      setHistory(historyRef.current);
    }, 1000 / uiHz);

    return () => {
      closed = true;
      window.clearTimeout(retry);
      window.clearInterval(timer);
      ws?.close();
    };
  }, [uiHz]);

  return { buffer, frame, history, connected };
}
