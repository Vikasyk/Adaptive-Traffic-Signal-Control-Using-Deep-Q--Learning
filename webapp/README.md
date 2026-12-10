# TrafficFlow AI

An interactive web application that runs **two real SUMO simulations side by side** on identical traffic:

* **left:** a traditional fixed-time signal (10, 20 or 30 s green, 4 s yellow);
* **right:** the trained Deep Q-Network in `model/run-01/trained_model.pt`.

Vehicles, signal colours, metrics, Q-values and rewards all come from the running simulations and the
saved model. Nothing is pre-recorded, random or hard-coded.

## Start / stop

From the project root in PowerShell:

```powershell
.\start_webapp.ps1
```

The script checks `.venv`, the trained model and SUMO, then starts the backend (port 8000, or the next
free port) and the frontend (port 5173), and opens http://localhost:5173. Logs go to `webapp\logs\`.

```powershell
.\stop_webapp.ps1
```

This stops only the processes started by `start_webapp.ps1` (recorded in `webapp\.webapp_pids.json`),
including the SUMO processes they started.

## Pages

| Page | What it shows |
|---|---|
| Live Simulation | Shared controls, the two intersections (canvas, real geometry from `intersection/environment.net.xml`), live metrics, the ANN decision panel (80-cell input, 4 Q-values, action, reward, inference time), live charts and the final comparison table with CSV/JSON export |
| Performance Analysis | **Previously completed experiments** from `paper/results/*.csv`. Shows averages, variation, per-seed results, downloads and paper figures for all six controllers |
| ANN Model | Architecture read from the checkpoint, training configuration, training histories from `model/run-01/plot_*_data.txt` and the training log, and ANN concepts |
| About Project | Problem, method, data source (simulation, not real-world data), evaluation, limitations and attribution |

The offline benchmark includes the DQN, three equal-green fixed cycles (10, 20 and 30 s), a Webster
plan and a detector-actuated signal. The reduction cards compare the DQN with the three equal-green
cycles available in Live Simulation. The detector-actuated signal had the lowest mean stopped time
per vehicle at each tested load in the offline benchmark.

## How a live comparison works

1. One route file is generated with the repository's own generator (`tlcs.generator.generate_routefile`)
   into `webapp/results/live_experiments/<id>/routes.rou.xml`. The original
   `intersection/episode_routes.rou.xml` is never written.
2. Two headless SUMO processes load that same file, each with its own TraCI label and its own output
   folder (`traditional/`, `ann/`, each with a `tripinfo.xml`).
3. One worker thread advances both by one simulated second at a time. Signal changes use the same
   semantics as `tlcs.env.Environment.execute`: a 4 s yellow only when the phase changes, then green.
   State, queue and reward come from the repository's `Environment` methods.
4. The ANN acts greedily (ε = 0) through `tlcs.agent.Agent` / `tlcs.model.Model.predict_one`, in eval
   mode with no gradients, on the CPU. The weights are never modified.
5. Playback speed only changes the real-time pacing. Results are identical at every speed.
6. When a run finishes, `summary.json`, `timeseries.csv` and `ann_decisions.json` are written to the run
   folder.

Metric definitions follow `paper/evaluate.py`. Queue length is the number of halted vehicles on the
four incoming roads. Total stopped time is the sum of the queue over all seconds. Average queue is that
total divided by elapsed seconds. Average travel time covers completed trips only.

## Backend API

`GET /api/health`, `/api/config`, `/api/model/status`, `/api/model/architecture`,
`/api/model/training-results`, `/api/network/geometry`, `/api/research/results`,
`/api/research/download?fmt=csv|json`, `/api/simulation/status`, `/api/simulation/results`,
`/api/simulation/export?fmt=csv|json`.

`POST /api/simulation/start | pause | resume | reset | speed`.

`WS /ws/simulation` streams frames: simulation time, status, both controllers' vehicles, signal states
and metrics, the latest ANN decision and new chart points. The client acknowledges each frame, so a slow
tab never falls behind.

Interactive docs: `http://localhost:<backend-port>/docs`.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest webapp/backend/tests -v
```

The tests check that the live engine reproduces `paper/results/results.csv` exactly for the same seed
and load, cross-check against SUMO's own `tripinfo.xml`, and verify that Q-values match the chosen
actions, that pause adds no hidden steps, the speed control, that reset closes both SUMO processes, the
WebSocket stream, and that no model or research file changed.

## Layout

```
webapp/
  backend/   config, network_parser, model_loader, controllers, metrics,
             simulation_manager, research_results, websocket_manager, schemas, main, tests/
  frontend/  React + TypeScript + Vite + Tailwind + Recharts (src/pages, components, simulation, charts, hooks, services, types)
  results/live_experiments/   one folder per live comparison
```
