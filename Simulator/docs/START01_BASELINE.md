# Start01 policy baseline

The original Unity bot won 91 of 100 games against a seeded random legal-action policy. Both policies played each deck once for each seed from 1000 through 1049. The starting decks were Sora (seat A) and AZKi (seat B).

| Current bot | Games | Wins | Losses | Draws | Mean turns |
|---|---:|---:|---:|---:|---:|
| Both decks | 100 | 91 | 9 | 0 | 21.45 |
| Sora | 50 | 41 | 9 | 0 | 23.30 |
| AZKi | 50 | 50 | 0 | 0 | 19.60 |
| Went first | 54 | 47 | 7 | 0 | 22.72 |
| Went second | 46 | 44 | 2 | 0 | 19.96 |

All nine losses came with Sora. The turn-order breakdown reflects the choices made during setup. This experiment measures performance against the random opponent with these two Start01 decks.

## Reproduce the comparison

From the Simulator folder, run the following with Python 3.10 or newer.

```sh
python examples/compare_start01_policies.py --start-seed 1000 --seeds 50 --json-out baseline.json
```

The random policy selects uniformly among the engine's legal action rows. For choices that require multiple cards, it samples eligible cards without replacement. For a deck inspection, it also samples the number of cards to take and shuffles the remaining order. Its random stream is seeded separately from the shuffled game. The current bot uses the desktop demo policy and its normal card scoring. The engine checks card conservation and state invariants at the end of every game.

The bundled evidence records each match's seed, deck assignment, first player, outcome, end reason, turn count, decision count and action-sequence hash. Repeating the full comparison produced identical JSON. [Match results](evidence/start01_baseline.json)
