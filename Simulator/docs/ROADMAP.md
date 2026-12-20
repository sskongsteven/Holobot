# Holobot milestones - 2026-11-18

| Milestone | Status | Acceptance evidence / next requirement |
| --- | --- | --- |
| M1a setup and Draw/Cheer | Retained | Prior component regressions/demos |
| M1b ordinary turn flow | Implemented in BASIC | First-turn, Reset/End, pending choices |
| M2 complete basic match | Delivered | 141 tests, seed-42 trace and 20-seed sweep |
| M3a deck/data integration | Delivered | 23 definitions, exact-deck setup, 163 tests at M3a |
| M3b selected card effects | Delivered | All 25 entries bound, full exact-deck matches, 185 tests and a 20-seed run |
| M4 baseline comparison | Delivered (`Start01`) | Progressive rule-bot ladder (`Cheer` → `AZKi Oshi` / `Sora Transfer`), 600-game paired benchmark ([AZKI_OSHI_REVIEW.md](AZKI_OSHI_REVIEW.md)) |
| M5a AI/RL (`Start01` `v1`) | Delivered | `71,825`-param masked-PPO MLP trained 6.42M matches; 5.48M checkpoint evaluated on 1,600 `--final` games & playable in Unity ([RL_V1_BASELINE_REPORT.md](RL_V1_BASELINE_REPORT.md)) |
| M5b Multi-deck Engine & `HolobotNet-v2` | Foundation Delivered | Modular `[Debut]`/`[Bloom]`/`[Gift]`/attachable-Support hooks, PyTorch Entity-Transformer + Pointer PPO & PFSP League ([HOLOBOT_NET_V2.md](HOLOBOT_NET_V2.md)); ready for 6 `hBP10` custom decks |
| M6 UI/dissertation | Unity Start01 demo + `v1` evidence ready | Expand deck selector & dissertation comparison (`MLP v1` vs `Entity-Transformer v2`) |

The next research milestone is to evaluate independent baseline policies with swapped sides, starting order and held-out seeds. The fixed demonstration policy provides a reproducible opponent and trace for development.

Professor reports should connect a demonstrated behavior with an automatic
check, a scope limit and the next acceptance criterion. BASIC is useful simulator
infrastructure, but intelligent play needs separate development and evaluation.
