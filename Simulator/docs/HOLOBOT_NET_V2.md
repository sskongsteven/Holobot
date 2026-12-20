# HolobotNet-v2 & Modular Multi-Deck Engine (`holobot-rl-v2`)

This document specifies the **Step 2 (`M5b` Foundation)** upgrade:
1. **Modular Simulator Lifecycle Hooks** ([engine/effect_registry.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/engine/effect_registry.py)) supporting modern `hBP10` constructed-deck mechanics without breaking `Start01` deterministic parity.
2. **`HolobotNet-v2`** ([rl_v2/network.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/rl_v2/network.py)), a **Card-Pool-Agnostic Entity-Set Transformer + Pointer Action-Scoring Actor-Critic** in PyTorch capable of representing the **entire open-ended hOCG card pool (`1,322+` existing cards + `hBP10` and future sets)** with **zero weight-shape changes** as new decks are added.
3. **Multi-Worker PFSP League Trainer** ([rl_v2/league_train.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/rl_v2/league_train.py)) supporting parallel CPU rollout workers and anti-forgetting league self-play.

---

## 1. Architecture Comparison: `v1` (Baseline MLP) vs `HolobotNet-v2`

| Component | `start01-rl-v1` (Baseline) | `holobot-rl-v2` (`HolobotNet-v2`) |
| --- | --- | --- |
| **Framework** | NumPy single-thread CPU | PyTorch + persistent multiprocessing rollout pool |
| **Card Representation** | 23-card fixed one-hot IDs (`hSD01` + White/Green Cheer only) | **Universal 86-dim Card Schema** (all 6 Cheer colours, subtypes, stats, 27-dim effect-mechanic signature) + **Zero-Init 4096-Bucket Hash Residual** |
| **Board Representation** | Flat `1,039`-float vector | Variable-length set of **21–49 Entity Tokens** (`128` dims each: `[CLS]`, Oshis, 16 Stage slots, Archives, Hand, Inspected Pool) |
| **Backbone Network** | 1-layer `64`-unit `tanh` MLP | **3-Layer Pre-LN Transformer Encoder** (`d_model = 128`, `4` attention heads, `d_ff = 256`, `GELU`) |
| **Policy Head (Actor)** | Fixed `80`-token masked categorical head (3–4 sub-steps per attack/action) | **Card-Pool-Agnostic Pointer Scorer** over legal candidates `(kind, src_token, dst_token, 16-dim tactical delta)` (1 step per attack/action) |
| **Value Head (Critic)** | Shared `64`-unit trunk → `Linear(64, 1)` | Decoupled 2-layer MLP over `[CLS || Own_Stage_Mean || Opp_Stage_Mean]` (`384 → 128 → 1`) |
| **Trainable Parameters** | **`71,825`** (grows & breaks when cards change) | **`604,801`** (**constant** for 2 decks, 8 decks, or 2,000+ cards) |
| **Adding New Decks (`hBP10+`)** | Breaks input/output matrix shapes | **Zero tensor-shape changes**; unseen cards play immediately via structured attributes + `0` initial hash residual |
| **Training Curriculum** | Fixed rule bots or `75%` rules / `25%` single recent snapshot | **PFSP League** (Anchor bots + Self-Play + PFSP-weighted historical checkpoints + `2×` warmup boost for newly promoted decks) |

---

## 2. Mathematical Specification of `HolobotNet-v2`

### Stage A — Universal Entity Embedding
Each board entity $i \in \{0, \dots, N-1\}$ concatenates its card's universal static descriptor $\mathbf{c}_i \in [0,1]^{86}$ ([rl_v2/card_encoder.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/rl_v2/card_encoder.py)) with its 42-dim runtime zone/tactical vector $\mathbf{s}_i \in [0,1]^{42}$ ([rl_v2/encoding.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/rl_v2/encoding.py)), plus a deterministic `blake2b` hash residual $b_i \in \{0, \dots, 4095\}$ initialized to **exact zeros**:

$$\mathbf{x}_i^{(0)} = \text{LayerNorm}\Big(\mathbf{W}_e [\mathbf{c}_i \,\|\, \mathbf{s}_i] + \mathbf{b}_e + \mathbf{W}_h \,\mathbf{E}_{\text{hash}}[b_i]\Big) \in \mathbb{R}^{128}$$

Because $\mathbf{E}_{\text{hash}}$ starts at $\mathbf{0}$, a brand-new `hBP10` card introduced mid-training experiences **zero random initialization noise** on its first match and transfers learned combat, Cheer-colour, Bloom, and Buzz-Life semantics immediately.

### Stage B — Entity-Set Pre-LN Transformer
The token sequence $\mathbf{X}^{(0)} \in \mathbb{R}^{N \times 128}$ passes through $L = 3$ Pre-LayerNorm Multi-Head Self-Attention blocks ($H = 4$ heads, head dim $32$, FFN dim $256$, `dropout = 0.0` to preserve exact on-policy PPO probability ratios):

$$\mathbf{H} = \text{LayerNorm}\big(\text{TransformerEncoder}(\mathbf{X}^{(0)})\big) \in \mathbb{R}^{N \times 128}$$

Fixed anchor token indices (`0`: `[CLS]`, `1..2`: Oshis, `3..10`: Own Stage, `11..18`: Opponent Stage, `19..20`: Archives, `21+`: Hand & Inspected Pool) enable $O(1)$ pointer gathering.

### Stage C — Pointer Candidate Policy & Board-Pooled Critic
For each legal candidate $m \in \{1, \dots, M\}$ with action type $k_m$, source entity $\text{src}(m)$, target entity $\text{dst}(m)$, and 16-dim tactical delta $\boldsymbol{\phi}_m$ (projected damage, lethal-KO flag, Buzz 2-Life flag, Cheer Art-unlock indicator):

$$\mathbf{f}_m = \mathbf{W}_{\text{cls}}\mathbf{h}_0 + \mathbf{W}_{\text{src}}\mathbf{h}_{\text{src}(m)} + \mathbf{W}_{\text{dst}}\mathbf{h}_{\text{dst}(m)} + \mathbf{E}_{\text{kind}}[k_m] + \mathbf{W}_{\text{ctx}}\boldsymbol{\phi}_m$$

$$z_m = \mathbf{w}_s^\top \text{GELU}\big(\mathbf{W}_m \text{GELU}(\mathbf{f}_m)\big), \qquad \pi(a_m \mid s) = \frac{\exp(z_m)}{\sum_{j=1}^M \exp(z_j)}$$

Value estimation pools global and bilateral stage summaries:

$$V(s) = \text{MLP}_v\Big(\big[\mathbf{h}_0 \,\|\, \bar{\mathbf{h}}_{\text{own\_stage}} \,\|\, \bar{\mathbf{h}}_{\text{opp\_stage}}\big]\Big) \in \mathbb{R}$$

---

## 3. Modular Engine Hooks for `hBP10` Constructed Decks

[engine/effect_registry.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/engine/effect_registry.py), [engine/start01_effects.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/engine/start01_effects.py), [engine/game.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/engine/game.py), and [engine/catalog.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/engine/catalog.py) now support:
1. **`[Debut]` (`on_deploy`) & `[Bloom]` (`on_bloom`) Trigger Queue**: Automatically fires registered entry effects upon stage deployment or Bloom without altering `Start01` cards.
2. **Attachable Supports (`Tool`, `Mascot`, `Fan`)**: Enforces default per-host attachment limits (max 1 `Tool`, max 1 `Mascot`, stackable `Fan`), dynamic `extra_hp` synchronization (`sync_stage_hp`), outgoing/incoming Art modifiers, separation from Cheer payment, and full stack archival on Down.
3. **`[Gift]` Continuous Passives & Turn Shields**: Registered `art_damage_mod`, `damage_taken_mod`, and `hp_mod` hooks plus `add_shield()` damage reduction.
4. **Oshi `Stage Skill` (`stage_skill`)**: Once-per-turn Holo Power skill activation alongside normal Oshi and once-per-game SP Oshi skills.
5. **Non-Art / Bench Effect Damage (`deal_effect_damage`)**: Applies effect damage to any stage slot (`Center`, `Collab`, `Back1..6`), processes immediate Down + defeat checks, and safely queues defender `attach_life` choices after effect completion.

---

## 4. Running `HolobotNet-v2` League Training

From the project root (`Holobot_Unity_Start01`):

```powershell
.\Train_League_V2.cmd 20000
```

Or directly from `Simulator` with custom worker/evaluation settings:

```powershell
.\.venv-rl\Scripts\python.exe -u -m rl_v2.league_train --matches 20000 --run runs\league_v2 --workers 6 --batch-matches 32 --eval-every 4000 --league-every 4000 --resume
```

### Workflow Next Week When Adding Your 6 `hBP10` Decks
1. **Automated Import & Unbound-Effect Audit** ([rl_v2/deck_importer.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/rl_v2/deck_importer.py)):
   ```powershell
   .\.venv-rl\Scripts\python.exe -m rl_v2.deck_importer path\to\my_hbp10_deck.json --data-dir data\hbp10 --slug hbp10_deck1
   ```
   This converts `holoDelta` / JSON decklists + `cardData.json` (and any new `hBP10` card specs via `--extra-cards`) into `CardCatalog` format and prints the exact list of `unbound_effects` needing `@register_effect(...)` handlers.
2. **Implement Missing Handlers & Run the 4-Gate Promotion Audit**:
   ```powershell
   .\.venv-rl\Scripts\python.exe -m rl_v2.deck_importer path\to\my_hbp10_deck.json --data-dir data\hbp10 --slug hbp10_deck1 --audit
   ```
   Verifies Catalog schema (Gate 1), 100% Effect-Registry coverage (Gate 2), multi-seed `GenericHeuristicPolicy` invariant fuzz (Gate 3), and zero-resize `HolobotNet-v2` full-match compatibility (Gate 4).
3. **Hot-Promote into Continuous Training & Export to Unity**:
   Resume `runs\league_v2\latest.pt` — `PFSPLeagueScheduler` gives newly promoted decks a `2×` warmup boost for their first `50,000` games, spars Start01 games against both Rule Bots and `PPO-v1 (5.48M)`, and automatically exports new validation-best checkpoints to `data/start01/ppo_v2_latest.npz` for offline Unity play (`policy="ppo_v2"`, [examples/ppo_v2_policy.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/examples/ppo_v2_policy.py)).
   *(Optional ablation)*: Run `python -m rl_v2.distill_from_v1` ([rl_v2/distill_from_v1.py](file:///d:/Holobot_AN/Holobot_Unity_Start01/Simulator/rl_v2/distill_from_v1.py)) to compare Teacher-Student distillation from `PPO-v1 (5.48M)` against tabula-rasa `HolobotNet-v2` self-play.
