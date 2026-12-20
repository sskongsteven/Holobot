# Defensive Baton Pass and Bloom

Select **Rematch options → Play vs Defensive bot**. This opponent builds on Life-aware’s Cheer, Collab and attack choices.

The bot checks an evolved Center when the opposing board shows a possible Down. It weighs the current attack sequence, the Life that each side could take, the replacement’s Arts and the Cheer left on the retreated member. An immediate winning attack takes priority. When two Baton payments preserve the same attack readiness, the bot favours the one that leaves more payable damage across the possible next Cheer colours. For example, keeping two Green on AZKi 2nd lets either White or Green complete its three-Cheer Art.

The reply forecast checks the surviving opposing Center, possible promotions, one new Collab and at most one regular Cheer shared between attackers. It includes Sora’s affordable SP pull, AZKi’s declaration and selected visible damage bonuses. A retreated member stays Back for the rest of that turn unless entering Collab can finish the match. The forecast uses visible stage cards and the acting player’s hand. Hidden draws, Life attachments, supports, newly deployed attackers and chance effects can change the actual reply.

The bot considers only Blooms and Baton destinations offered by the engine. In Start01, Sora Buzz 1st and AZKi 2nd have different names. A legal SorAZ Bloom can cover Sora Buzz and later receive AZKi 2nd. Damage carries through both Blooms. At 130 damage or more, SorAZ’s printed 130 HP makes that first step illegal. A Down with a non-Buzz top card has a one-Life payout. The regression test plays both Blooms on different turns, then downs the final 2nd with the original Buzz underneath.

## Deck-swapped comparison

Seeds 6000–6099 were played from both seats against Life-aware. Sora went first in these runs under the existing setup policy. Each row gives results from the Defensive bot’s perspective.

| Deck | Wins | Losses |
| --- | ---: | ---: |
| Sora | 13 | 87 |
| AZKi | 88 | 12 |
| Both | 101 | 99 |

Across the 200 matches the bot used Baton Pass 64 times with an ordinary 1st at Center, 43 times with a 2nd, and 27 times with Buzz. It chose a defensive Center Bloom 54 times over an ordinary 1st and four times over Buzz. These counts describe choices. They do not measure Life saved.

## Replaying the same position

For the first ten seeds in both seats, the comparison forks the first differing defensive Baton or Bloom decision per turn. The branches share the board, hidden cards and RNG state at the fork. One branch uses Defensive. The other uses Life-aware for the rest of that turn. Both play through the opponent’s reply or game end. Diverging actions can consume randomness differently. Life counts below measure cards actually removed, including terminal turns.

Across 11 such positions, Defensive lost less Life five times and the same amount six times. It lost eight Life in total against 14 on the Life-aware branches, and took three opposing Life against five. The samples come from selected decision points and describe the immediate trade.

| Seed and turn | What happened by the end of the reply |
| --- | --- |
| 6001, AZKi, turn 8 | Passing a Buzz took one Life and lost one. Life-aware took zero and lost two. |
| 6000, Sora, turn 11 | Passing an ordinary AZKi 2nd dealt 50 damage and lost one Life. Life-aware dealt 100 and lost two, ending the match. |
| 6002, Sora, turn 11 | Passing a Buzz dealt 20 damage and took zero Life. Life-aware dealt 130 and took one. Both lost one Life. |

## Reproduce

From the Simulator folder, run the following commands. The comparison uses the Python standard library. The evidence contains one action hash per match and both outcomes for each audited decision. Six repeated matches on seeds 6000–6002 reproduced the recorded hashes and branch results.

```sh
python -m unittest discover -s tests -v
python -m examples.compare_defense --start 6000 --seeds 100 --audit 10 --output defense_results.json
```

[Individual matches and replay branches](evidence/defensive_matches.json)
