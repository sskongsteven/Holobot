# Limited Support timing

Choose **Rematch options → Play vs Limited Support bot**. This opponent builds on Bloom-aware and compares the four Limited Supports in the two supplied Start01 lists. It can defer spending the Limited and reconsider after another Main action. When it sees a winning Art sequence it moves to Performance, or makes the Collab needed to set it up.

| Choice | What the bot evaluates |
| --- | --- |
| Great PC | Compare legal Cheer payments. Estimate the chance of finding a compatible non-Buzz 1st or 2nd and the Arts available after payment. Rank actual search targets after paying. |
| First Gravity | Estimate eligible holomem in four cards. With a thin stage, also value the chance to find a compatible Debut and 1st together. Take every eligible card on resolution. |
| Manager | Weigh the options being shuffled back against drawing up to five from the refreshed deck. A stranded 2nd can be easier to give up than a playable Bloom. |
| Nodoka | Value up to three draws while retaining the current hand. Drawing out the deck carries a penalty. |
| Hold | Preserve the Limited when the expected gain is small or when a visible attack already finishes the match. |

The policy subtracts its own hand, public archive and visible stage cards from the registered main-deck counts. It treats unknown deck and Holo Power locations as exchangeable. It uses sampling-without-replacement probabilities for draws, overlapping Sora/AZKi names and Great PC availability. Printed card values are heuristic estimates from compatible hosts, Cheer, Life pressure, stage space and duplicates. Known private ordering from earlier looks and future opponent choices are outside this forecast. Only the offline evaluator clones full positions.

## Paired matches

The same 100 new seeds, 8100–8199, were played once with each assignment of policies to decks. Sora went first under the shared setup policy. Both decks favoured the new policy by three wins in this sample. The overall margin is small.

| Deck | Limited Support wins | Bloom-aware wins with the same deck |
| --- | ---: | ---: |
| Sora | 11/100 | 8/100 |
| AZKi | 92/100 | 89/100 |
| Both | 103/200 | 97/200 |

## Replaying each legal choice

For seeds 8100–8109 in both seats, the evaluator samples the first Main decision per match where at least two different Limited Supports are legal and the challenger would spend one or end Main. Fourteen matches supplied such a position. Every legal physical copy and Cheer payment was tried, plus holding every Limited for the rest of that turn, for 61 branches. Every branch starts with the same hidden cards and RNG state as its alternatives. Different actions may consume randomness differently.

After the first decision, both policies play normally, subject to the hold restriction. Each branch stops at game end or at the start of the acting player’s next Performance, after their next Main. Life counts measure actual changes in both Life areas. A payable Art means at least one legal attack at that Performance.

| Branch across the 14 positions | Opposing Life taken | Own Life lost | Next Performance with a legal Art |
| --- | ---: | ---: | ---: |
| Bot’s choice | 6 | 5 | 14/14 |
| Hold for the turn | 3 | 10 | 14/14 |

On seed 8100, Sora’s turn 3 Nodoka took one Life and lost zero. One Great PC payment matched that outcome, while the other payment and holding both took zero and lost one. On seed 8109, Sora’s turn 5 Manager took zero and lost one. First Gravity and holding both took zero and lost zero. All these lines had a payable Art at the next Performance. The 14 positions are a selected, short-horizon sample.

## Reproduce

Run from the Simulator folder. The evidence records every seed, seat, action hash, Support usage and all sampled alternatives. Repeating the first three seeds from both seats reproduced all six full result records, including their branches.

```sh
python -m unittest discover -s tests -v
python -m examples.compare_limited --start 8100 --seeds 100 --audit 10 --output limited_results.json
```

[Per-match results and replay branches](evidence/limited_matches.json)
