# Start01 reinforcement learning

Open a terminal in the extracted project folder containing `Train_Start01.cmd`. On Windows use a standard 64-bit Python installation with the `py` launcher (Python 3.12 recommended). The first launch uses the internet to install NumPy and Gymnasium into a project-local virtual environment. Training uses the CPU and runs offline. Unity can stay closed.

## First local run

```powershell
.\Train_Start01.cmd 400
```

This checks the environment, trains a fresh agent through 400 completed matches, then runs 100 validation matches. Read the four rows under `summary` in `Simulator/runs/start01/validation_400.json`. A is Sora, B is AZKi. The first letter is the learner's deck. The letter after `first` names the player who takes the first turn. Each row covers 25 games. The 100 games share 25 distinct deals across four conditions.

To continue the same agent through **10,000 total training matches**, run the next command. The launcher detects the checkpoint and reuses the original optimizer and random-generator state.

```powershell
.\Train_Start01.cmd 10000
```

Press Ctrl+C to stop a run. Restart with the same target. Every completed training batch is saved to `Simulator/runs/start01/latest.npz`. An interruption during a batch repeats at most 16 matches. Separate snapshots are saved every 400 matches and at each requested stopping point. Start a separate experiment with a different `--run` directory using the commands below. Targets aligned to 16 preserve the same batch boundaries across stops.

## What to share

Send the four win/draw counts, the number of training matches, and the name of the checkpoint. For a surprising result, include the deal seed, learner deck and starting player from the matching row. The policy is greedy at evaluation, so these settings and the same checkpoint identify a replay. A split contains repeated deals across deck and starting order. Compare checkpoints on the same rows. Use the validation split to choose a checkpoint, then use the final split once to measure that selection.

## Direct commands

From `Simulator`, with `rl/requirements.txt` installed in the chosen Python environment:

```sh
python -m unittest tests.test_rl -v
python -m rl.train --matches 400 --run runs/start01
python -m rl.evaluate runs/start01/latest.npz --matches 100 --output validation_400.json
python -m rl.train --matches 10000 --run runs/start01 --resume
python -m rl.evaluate runs/start01/latest.npz --matches 100 --output validation_10000.json
```

To try the bundled 32-match sample checkpoint with eight validation games:

```sh
python -m rl.evaluate rl_sample/match_000032.npz --matches 8 --output sample_evaluation.json
```

To evaluate a selected checkpoint on 400 fresh final games, add `--final --matches 400` to the evaluation command and choose a new output filename. The final split is reserved for after checkpoint selection.

## Decisions and learning

A match uses the same Start01 engine as Unity. A shared policy can play either deck. Each deal runs in all four combinations of learning deck and starting player. The opponent is the frozen AZKi Oshi policy when the learner plays Sora, or Sora Transfer when the learner plays AZKi. The experiment assigns the starting player through the engine's setup action.

The observation includes the learner's hand, visible stage, archives, zone counts, public effect state and the learner's private inspection when a card grants one. It is a fixed-size, player-relative vector. It summarizes the current decision and does not model memory of the full event history. The legal-action mask covers 80 stable choices, such as attack, a printed card or a board position. Compound decisions are split into choices of card, source, target, payment or order. Equivalent copies of a printed card share a menu choice. The engine still receives a specific legal physical card. Single-option steps advance automatically. A defender can receive a Life decision during the other player's turn.

The NumPy trainer implements clipped PPO with a 64-unit tanh hidden layer shared by the actor and critic, a masked categorical policy, GAE, Adam and gradient clipping. It assigns +1 for a win, −1 for a loss, 0 for a draw, and 0 on intermediate decisions. It batches 16 complete matches per update, uses four epochs with minibatches of 128 decisions, and saves weights, optimizer moments, match count and RNG state. Learning rate is 0.0003, clip range 0.2, entropy coefficient 0.01, discount 0.995 and GAE lambda 0.95. Sampling during training and greedy evaluation both respect the mask.

When Gymnasium is installed, training and evaluation use `rl.gym_env.Start01Env`. The same trainer can run directly against the underlying environment with NumPy alone. External agents can use `reset(seed=..., options={"seat": "A", "first": "B"})`, `step(action)` and `action_masks()`. Select legal actions from the current mask at each decision.

## Seed sets and results

| Use | Deal seeds | Purpose |
| --- | --- | --- |
| Integration pilot | 20000–20024 | 25 paired deals, four conditions per deal |
| Training | 1000000 upward | 2,500 paired deals in a 10,000-match run |
| Validation | 100000 upward | Same deals at each checkpoint |
| Final | 500000 upward | Fresh deals after checkpoint selection |

These sets exclude the historical rule-bot benchmarks. The evaluation runner bounds the split sizes to keep them disjoint. The training RNG seed defaults to 42 and is independent of the deal seeds.

| Checked here | Result |
| --- | --- |
| Uniform random legal-menu pilot | 100/100 completed, 4,627 learner decisions, 12,422 engine actions, zero wins and draws |
| Determinism | Four repeated deck/starting-order combinations matched their original terminal summaries and action trace hashes |
| PPO training smoke test | 16 matches, reload, 16 further matches. 1,447 learner decisions, 52 optimizer minibatch updates and zero training wins |
| Checkpoint validation | 0/8 wins and 0 draws, two games per condition on two fresh deals |
| Optional Gymnasium adapter | The installed environment here had NumPy only. The Windows launcher also exercises Gymnasium on the PC before training |

Pilot records include per-game seeds and action digests. Reproduce the 100-game report from `Simulator` with `python -m rl.pilot --matches 100 --workers 4 --output pilot.json`. The evidence files are `docs/evidence/rl_pilot.json` and `docs/evidence/rl_smoke_evaluation.json`.

The smoke checkpoint demonstrates a working learning loop. If early checkpoints keep scoring zero, review the win signal before spending more compute. Keep frozen-opponent evaluations when introducing self-play. Wins on validation deals across both starting orders provide the first evidence for moving to that stage.
