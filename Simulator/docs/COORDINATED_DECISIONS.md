# Planning Cheer and Collab together

The Coordinated bot uses the Collab-aware bot's actual Main-phase ranking when evaluating regular Cheer placement. It placed 96–104 against the Collab-aware bot on 100 fresh deck-swapped seeds. Unity offers it under **Rematch options → Play vs Coordinated bot**. The Cheer-aware bot still starts the first match.

## What the bot sees

For each legal recipient, the bot adds the revealed Cheer to a temporary copy of that member's visible attachments. It evaluates the ready Back members with the same function used for an actual Collab. It ranks projected knockouts and damage to the opposing front row, accounting for payable Arts, public bonuses, colour advantage and Tokino Sora's +20 Center bonus on entering Collab. Equal projections are resolved with the existing Cheer preferences. With an occupied Collab it scores the existing front row without triggering an entry effect. With no ready Back it scores Center.

The match log names the proposed Back zone. When Main reaches the real Collab decision, the bot evaluates the current board again. A deployment, Bloom or other effect can change the best choice. Future deck order and the opponent's private hand do not enter the decision. The rule applies to regular Cheer placement. Life and effect-driven Cheer transfers follow the existing policy.

## Replay audit

We reproduced both seat assignments on ten consecutive seeds (3000–3009) from the previous head-to-head. All 20 full action hashes matched. Across 178 regular Cheer decisions we tried each legal placement and continued both bots through the end of the turn. In 177 turns a Back member could be predicted during Cheer and a member actually entered Collab. The physical-card count treats a Bloom in the same zone as a new card. The zone count tracks a change in Back slot.

| Outcome in the same recorded positions | Collab-aware | Coordinated |
|---|---:|---:|
| Predicted a different physical card | 60/177 | 48/177 |
| Predicted a different Back zone | 30/177 | 19/177 |
| Additional payable Art options available across alternative branches | 28 | 28 |
| Additional Art uses possible across alternative branches | 22 | 22 |
| Additional opposing knockouts possible across alternative branches | 10 | 10 |

In the original 60 physical-card mismatches, trying a different Cheer recipient opened more payable Arts in 10 turns, produced more Art uses in seven, and secured more knockouts in four. These counts can overlap. Some changes of plan occur because the board developed favourably. A mismatch alone does not establish a mistake.

The revised rule changed the Cheer recipient in six of the 178 positions. For an example where only the forecast changed, see AZKi on seed 3000, turn 2. Both versions attached Cheer to Center. The old forecast named Back1. The shared rule predicted Back2, which entered Collab. Both branches used one Art for 50 damage.

## Fresh matches

Each of seeds 4000–4099 was played twice with the decks swapped between policies.

| Coordinated bot deck | Wins | Losses | Draws |
|---|---:|---:|---:|
| Sora | 16 | 84 | 0 |
| AZKi | 80 | 20 | 0 |
| Both | 96 | 104 | 0 |

| All 200 games | Collab-aware | Coordinated |
|---|---:|---:|
| Different physical card than forecast | 518/1726 (30.0%) | 443/1723 (25.7%) |
| Different Back zone than forecast | 232/1726 (13.4%) | 158/1723 (9.2%) |
| Arts executed | 2118 | 2120 |
| Opposing knockouts | 748 | 740 |

For seeds 4000–4004 we also evaluated every legal Cheer recipient on both bots' actual turns. Each bot had 94 decisions with multiple legal placements in these ten games.

| Opportunities missed in those 94 decisions per bot | Collab-aware | Coordinated |
|---|---:|---:|
| Payable Art options at the first Performance decision | 13 | 11 |
| Art uses through the end of the turn | 12 | 10 |
| Opposing knockouts through the end of the turn | 6 | 5 |

For each metric, a missed opportunity is the difference between the chosen branch and the best alternative for that metric. A payable Art option is a distinct legal attacker-and-Art pair, counted once regardless of how many targets it can hit. The best branch can differ by metric. Each branch starts with the same cards and randomness and continues with the bots' normal decisions. Only this offline audit copies the full game. The fresh-match numbers compare the situations each bot reached, while the earlier replay audit compares the same starting positions.

## Reproduce

From the Simulator folder, run the following using Python 3.10 or newer. The match data includes per-game outcomes, metrics and action hashes. The replay data includes the Cheer recipient, forecast and each alternative branch's actual Collab, payable Arts, attacks, damage and knockouts.

```sh
python examples/review_coordination.py --with-revision --output coordination_replays.json
python examples/compare_coordination.py --start-seed 4000 --seeds 100 --audit-seeds 5 --output coordination_matches.json
```

[Replay branches](evidence/coordination_replays.json) · [Head-to-head games and totals](evidence/coordination_matches.json)
