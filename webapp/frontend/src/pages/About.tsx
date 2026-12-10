import { ExternalLink } from "lucide-react";

const ARCH = [
  ["React frontend", "Canvas intersection renderer, live charts, controls"],
  ["FastAPI backend", "REST control + WebSocket stream (≤ 25 frames/s)"],
  ["Simulation worker", "one thread, steps both SUMO instances in lock-step"],
  ["SUMO × 2 (TraCI)", "fixed-time instance · ANN instance · same route file"],
  ["Trained DQN", "model/run-01/trained_model.pt, PyTorch CPU inference"],
];

export function About() {
  return (
    <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]">
      <div className="card prose-sm p-6">
        <h1 className="mb-1 text-xl font-bold text-white">TrafficFlow AI: Adaptive Traffic Signal Control with a Deep Q-Network</h1>
        <p className="!text-muted">An interactive comparison of fixed-time and ANN-based signal control on a simulated four-way intersection.</p>

        <h3>Problem statement</h3>
        <p>
          Fixed-time traffic signals repeat the same cycle regardless of how many vehicles are waiting. When arrivals vary,
          green time is wasted on empty approaches while queues grow on others. This raises delay, fuel use and emissions.
        </p>

        <h3>Objectives</h3>
        <ul>
          <li>Train an artificial neural network (a Deep Q-Network) to choose signal phases from the observed traffic state.</li>
          <li>Compare it fairly with fixed-time controllers under identical, reproducible traffic demand.</li>
          <li>Make the network's inputs, outputs and decisions visible and explainable.</li>
        </ul>

        <h3>Methodology</h3>
        <ul>
          <li><b>Environment:</b> an isolated four-way intersection in SUMO. Four 750 m approaches with 4 lanes each: three for through/right traffic and one left-turn lane.</li>
          <li><b>State:</b> 80 binary cells. Each of 8 lane groups is split into 10 cells, short near the stop line and long far away.</li>
          <li><b>Actions:</b> 4 green phases (NS, NS-left, EW, EW-left), each held 10 s, with a 4 s yellow whenever the phase changes.</li>
          <li><b>Reward:</b> the reduction in total accumulated waiting time of vehicles on the incoming roads.</li>
          <li><b>Learning:</b> DQN with experience replay, 100 episodes of 1,000 vehicles, about 60 minutes on a laptop CPU.</li>
        </ul>

        <h3>Where the training data came from</h3>
        <p>
          The ANN was trained through interaction with a SUMO traffic simulation environment. The training experiences were
          generated from simulated traffic states, actions, rewards and subsequent states, not from an external real-world
          labelled dataset. Every episode's demand comes from the project's route generator: departure times follow a Weibull
          distribution (shape 2) over the episode, 75% of vehicles go straight and 25% turn. A random seed fixes each scenario.
        </p>

        <h3>SUMO and deep reinforcement learning</h3>
        <p>
          SUMO (Simulation of Urban MObility) is an open-source microscopic simulator. It moves every vehicle individually
          using car-following and lane-changing models. Python controls it step by step through the TraCI interface. In deep
          reinforcement learning an agent repeatedly observes a state, takes an action and receives a reward. A neural network
          learns to predict which action leads to the highest long-term reward.
        </p>

        <h3>Evaluation methodology</h3>
        <p>
          The paper experiments (Performance Analysis page) used five random seeds that were not used in training, at three
          demand levels (600, 1,000 and 1,500 vehicles). They compared the DQN with three equal-green fixed cycles of 10, 20
          and 30 s, Webster timings and a detector-actuated signal. The detector-actuated signal had the lowest mean
          stopped time per vehicle at all three loads. Live Simulation compares the DQN with a selected equal-green cycle.
          One route file is generated per run and loaded by two independent SUMO
          processes, so both controllers face exactly the same vehicles, departure times and routes. A backend test confirms that
          live runs reproduce the stored paper results exactly for the same seed and load.
        </p>

        <h3>Limitations</h3>
        <ul>
          <li>Results are for simulated traffic only. They are not verified performance on real city roads.</li>
          <li>One isolated intersection, one vehicle type, no pedestrians, no coordination with neighbouring signals.</li>
          <li>The DQN has no target network or double Q-learning, and comes from a single training run.</li>
          <li>The baseline results depend on the timing and detector parameters tested at this junction.</li>
          <li>The state assumes perfect vehicle detection in every cell.</li>
          <li>The agent was trained on 90-minute episodes. Shorter durations in the live app compress the same demand profile.</li>
        </ul>
      </div>

      <div className="space-y-4">
        <div className="card p-5">
          <h2 className="mb-3 font-semibold">System architecture</h2>
          <div className="space-y-2">
            {ARCH.map(([t, d], i) => (
              <div key={t}>
                <div className="rounded-lg border border-line bg-panel-2/60 px-3 py-2">
                  <div className="text-[13px] font-semibold text-cyan-200">{t}</div>
                  <div className="text-[12px] text-muted">{d}</div>
                </div>
                {i < ARCH.length - 1 && <div className="mx-auto h-3 w-px bg-line" />}
              </div>
            ))}
          </div>
        </div>
        <div className="card p-5 text-[13px] text-slate-300">
          <h2 className="mb-2 font-semibold text-white">ANN concepts used</h2>
          <p className="leading-relaxed">
            Multi-layer perceptron, ReLU activation, forward propagation, Q-value regression with mean squared error,
            backpropagation, Adam optimisation, experience replay, Bellman targets and ε-greedy exploration. See the ANN Model page.
          </p>
        </div>
        <div className="card p-5 text-[13px] text-slate-300">
          <h2 className="mb-2 font-semibold text-white">Attribution</h2>
          <p className="leading-relaxed">
            The DQN agent, SUMO environment and route generator come from the open-source project by Andrea Vidali (MIT
            licence), based on A. Vidali et al., "A Deep Reinforcement Learning Approach to Adaptive Traffic Lights
            Management," WOA 2019. The model was retrained locally (model/run-01). This web application, the live comparison
            engine and the evaluation scripts were added in this project.
          </p>
          <a className="mt-3 inline-flex items-center gap-1.5 text-cyan-300 hover:underline" href="https://github.com/AndreaVidali/Deep-QLearning-Agent-for-Traffic-Signal-Control" target="_blank" rel="noreferrer">
            Original repository <ExternalLink size={13} />
          </a>
        </div>
      </div>
    </div>
  );
}
