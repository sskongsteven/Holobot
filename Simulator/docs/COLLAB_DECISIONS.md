# Collab decisions in Start01

The Cheer-aware bot remains the default Unity opponent. The optional Collab-aware bot went 151–149 against it over 150 fresh seeds played from both seats. In Unity, choose **Rematch options → Play vs Collab-aware bot** to start a match with the same seed and human deck.

## Comparison with random decisions

Both versions used the original seeds 1000–1049, both decks and the same random opponent. The Cheer-aware bot gained two wins and lost one game previously won.

| Bot | Sora wins / games | AZKi wins / games | Overall wins / games |
|---|---:|---:|---:|
| Original Holobot | 41/50 | 50/50 | 91/100 |
| Cheer-aware Holobot | 42/50 | 50/50 | 92/100 |

## Sora replay review

We selected ten consecutive games from the previous head-to-head series, seeds 2000–2009, with Cheer-aware Sora facing original AZKi. All ten action sequences matched their recorded hashes. For each of the 109 decisions with multiple legal Back members, we copied the position and played each possible Collab through the end of the turn using the same continuation policies. Each branch records its Arts, Collab effects, damage and opposing knockouts.

In 51 positions at least one alternative increased damage. In five positions an alternative took an additional knockout. The revised rule selected a higher-damage branch in seven positions, the same damage in 101 and lower damage in one. Its choices matched the original knockout count in all 109. On seed 2001, turn 5, the revised bot chose Back3 over Back2. Back3's Collab effect raised Center's Art damage from 50 to 70.

## What changed

When choosing between legal Collab members, the optional bot compares payable Arts, current opposing HP, colour advantage, public damage bonuses and the +20 Center bonus from Tokino Sora's Collab effect. It first ranks projected knockouts, then damage up to a target’s remaining HP. Equal projections favour the existing choice. The first player's skipped Performance uses the previous rule. Other Collab effects and later Main-phase decisions can change the outcome. The public match log gives the reason for a ranked choice.

Only the Collab decision changes. Both policies use the same Cheer placement, including the previous estimate of which member might enter Collab. This isolates the effect of changing the actual Collab decision.

## Head-to-head results

The table gives wins and losses from the Collab-aware bot's perspective. Both policies played both decks at each seed.

| Fresh seeds | As Sora | As AZKi | Both decks |
|---|---:|---:|---:|
| 3000–3049 | 6–44 | 45–5 | 51–49 |
| 3100–3199 | 10–90 | 90–10 | 100–100 |
| Combined | 16–134 | 135–15 | 151–149 |

The second set used the same rule without tuning. Neither series produced a draw. The near-even results justify offering this as an experimental opponent.

## Reproduce

Run from the Simulator folder with Python 3.10 or later.

```sh
python examples/compare_start01_policies.py --policy cheer --start-seed 1000 --seeds 50 --json-out cheer_vs_random.json
python examples/review_collab.py
python examples/compare_cheer_versions.py --change collab --start-seed 3000 --seeds 50 --json-out collab_head_to_head.json
python examples/compare_cheer_versions.py --change collab --start-seed 3100 --seeds 100 --json-out collab_confirmation.json
```

[Random opponent](evidence/cheer_vs_random.json) · [Replay branches](evidence/sora_collab_review.json) · [First head-to-head](evidence/collab_head_to_head.json) · [Confirmation games](evidence/collab_confirmation.json)
