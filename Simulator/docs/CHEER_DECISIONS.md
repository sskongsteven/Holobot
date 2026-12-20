# Cheer placement review

On 50 fresh, paired seeds the revised bot won 53 of 100 games against the previous Unity bot. Both bots used the same rules, decks and policy for every decision except placement of the regular, face-up Cheer during the Cheer step.

## What the nine Sora losses showed

The original bot counted attached Cheer and often favoured Center. We replayed its nine losses to the random opponent and matched the original action hash for every game. Each time Sora had multiple legal recipients in the ordinary Cheer step, we copied the game and random policy state and tried each recipient. Both original policies then played out the rest of that turn.

Across 130 decisions, a different recipient produced more total Art damage that turn in 20 cases across six games. On seed 1025, turn 17, the original bot gave Green Cheer to Center and dealt zero damage. Giving it to Back2 paid for Art 1. That member entered Collab and dealt 60. These branches measure the effect on the current turn. Whether that move would win the whole match is a separate question.

## What the new bot does

The bot reads the revealed colour, public onstage cards and their attached Cheer. It compares which Arts Center and Collab could pay for after each legal placement, counting both specific colour requirements and generic costs. If Collab is empty, it projects which ready Back member the existing Collab policy would send forward. Resting members and the starting player's skipped first Performance contribute no immediate damage. The calculation uses printed damage and the current board. Bloom, subsequent card effects and other Main-phase changes can alter the result.

Where projected damage is tied, it favours progress towards a stronger Art and uses the original placement to break a remaining tie. Unity adds a short explanation beside the public attachment event in the match log. Life, effect-driven transfers and other decisions still use their existing policies.

Applying the revised choice at each of the same 130 recorded positions produced more damage that turn in nine branches, the same damage in 120, and less damage in one. The new policy uses the player's observation. Only the offline replay audit copies the full game.

## Fresh head-to-head matches

Seeds 2000–2049 each ran twice. The revised bot played Sora once and AZKi once on each seed, with the previous bot in the other seat.

| Revised bot deck | Games | Wins | Losses | Mean turns |
|---|---:|---:|---:|---:|
| Sora | 50 | 13 | 37 | 21.78 |
| AZKi | 50 | 40 | 10 | 20.26 |
| Both | 100 | 53 | 47 | 21.02 |

There were no draws. The revised bot won both games on eight seeds, split 37 pairs, and lost both games on five seeds. This is a small lead on this sample. The earlier 91/100 benchmark used a random opponent, so the two win rates answer different questions.

## Reproduction

From the Simulator folder, use Python 3.10 or newer. The review writes its per-position results to docs/evidence/sora_cheer_review.json. The comparison includes individual results, changed-placement counts and complete action-sequence hashes. A repeat produced identical match data.

```sh
python examples/review_sora_cheer.py
python examples/compare_cheer_versions.py --start-seed 2000 --seeds 50 --json-out cheer_head_to_head.json
```

[Replay branches](evidence/sora_cheer_review.json) · [Head-to-head matches](evidence/cheer_head_to_head.json)
