# Life-aware attacks and Sora’s SP

The Life-aware opponent extends the Coordinated bot. In Unity, choose **Rematch options → Play vs Life-aware bot** to keep your deck and seed. The default opponent is Cheer-aware.

## Decision rule

At Performance, the bot ranks legal sequences of up to two Arts, one per available Center or Collab attacker. It recomputes the choice after the first Art resolves. Winning by depleting Life or clearing the last opposing stage member ranks first. Next come Life at stake (one for a regular knockout, two for Buzz, capped by Life remaining), then damage up to the target’s remaining HP. Equal evaluations favour the predecessor’s attack. Already-defeated targets and spent attackers are excluded.

For Tokino Sora’s once-per-game SP, the bot compares saving the skill with calling each legal opposing Back member to Center. It applies the +50 bonus only to its own white Center. It spends the skill when it projects an immediate win or greater Life loss and it cannot already win without spending it. Other Main-phase actions can change that assessment. A controlled engine test gives the opponent two Life, an 80-HP-remaining Buzz in Back2 and another Back member in Back1. Sora spends two Holo Power, calls Back2, and its 30-damage white Center deals 80 and wins.

The estimate uses visible stage data, public Life and Holo Power counts, legal actions, colour advantage and public Art modifiers. It recognises the AZKi condition for Sympathy and the available declared die result for Destiny Song. For an undeclared roll it uses base damage. The estimate excludes future draws and Cheer revealed by later effects. The live bot can adapt after those effects resolve. Baton Pass, Bloom searches, Cheer and Collab use their earlier decisions.

## Historical replays

Seeds 4000–4009 were replayed from both seat assignments in the previous Coordinated-versus-Collab-aware series. All 20 action hashes matched. In 153 audited Coordinated turns, the continuation search found 11 same-turn winning opportunities. The Coordinated bot took nine. From those same positions the Life-aware bot took all 11.

- Seed 4004, AZKi turn 16. Sending Center’s second Art into the opposing Collab and Collab’s first Art into the opposing Center took the last two Life. The older order of targets took one.
- Seed 4002, Sora turn 9. Destiny Song could deal 100 to a regular member with 70 HP remaining, or try to hit a Buzz with 140 HP remaining. Both bots chose the certain one Life. In the alternative replay the natural die came up 1, enough to take two Life. The live bot could not know the roll in advance.

## Fresh head-to-head

Seeds 5000–5099 each ran twice with deck assignments swapped. The opponent was the immediately preceding Coordinated bot. Both policies used the same simulator, decks and Cheer/Collab strategy.

| Life-aware bot deck | Wins | Losses |
|---|---:|---:|
| Sora | 12 | 88 |
| AZKi | 97 | 3 |
| Both | 109 | 91 |

There were no draws. The Life-aware bot won both games on 11 seeds, split 87 pairs and lost both games on two seeds. Deck choice had a large effect in this matchup.

| Across all 200 games | Life-aware | Coordinated |
|---|---:|---:|
| Opposing Life cards actually removed | 814 | 771 |
| Opposing Buzz knockouts | 49 | 46 |
| Opposing Life cards actually removed after Buzz knockouts | 93 | 86 |

A Buzz can take the last single Life. A stage-collapse victory can end a match before Life transfers. The Life totals count actual transfers in the engine log.

## Missed winning turns

We audited both bots in the first ten paired seeds (20 fresh games). We began at the first relevant attack or Sora SP decision on each side’s turn. We compared holding or spending SP, its legal Back targets, and legal orders of attackers, Arts and targets. Other decisions, including Life attachments, followed the playing policies. Each alternative began with the same random state. The audit detects opportunities under those continuations, including favourable die rolls. It does not search every earlier Main-phase play.

| Fresh replay audit | Life-aware | Coordinated |
|---|---:|---:|
| Turns audited | 147 | 150 |
| Same-turn winning opportunities found | 9 | 16 |
| Winning opportunities missed | 0 | 5 |
| Turns where an alternative knocked out more Buzz | 0 | 3 |

These are different positions reached during head-to-head play. The historical replays above provide the same-position comparison. Match files include action hashes, actual and alternative sequences, and per-game counts.

## Reproduction

From the Simulator folder with Python 3.10 or newer, run:

```sh
python examples/compare_life.py --historical --start-seed 4000 --seeds 10 --audit-seeds 10 --output life_replays.json
python examples/compare_life.py --start-seed 5000 --seeds 100 --audit-seeds 10 --output life_head_to_head.json
```

[Historical positions](evidence/life_replays.json) · [Fresh matches](evidence/life_head_to_head.json)
