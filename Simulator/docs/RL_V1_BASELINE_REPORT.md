# Start01 Reinforcement Learning Baseline (`start01-rl-v1`)

This report documents the frozen `Start01` neural baseline (`M4` & `M5-Start01`), including exact network specifications, training progression across **6,423,200 matches**, one-time `--final` split evaluation, Unity desktop integration, and architectural motivation for `HolobotNet-v2`.

---

## 1. Model & Network Specification (`start01-rl-v1`)

* **Algorithm**: Invalid-Action-Masked Clipped **Proximal Policy Optimization (PPO)** with **Generalized Advantage Estimation (GAE)**.
* **Reward Structure**: Sparse terminal match outcome only (`+1.0` win, `-1.0` loss, `0.0` draw; `0.0` on all intermediate decisions).
* **Hyperparameters**: Discount $\gamma = 0.995$, GAE $\lambda = 0.95$, PPO clip $\epsilon = 0.2$, value loss weight $0.5$, entropy bonus $0.01$, Adam learning rate $3 \times 10^{-4}$ ($\beta_1 = 0.9, \beta_2 = 0.999$), global gradient-norm clip $0.5$, rollout batch $16$ complete matches ($4$ deals $\times 4$ deck/turn-order conditions), $4$ epochs per update, minibatch size $128$ decisions.
* **Network Architecture (`71,825` trainable parameters)**:
  1. **Input Layer (`1,039` floats in `[0, 1]`)**: Player-relative imperfect-information observation encoding turn/phase flags, active effect context, own/opponent stage slots (`Center`, `Collab`, `Back1..6` one-hot over the 23 Start01 card IDs + HP, damage, rested, turn-entry/Bloom flags, White/Green Cheer counts), Archive card counts, private hand card counts, up to 5 private inspected cards, sequential prompt path, and current legal-action mask (`80` booleans).
  2. **Shared Hidden Trunk (`64` units)**:
     $$\mathbf{h} = \tanh(\mathbf{W}\mathbf{x} + \mathbf{b}), \qquad \mathbf{W} \in \mathbb{R}^{1039 \times 64},\ \mathbf{b} \in \mathbb{R}^{64}$$
  3. **Masked Policy Head / Actor (`80` tokens)**:
     $$\mathbf{z} = \mathbf{W}_{\pi}\mathbf{h} + \mathbf{b}_{\pi} \in \mathbb{R}^{80}, \qquad \pi(a \mid s) = \text{Softmax}\big(\text{mask}(\mathbf{z}, -\infty)\big)$$
     covering `35` action/effect kinds, `23` printed Start01 card IDs, `8` board zones, and `14` option tokens (`keep`, `redraw`, `face1..6`, `art0/art1`, `finish_take`, etc.). Compound engine decisions are factored into sequential sub-choices via `rl/choices.py`, auto-advancing single-option steps.
  4. **Value Head / Critic (`1` scalar)**:
     $$V(s) = \mathbf{w}_v^\top \mathbf{h} + b_v \in \mathbb{R}$$
  * **Parameter Breakdown**: $(1039 \times 64 + 64) + (64 \times 80 + 80) + (64 \times 1 + 1) = 66{,}560 + 5{,}200 + 65 = \mathbf{71{,}825}$.

---

## 2. Training Progression (`0 → 6,423,200` Matches)

Validation is measured greedily on `100` paired games (`25` deals from `seed 100000+` $\times 4$ seat/first-player conditions) against:
* **Frozen Rule Bots**: `AzkiPolicy` when learner plays Sora (`A`), and `SoraTransferPolicy` when learner plays AZKi (`B`). In direct rule-bot head-to-head (`AZKI_OSHI_REVIEW.md`, 600 paired games), `AzkiPolicy` wins **61.5%** and `SoraTransferPolicy` wins **38.5%** (so `50/100` represents aggregate parity with both specialized heuristic bots).
* **Held-out Historical PPO Checkpoints**: frozen `360k` (`heldout_360k`) and frozen `900k` (`match_900000.npz`).

| Stage & Curriculum | Match Range | Validation Mean vs Rules | Peak vs Rules | Mean vs `360k` | Mean vs `900k` |
| --- | --- | ---: | ---: | ---: | ---: |
| **Stage 1 (`start01`)**: 100% vs Rule Bots | `400 – 1,000,000` | `0 → 38.0 / 100` | `46 / 100` (`@900k`) | — | — |
| **Stage 2 (`selfplay_pilot_1m/mixed`)**: 50% Rules / 25% `340k` / 25% Recent | `1,000,000 – 1,520,000` | `~34.5 / 100` | `41 / 100` | `~83 / 100` | `~64 / 100` |
| **Stage 3 (`rule75_recent25`)**: 75% Rules / 25% Recent (`4k` refresh) | `1,480,000 – 2,260,000` | `39.78 / 100` | `49 / 100` (`@1.86M`) | `84.22 / 100` | `66.15 / 100` |
| **Stage 3 (cont.)** | `2,280,000 – 3,060,000` | `44.50 / 100` | `58 / 100` (`@3.02M`) | `86.18 / 100` | `68.05 / 100` |
| **Stage 3 (cont.)** | `3,080,000 – 5,060,000` | `49.53 / 100` | `60 / 100` (`@3.36M`) | `87.46 / 100` | `69.65 / 100` |
| **Stage 3 (Peak Window)** | `5,080,000 – 6,260,000` | **`52.82 / 100`** | **`64 / 100` (`@5.48M`)** | **`88.43 / 100`** | **`72.48 / 100`** |
| **Stage 3 (Tail Plateau)** | `6,280,000 – 6,420,000` | `51.62 / 100` | `55 / 100` (`@6.32M`) | `87.62 / 100` | `73.25 / 100` |

Full 312-evaluation curve data: [training_curve_0_to_6420k.json](evidence/rl_v1_final_5480k/training_curve_0_to_6420k.json).

---

## 3. Selected Checkpoint & One-Time `400`-Game `--final` Evaluation

Following the protocol in [RL_START.md](RL_START.md), we selected the top validation checkpoint **`match_5480000.npz`** (`5,480,000` training matches, validation score `64/100` vs rules, `91/100` vs `360k`, `76/100` vs `900k`; SHA-256 `a19e21080fbdfabf492e9da779c07bbb7a62b18667127c26d90491ab229bae70`) and evaluated it **once** on the untouched **`--final` split (`seed 500000–500099`, 400 games = 100 paired deals $\times$ 4 conditions)** with full state-invariant auditing (`audit=True`):

| Opponent on `400` Final-Split Games (`seed 500000+`) | `A_first_A` (Sora 1st) | `A_first_B` (Sora 2nd) | `B_first_A` (AZKi 2nd) | `B_first_B` (AZKi 1st) | Total Wins | Win Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Frozen Rule Bots (`AzkiPolicy` / `SoraTransfer`)** | `44 / 100` | `32 / 100` | `51 / 100` | `71 / 100` | **`198 / 400`** | **`49.50%`** |
| **Frozen `360k` PPO (`heldout_360k.npz`)** | `81 / 100` | `77 / 100` | `82 / 100` | `97 / 100` | **`337 / 400`** | **`84.25%`** |
| **Frozen `900k` PPO (`match_900000.npz`)** | `65 / 100` | `53 / 100` | `66 / 100` | `75 / 100` | **`259 / 400`** | **`64.75%`** |
| **Frozen `1.00M` PPO (`start_1m.npz`)** | `75 / 100` | `60 / 100` | `74 / 100` | `80 / 100` | **`289 / 400`** | **`72.25%`** |

* **Invariant & Privacy Audit**: `0` engine invariant violations and `0` draws/timeouts across all `1,600` audited final-split games.
* **Key Scientific Takeaway**:
  1. Despite zero domain heuristics and sparse terminal-only rewards (`+1 / -1`), a compact `71.8K`-parameter single-layer MLP trained with `75%` rule-bot + `25%` recent self-play reaches **statistical parity (`49.5%`, Sora `38.0%` vs benchmark `38.5%`, AZKi `61.0%` vs benchmark `61.5%`)** against the two deck-specialized expert rule bots, while decisively defeating earlier `360k` (`84.25%`), `900k` (`64.75%`), and `1.00M` (`72.25%`) neural checkpoints.
  2. Comparing the `100`-game validation peak (`64%`) against the `400`-game final split (`49.5%`, matching the broader `3.1M–6.4M` window mean of `~50–53%`) confirms that the single `64`-unit `tanh` bottleneck with card-ID one-hot inputs saturates around parity — directly motivating the transition to **`HolobotNet-v2` (Entity-Set Transformer + Pointer Policy Network + Card-Semantic Encodings)** for multi-deck `hBP10` scaling.

Raw per-match trace hashes and summaries: [docs/evidence/rl_v1_final_5480k/](evidence/rl_v1_final_5480k/).

---

## 4. Unity Desktop Integration

The frozen checkpoint is staged at `Simulator/data/start01/ppo_v1_5480k.npz` and exposed through:
* `Simulator/examples/ppo_policy.py` (`PPOPolicy` — pure Python stdlib float32 inference requiring no NumPy inside Unity's bundled `Tools/Python` interpreter, verified bit-for-bit identical in action choices to `rl.ppo.FrozenBot` in `tests/test_rl.py`).
* `Simulator/desktop_bridge.py` (`policy="ppo"`) and `Assets/Scripts/MatchTable.cs` (**Rematch options → Play vs PPO neural bot (5.48M)**).
* `Assets/Editor/WindowsBuild.cs` (packages `Simulator/rl` and `Simulator/data/start01/ppo_v1_5480k.npz` into standalone `Builds/Windows/Holobot.exe`).
