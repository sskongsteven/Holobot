# Timing Sora’s once-per-match SP

Select human AZKi, then **Rematch options → Play vs Sora SP timing bot**. The bot uses Sora transfer’s regular Cheer decisions and Limited Support’s AZKi policy.

## How it decides

During Main, the bot compares saving SP with each legal Back pull, including spending it solely for the white Center bonus when there is no Back target. It gives immediate winning lines priority and preserves SP when its ordinary attacks can already win. For other lines it weighs Life taken, useful damage, the attack readiness removed by a Down, and the strongest visible opposing reply from the surviving Center and possible Collab. It assigns a value to keeping SP for later. That value increases when a visible Back Buzz could be downed on Sora’s following turn under a plausible Cheer attachment. It discounts the opportunity if a non-Buzz Bloom in the opponent’s registered deck could legally cover the Buzz. The forecast assumes the projected Sora attackers survive. A hidden card, Baton Pass or a die roll can change the result.

In a controlled position, a pull can take one Life now. The opposing Buzz has 90 HP remaining and the original Sora transfer bot spends SP on the cheaper target. The SP timing bot holds: the current Center and a future Collab could reach the Buzz next turn. A separate test plays an immediate two-Life Buzz Down to a match win.

## Replay study

The original policy played seeds 10000–10039 with each deck going first. In each game the evaluator replayed the earliest legal decision where holding for that turn and at least one immediate SP line produced different attacks. Each fork starts with identical hidden state and RNG. It tries holding and every legal pull, then continues normally through the end of Sora’s following turn or game end. Holding allows Sora to use SP on that following turn. The evaluator also runs the original policy’s ordinary continuation, which can complete other Main actions before deciding. A different attacker, target, Art or damage can produce a different attack sequence.

All 80 games yielded a qualifying position. Across 319 hold/pull branches, 10 positions had an alternative better than the ordinary continuation. Results were ranked by terminal outcome, then Life taken minus Life lost. Two positions had a better hold, nine had a better pull, and one belonged to both groups. These short replays include the actual hidden cards and chance outcomes for each deal. Only the evaluator can see them. The playing bot ranks moves from its observation.

On seed 10002, AZKi first, Sora’s ordinary line took two Life and lost two by the end of Sora’s next turn. An immediate pull from Back2 took two and lost zero. On seed 10012, AZKi first, the ordinary line took two and lost one. Holding took two and lost zero.

## Fresh matches against the same AZKi

Each seed was played in both starting orders. The Sora versions faced the same Limited Support AZKi on matching initial shuffles. Both policies remained fixed across the two fresh batches.

| Sora version | First batch, Sora first | First batch, AZKi first | Confirmation, Sora first | Confirmation, AZKi first | All Sora wins |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sora transfer | 54/100 | 31/100 | 102/200 | 88/200 | 275/600 |
| Sora SP timing | 53/100 | 34/100 | 105/200 | 85/200 | 277/600 |

On the first batch, eight deals switched to Sora wins and six to Sora losses. On confirmation, eleven switched in each direction. On the first fifteen fresh seeds the earliest differing-attack replay found a better alternative in 4/29 original and 5/29 revised positions. The policies can reach different positions. Keep Sora transfer as the fixed learning benchmark and use the SP variant to provide a second opponent. A human-strength claim requires separate human matches.

## Reproduce

From the Simulator folder, run the following commands. For each fresh command, run again with `--variant` and a different output filename. The first three fresh seeds in both starting orders reproduced the complete revised match and audit records.

```sh
python -m unittest discover -s tests -v
python -m examples.compare_sp --start 10000 --seeds 40 --audit 40 --output diagnostic.json
python -m examples.compare_sp --start 10200 --seeds 100 --audit 15 --output fresh.json
python -m examples.compare_sp --start 10500 --seeds 200 --audit 0 --output confirmation.json
```

[Diagnostic replays](evidence/sp_diagnostic.json) · [First batch baseline](evidence/sp_fresh_baseline.json) · [First batch variant](evidence/sp_fresh_variant.json) · [Confirmation baseline](evidence/sp_confirm_baseline.json) · [Confirmation variant](evidence/sp_confirm_variant.json)
