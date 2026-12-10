export type Pt = [number, number];

export interface Lane {
  id: string;
  edge: string;
  index: number;
  width: number;
  shape: Pt[];
}

export interface TlLink {
  link_index: number;
  from_lane: string;
  to_edge: string;
  dir: string;
  stop_point: Pt | null;
}

export interface Geometry {
  source_file: string;
  bounds: { min_x: number; max_x: number; min_y: number; max_y: number };
  lanes: Lane[];
  internal_lanes: Lane[];
  junctions: { id: string; type: string; shape: Pt[] }[];
  tl_links: TlLink[];
  tl_phase_states: string[];
}

/** [id, x, y, angle, speed, laneId, routeId, halted] - straight from TraCI subscriptions */
export type Vehicle = [string, number, number, number, number, string, string, number];

export interface LiveMetrics {
  step: number;
  vehicles_in_sim: number;
  waiting_vehicles: number;
  queue_by_edge: Record<string, number>;
  avg_queue: number | null;
  max_queue: number | null;
  total_stopped_time: number;
  avg_stopped_per_departed: number | null;
  mean_halt_per_generated: number;
  departed: number;
  completed: number;
  unfinished: number;
  not_yet_departed: number;
  avg_travel_time: number | null;
  phase_changes: number;
}

export interface ControllerFrame {
  name: string;
  green_duration: number;
  phase: number;
  phase_name: string;
  tl_state: string;
  metrics: LiveMetrics;
  last_reward: number | null;
  decision_count: number;
  vehicles?: Vehicle[];
}

export interface AnnDecision {
  index: number;
  sim_time: number;
  action: number;
  action_name: string;
  previous_action: number | null;
  previous_action_name: string | null;
  phase_change: boolean;
  q_values: number[];
  inference_ms: number;
  previous_reward: number | null;
  reward: number | null;
  state: number[];
}

export interface HistoryPoint {
  t: number;
  traditional_queue: number;
  ann_queue: number;
  traditional_total_stopped: number;
  ann_total_stopped: number;
  traditional_avg_stopped: number | null;
  ann_avg_stopped: number | null;
  traditional_completed: number;
  ann_completed: number;
}

export interface ComparisonRow {
  key: string;
  label: string;
  unit: string;
  better: "lower" | "higher" | "info";
  traditional: number | null;
  ann: number | null;
  improvement_pct: number | null;
}

export interface Summary {
  sim_id: string;
  params: SimParams;
  route_file: string;
  route_sha256: string;
  identical_departed_vehicle_ids: boolean;
  traditional: LiveMetrics;
  ann: LiveMetrics;
  comparison: ComparisonRow[];
  ann_decisions: number;
}

export interface SimParams {
  traffic_level: string;
  n_vehicles: number;
  seed: number;
  fixed_green: number;
  max_steps: number;
  speed: number | null;
}

export type SimStatus = "idle" | "starting" | "running" | "paused" | "finished" | "error";

export interface Frame {
  type: "frame";
  simulation_id: string | null;
  status: SimStatus;
  error: string | null;
  sim_time: number;
  max_steps: number | null;
  speed: number | null;
  params: SimParams | null;
  vehicle_dims: { length?: number; width?: number };
  traditional: ControllerFrame | null;
  ann: ControllerFrame | null;
  ann_decision: AnnDecision | null;
  history: HistoryPoint[];
  history_reset: boolean;
  summary: Summary | null;
}
