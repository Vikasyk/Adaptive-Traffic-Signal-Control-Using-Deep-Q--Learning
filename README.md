<div align="center">

# 🚦 Adaptive Traffic Signal Control Using Deep Q-Learning

**An Artificial Neural Network that learns, by trial and error in the SUMO traffic simulator, which road should get the green light, plus TrafficFlow AI, a live web dashboard that compares it with a traditional signal.**

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-2.9-EE4C2C?logo=pytorch&logoColor=white)
![SUMO](https://img.shields.io/badge/SUMO-1.24-2E7D32)
![FastAPI](https://img.shields.io/badge/FastAPI-WebSockets-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)

</div>

---

## Table of contents

1. [Overview](#overview)
2. [Problem statement](#problem-statement)
3. [Objectives](#objectives)
4. [Results at a glance](#results-at-a-glance)
5. [How the system works](#how-the-system-works)
6. [The Artificial Neural Network](#the-artificial-neural-network)
7. [How the ANN is trained](#how-the-ann-is-trained)
8. [Where the data comes from](#where-the-data-comes-from)
9. [Evaluation and results](#evaluation-and-results)
10. [TrafficFlow AI web application](#trafficflow-ai-web-application)
11. [Tech stack](#tech-stack)
12. [Getting started](#getting-started)
13. [Train, test and reproduce the results](#train-test-and-reproduce-the-results)
14. [Project structure](#project-structure)
15. [Testing](#testing)
16. [Limitations](#limitations)
17. [Future work](#future-work)
18. [References](#references)
19. [Team](#team)

---

## Overview

Most traffic signals run on a **fixed timer**. They give each road the same green time again and again, even when nobody is waiting. This project replaces the timer with an **Artificial Neural Network (ANN)** trained by **Deep Reinforcement Learning**. The network looks at where vehicles are on the roads approaching a four-way junction and chooses which movement gets the green light next.

The project builds on the open-source Deep Q-Network traffic-signal implementation by A. Vidali [[6]](#references), [[12]](#references). Our work in this project:

- **Training** the Deep Q-Network for 100 episodes in SUMO.
- **Comparison** against **five traditional controllers** (three fixed-time plans, Webster and SUMO's actuated control) on **15 traffic scenarios the network never saw during training**.
- **Analysis** of the results, reporting where the ANN wins and where a traditional method wins.
- **TrafficFlow AI**, an interactive web application that runs a fixed-time signal and the trained ANN **side by side on identical traffic**, live.

<div align="center">
<img src="media/env.png" width="380" alt="The simulated four-way intersection in SUMO">
<br><sub>The simulated intersection: four 750 m roads, each with 4 incoming lanes (3 for straight and right turns, 1 for left turns).</sub>
</div>

---

## Problem statement

Traditional traffic signals use fixed timings without considering how many vehicles are actually waiting on each road. This leads to unnecessary waiting and congestion. This project uses an Artificial Neural Network, trained through Deep Reinforcement Learning, to select suitable signal phases automatically from current traffic conditions.

## Objectives

1. Create a four-way traffic intersection using the **SUMO** simulator.
2. Train an **Artificial Neural Network** using **Deep Reinforcement Learning** (a Deep Q-Network).
3. Develop an intelligent signal controller that responds to current traffic.
4. Compare ANN-based control with traditional signal control on the same traffic.
5. Evaluate vehicle stopped time, congestion and queue length.
6. Demonstrate the results in an interactive web application.

---

## Results at a glance

All results come from **SUMO simulation**, on 15 test scenarios (5 random traffic patterns × 3 traffic levels) that were not used for training.

| Compared with | ANN result | Scenarios won by the ANN |
| --- | --- | :---: |
| Fixed-time signal (best plan, 10 s green) | **30–40 % less** stopped time per vehicle | **15 / 15** |
| Webster fixed-time plans | **12–14 % less** stopped time per vehicle | **14 / 15** |
| SUMO actuated control (shortest green 5 s) | **21–28 % less** stopped time per vehicle | **15 / 15** |
| SUMO actuated control (shortest green 2 s, tuned) | Actuated was better: **7.5–27 % less** stopped time than the ANN | 0 / 15 |

- **Training:** 100 episodes took **59 min 53 s** on a laptop CPU, without a GPU.
- **Decision speed:** one ANN decision takes **about 1.1 ms** on the CPU (mean over 6,348 decisions).

> **An honest summary:** the ANN clearly beats fixed-time and Webster signals. A well-tuned actuated controller with a very short 2 s minimum green beats the ANN. When that controller's shortest green is raised to 5 s, the ANN beats it in every scenario.

---

## How the system works

```mermaid
flowchart LR
    A["🛣️ Traffic simulation<br/>Four-way junction in SUMO"] --> B["🚗 Traffic generation<br/>Random vehicle arrivals<br/>and routes"]
    B --> C["🧠 ANN training<br/>Deep Reinforcement<br/>Learning, 100 episodes"]
    C --> D["💾 Trained DQN<br/>model/run-01/<br/>trained_model.pt"]
    D --> E["🚦 Signal control<br/>The ANN picks the<br/>green phase"]
    E --> F["⚖️ Comparison<br/>Same traffic for every<br/>controller"]
    F --> G["📊 Visualization<br/>Charts, tables and the<br/>live web dashboard"]
```

At every decision, the controller follows four steps:

| Step | What happens |
| --- | --- |
| **1. Observe** | Read the positions of all vehicles approaching the junction and turn them into 80 numbers (1 = vehicle present, 0 = empty). |
| **2. Decide** | The ANN gives a score to each of the 4 signal options. The option with the highest score is chosen. |
| **3. Act** | That option gets **10 s of green**. If the signal is changing to a different option, a **4 s yellow** comes first. |
| **4. Learn** *(training only)* | A reward measures whether total waiting time went down or up. The ANN uses this feedback to improve. During testing the weights are frozen and nothing is learned. |

### Input: what the ANN sees

Each incoming road is split into **10 sections**, short near the stop line and longer far away. Each road has **2 lane groups**: the left-turn lane, and the straight + right-turn lanes. A section is **1** if at least one vehicle is in it, otherwise **0**.

4 roads × 2 lane groups × 10 sections = **80 inputs**.

<div align="center">
<img src="media/fig_state_model.png" width="640" alt="How one road is divided into sections">
<br><sub>How one incoming road is divided into sections (distances in metres). The signal is on the right.</sub>
</div>

### Output: the 4 signal options

| Action | Green for |
| :---: | --- |
| 0 | North–South straight and right turns |
| 1 | North–South left turns |
| 2 | East–West straight and right turns |
| 3 | East–West left turns |

### Reward: feedback during training

The reward is the change in the **total waiting time** of vehicles on the incoming roads between two decisions:

- waiting time goes **down** → **positive** reward
- waiting time goes **up** → **negative** reward

---

## The Artificial Neural Network

A fully connected feed-forward network, checked against both the code ([`src/tlcs/model.py`](src/tlcs/model.py)) and the saved checkpoint:

```
Input layer      80 neurons      vehicle present (1) / absent (0) in each road section
Hidden layer 1  400 neurons      ReLU
Hidden layer 2  400 neurons      ReLU
Hidden layer 3  400 neurons      ReLU
Hidden layer 4  400 neurons      ReLU
Hidden layer 5  400 neurons      ReLU
Output layer      4 neurons      one score (Q-value) per signal option
```

- **Input layer:** receives the vehicle positions.
- **Hidden layers:** learn how traffic situations relate to good signal decisions.
- **Output layer:** gives four scores, the expected long-term benefit of each signal option. The highest score wins.

> `training_settings.yaml` says `num_layers: 4`. That setting counts only the extra 400→400 layers added after the first hidden layer, so the network has **5 hidden layers** in total.

---

## How the ANN is trained

**Technique:** Deep Reinforcement Learning with a **Deep Q-Network (DQN)**. The network learns by **trial and error**.

| # | Step | Description |
| :-: | --- | --- |
| 1 | Generate traffic | SUMO creates 1,000 vehicles with random arrival times and routes. |
| 2 | Observe traffic | The ANN receives the 80-value picture of vehicle positions. |
| 3 | Select a signal | The ANN picks a signal option. Early in training it often tries random options on purpose; this exploration falls from 100 % to almost 0 % over the 100 episodes. |
| 4 | Receive feedback | A reward tells it whether waiting time went down (+) or up (−). |
| 5 | Learn from experience | Every situation, decision and reward is stored in a memory and reused for training. |
| 6 | Update the ANN | After each episode, the ANN compares its predicted scores with the scores suggested by the rewards, and **backpropagation** adjusts the weights to reduce the error. |
| 7 | Repeat | Steps 1–6 repeat for **100 episodes** (seeds 0–99), each 5,400 simulated seconds (1.5 h of traffic). |
| 8 | Use the trained model | The saved ANN controls the signal during testing. Its weights are no longer updated. |

<details>
<summary><b>Exact training settings</b> (from <code>model/run-01/training_settings.yaml</code>)</summary>

| Setting | Value |
| --- | --- |
| Episodes | 100 |
| Vehicles per episode | 1,000 over 5,400 s |
| Green / yellow time | 10 s / 4 s |
| Share of turning vehicles | 25 % |
| Discount factor (γ) | 0.75 |
| Optimizer | Adam, learning rate 0.001, mean-squared-error loss |
| Experience memory | 600 – 50,000 samples |
| Training updates | 800 batches of 100 samples after each episode |
| Exploration (ε) | 1 − episode / 100 |
| Training time | 59 min 53 s (laptop CPU) |

</details>

<div align="center">
<img src="paper/figures/fig_training.png" width="460" alt="Training curves">
<br><sub>Training progress over 100 episodes. Rewards rise, while total stopped time and average queue length fall steadily.</sub>
</div>

---

## Where the data comes from

**No external or real-world traffic dataset is used.** All traffic is generated inside the SUMO simulator by [`src/tlcs/generator.py`](src/tlcs/generator.py):

- **Arrival times:** vehicle departure times follow a Weibull distribution over the 5,400 s episode, so traffic builds up and then eases off.
- **Routes:** 75 % of vehicles go straight and 25 % turn, on randomly chosen routes.
- **Seeds:** each episode uses a different random seed. Training used seeds **0–99**; testing used the unseen seeds **10000–10004**.

The ANN learns from these simulated situations by observing, deciding, receiving rewards and reusing its past experience.

---

## Evaluation and results

### Setup

- **Controllers:** 7 in total. Six were run on every scenario (DQN, FT-10, FT-20, FT-30, Webster, Actuated with a 2 s minimum green), plus a re-run of the actuated controller with a 5 s minimum green.
- **Traffic levels:** 600, 1,000 and 1,500 vehicles per 1.5-hour run.
- **Test scenarios:** 5 unseen seeds per level, so **15 scenarios** and **105 runs** in total.
- **Same traffic for everyone:** every controller drives exactly the same vehicles, with the same 4 s yellow.
- **Metric:** **average stopped time per vehicle** is the total time vehicles spend stopped on the incoming roads, divided by the number of vehicles. Lower is better.

| Controller | How it works |
| --- | --- |
| **FT-10 / FT-20 / FT-30** | Fixed-time: cycles through the 4 options with 10, 20 or 30 s of green each. |
| **Webster** | Fixed-time plan whose cycle and green times are calculated from traffic flow, using Webster's formula with values measured in the simulator. |
| **Actuated** | SUMO's actuated control: extends a green while vehicles keep arriving. It was tuned on training traffic (minimum green 2 s, maximum gap 3 s), and also tested with a 5 s minimum green. |
| **DQN (ours)** | The trained ANN picks each green phase. |

### Average stopped time per vehicle (seconds, mean of 5 test seeds)

| Vehicles | **DQN (ANN)** | FT-10 | FT-20 | FT-30 | Webster | Actuated (2 s) | Actuated (5 s) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 600 | **11.40** | 16.62 | 27.88 | 39.39 | 12.94 | 8.30 | 14.37 |
| 1,000 | **12.41** | 17.64 | 28.45 | 39.65 | 14.44 | 9.97 | 16.46 |
| 1,500 | **14.26** | 23.88 | 28.86 | 40.52 | 16.57 | 13.19 | 19.92 |

### Reduction in stopped time achieved by the ANN

| Compared with | 600 veh | 1,000 veh | 1,500 veh |
| --- | ---: | ---: | ---: |
| FT-10 (best fixed-time plan) | 31.4 % | 29.6 % | 40.3 % |
| Webster | 11.9 % | 14.1 % | 13.9 % |
| Actuated, 5 s minimum green | 20.7 % | 24.6 % | 28.4 % |
| Actuated, 2 s minimum green | −37.2 % | −24.5 % | −8.1 % |

*Percentages use the baseline controller's value as the denominator. A negative value means the ANN was worse.*

<div align="center">
<img src="paper/figures/fig_comparison.png" width="520" alt="Comparison of all controllers">
<br><sub>Stopped time per vehicle for each controller and traffic level (error bars: standard deviation over 5 seeds).</sub>
<br><br>
<img src="paper/figures/fig_queue_trace.png" width="520" alt="Queue length over time">
<br><sub>Queue length over one test run (1,000 vehicles, seed 10000): the ANN compared with the actuated controller.</sub>
</div>

Raw data: [`paper/results/results.csv`](paper/results/results.csv) · [`paper/results/results_actuated_min5.csv`](paper/results/results_actuated_min5.csv) · [`paper/results/baselines.json`](paper/results/baselines.json)

---

## TrafficFlow AI web application

An interactive dashboard that runs **two real SUMO simulations side by side** on identical traffic: a fixed-time signal on the left and the trained ANN on the right. Nothing is pre-recorded. Vehicles, signal colours, metrics and ANN scores all come from the running simulations and the saved model.

| Page | What it shows |
| --- | --- |
| **Live Simulation** | Choose the traffic load, seed and fixed green time, then watch both intersections live. Shows queue and stopped-time charts, the ANN decision panel (80 inputs, 4 scores, chosen action, reward) and a final comparison table with CSV / JSON export. |
| **Performance Analysis** | The saved evaluation results for all controllers: means, reductions, per-seed results and figures. |
| **ANN Model** | The network architecture read from the checkpoint, the training settings and the training curves. |
| **About Project** | Problem, method, data source, evaluation and limitations. |

**Live updates:** the FastAPI backend streams each simulation step to the React frontend over a **WebSocket**. Playback speed changes only the display pace; the results are identical at every speed.

---

## Tech stack

| Tool | Used for |
| --- | --- |
| **SUMO + TraCI** | Simulates vehicle movements; TraCI lets Python read vehicle positions and control the signals. |
| **Python 3.13** + **uv** | ANN model, training, traffic control logic and evaluation; uv manages the environment. |
| **PyTorch** | Builds, trains and runs the neural network (CPU only). |
| **NumPy + Matplotlib** | Data processing, analysis and graphs. |
| **FastAPI + WebSockets** | Web app backend; streams the live simulations to the browser. |
| **React + TypeScript** (Vite, Tailwind, Recharts) | Interactive dashboard. |

---

## Getting started

### Prerequisites (Windows)

| Requirement | Notes |
| --- | --- |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Installs Python 3.13 and all Python packages. |
| [SUMO](https://sumo.dlr.de/docs/Installing/index.html) 1.24 | Add SUMO's `bin` folder to `PATH` so that `sumo --version` works. |
| [Node.js](https://nodejs.org/) 22.12 or newer | For the web dashboard. |

No GPU is needed.

### Install

```powershell
git clone https://github.com/Vikasyk/Adaptive-Traffic-Signal-Control-Using-Deep-Q--Learning.git
cd Adaptive-Traffic-Signal-Control-Using-Deep-Q--Learning
uv python install 3.13
uv sync --locked
uv pip install --python .venv\Scripts\python.exe -r webapp\backend\requirements.txt
```

### Run the web application

```powershell
.\start_webapp.ps1
```

The script:

1. checks Python, SUMO and the trained model;
2. installs the frontend packages the first time;
3. starts the backend (port **8000**) and the frontend (port **5173**);
4. opens **http://localhost:5173** in your browser.

If a port is busy, it uses the next free one and prints the URLs. Add `-NoBrowser` to start without opening a browser. API documentation is at `http://localhost:8000/docs`.

To stop the web application:

```powershell
.\stop_webapp.ps1
```

This stops only the processes the start script launched, including their SUMO simulations. Logs are written to `webapp/logs/`.

> If PowerShell blocks the scripts, run `powershell -ExecutionPolicy Bypass -File .\start_webapp.ps1`.

---

## Train, test and reproduce the results

The dashboard uses `model/run-01/trained_model.pt`. Save new training runs under a different folder so that this model stays available.

```powershell
# Train a new model (100 episodes, about 1 hour on a laptop CPU)
uv run --no-sync tlcs train --out-path model/my-run

# Quick 3-episode training run, to check that everything works
uv run --no-sync tlcs train --out-path model/quick-run --settings-file settings/quick_training_settings.yaml

# Test a trained model on one unseen traffic seed
uv run --no-sync tlcs test --model-path model/run-01 --settings-file settings/quick_testing_settings.yaml

# Re-run the full comparison of the six controllers (90 runs)
uv run --no-sync python paper/evaluate.py --model-path model/run-01 --out paper/results/reproduced/results.csv

# Actuated controller with a 5 s minimum green (15 runs)
uv run --no-sync python paper/sensitivity_actuated.py

# Rebuild the figures from the results
uv run --no-sync python paper/make_figures.py --model-path model/run-01
```

> Run training, testing and evaluation **one at a time**: they share the route file `intersection/episode_routes.rou.xml`.

The supporting scripts in [`paper/`](paper/):

- [`baselines.py`](paper/baselines.py) builds the Webster and actuated controllers.
- [`tune_actuated.py`](paper/tune_actuated.py) tunes the actuated controller on training traffic only.
- [`analyze_policy.py`](paper/analyze_policy.py) analyses how each controller uses its green time.

---

## Project structure

```
├── src/tlcs/                 ANN model, DQN agent, training/testing CLI, SUMO environment, traffic generator
│   ├── model.py              the neural network (80 → 5×400 → 4)
│   ├── agent.py              action choice and learning from stored experience
│   ├── env.py                SUMO environment: state, reward, signal control
│   ├── generator.py          random traffic generation
│   └── main.py / cli.py      training and testing commands
├── intersection/             SUMO road network and configuration
├── settings/                 training and testing settings (full and quick)
├── model/run-01/             trained model, its settings and training curves
├── webapp/
│   ├── backend/              FastAPI app, live simulation engine, WebSocket stream, tests
│   └── frontend/             React + TypeScript dashboard
├── media/                    images used in this README
├── start_webapp.ps1          start the web application
└── stop_webapp.ps1           stop the web application
```

---

## Testing

The tests need SUMO, the trained model and the saved results.

```powershell
.\.venv\Scripts\python.exe -m pytest webapp\backend\tests -v
npm --prefix webapp/frontend ci
npm --prefix webapp/frontend run build
```

The backend tests check that:

- the live engine reproduces `paper/results/results.csv` exactly for the same seed and traffic level;
- the ANN's chosen actions match its highest scores;
- pause, speed and reset work correctly, and reset closes both SUMO processes;
- the WebSocket stream works;
- no model or result file is changed.

---

## Limitations

- **Simulation only:** all results come from SUMO, not from real roads or real traffic data.
- **Small scope:** one four-way intersection and one trained model (a single training run).
- **Fixed green length:** the ANN always gives 10 s of green, so it cannot end a green early when the queue clears. This is its main disadvantage against the actuated controller.
- **Perfect sensing:** the ANN sees exact vehicle positions; real detectors are less precise.
- **Training as originally implemented:** the training settings were taken from the original implementation without tuning, and it has no separate target network.

## Future work

- Let the ANN choose shorter or variable green times.
- Add a target network and other DQN improvements for more stable training.
- Train several models to measure how consistent the results are.
- Test with realistic daily traffic patterns and noisy sensor data.
- Extend to several connected intersections.

---

## References

1. F. V. Webster, "Traffic signal settings," Road Research Technical Paper No. 39, Road Research Laboratory, London, 1958.
2. P. Varaiya, "Max pressure control of a network of signalized intersections," *Transportation Research Part C*, vol. 36, pp. 177–195, 2013.
3. V. Mnih *et al.*, "Human-level control through deep reinforcement learning," *Nature*, vol. 518, pp. 529–533, 2015. doi: [10.1038/nature14236](https://doi.org/10.1038/nature14236)
4. W. Genders and S. Razavi, "Using a deep reinforcement learning agent for traffic signal control," arXiv:[1611.01142](https://arxiv.org/abs/1611.01142), 2016.
5. L. Li, Y. Lv and F.-Y. Wang, "Traffic signal timing via deep reinforcement learning," *IEEE/CAA J. Autom. Sinica*, vol. 3, no. 3, pp. 247–254, 2016. doi: [10.1109/JAS.2016.7508798](https://doi.org/10.1109/JAS.2016.7508798)
6. A. Vidali, L. Crociani, G. Vizzari and S. Bandini, "A deep reinforcement learning approach to adaptive traffic lights management," in *Proc. WOA 2019*, CEUR-WS vol. 2404, pp. 42–50, 2019. [PDF](https://ceur-ws.org/Vol-2404/paper07.pdf)
7. L. Zhang *et al.*, "Expression might be enough: Representing pressure and demand for reinforcement learning based traffic signal control," in *Proc. ICML*, PMLR vol. 162, pp. 26645–26654, 2022.
8. H. Wei, G. Zheng, H. Yao and Z. Li, "IntelliLight: A reinforcement learning approach for intelligent traffic light control," in *Proc. ACM SIGKDD*, pp. 2496–2505, 2018. doi: [10.1145/3219819.3220096](https://doi.org/10.1145/3219819.3220096)
9. G. Zheng *et al.*, "Learning phase competition for traffic signal control," in *Proc. ACM CIKM*, pp. 1963–1972, 2019. doi: [10.1145/3357384.3357900](https://doi.org/10.1145/3357384.3357900)
10. P. A. Lopez *et al.*, "Microscopic traffic simulation using SUMO," in *Proc. IEEE ITSC*, pp. 2575–2582, 2018. doi: [10.1109/ITSC.2018.8569938](https://doi.org/10.1109/ITSC.2018.8569938)
11. A. Paszke *et al.*, "PyTorch: An imperative style, high-performance deep learning library," in *NeurIPS 32*, pp. 8024–8035, 2019.
12. A. Vidali, *Deep-QLearning-Agent-for-Traffic-Signal-Control*, GitHub repository. https://github.com/AndreaVidali/Deep-QLearning-Agent-for-Traffic-Signal-Control

---



