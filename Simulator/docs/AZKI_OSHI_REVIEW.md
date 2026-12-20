# AZKi Oshi decisions and the Start01 benchmark

Select **Rematch options → Play vs AZKi Oshi bot**. Choose human Sora to face AZKi. With human AZKi, the same menu entry plays the established Sora transfer policy.

## When AZKi spends Holo Power

For AZKi 2nd’s Destiny Art, the bot compares natural bonus damage of 0, 50 and 100 with the guaranteed 100 from declaring 1. It accounts for the target’s remaining HP, a Buzz’s two Life, ending the match, and a remaining Center or Collab attack. When the declaration secures a better projected Life or win outcome than the weakest natural result and matches the strongest, AZKi pays three Power. When ordinary attacks already secure the same Down, it keeps the Power. It rolls naturally for AZKi’s Map Collab and SorAZ’s Art.

During Main, when its existing action ordering reaches the once-per-match SP, AZKi compares its current attack plan with a plan after spending three Power and recovering the archived Cheer onto each legal green host. It looks for a winning attack, more Life taken, or a material gain in useful damage and next-turn Art access. The future estimate weights a Center, Collab or Back host by its expected access to an attack. Hidden draws can change what becomes available. SP activation during Main and declaration at a roll remain separate decisions.

## Replay evidence

We replayed 60 baseline games (seeds 11000–11029 with both starting orders). We sampled at most the first eligible decision per effect in each game, for 91 positions. Each alternative started with the same position and random generator state. The six natural faces were given equal weight. Each declared face was tested once since it replaces the natural result. SP alternatives were spending immediately or holding through that Main, varying the first applicable roll that turn. We followed play through Sora’s reply to the start of AZKi’s next Performance, or match end. For readiness, a surviving position needed a legal attacking Art. The branches from one position share a deal.

| Decision | Positions | Average Life taken / lost, natural or hold | Average Life taken / lost, declare 1 or use SP |
|---|---:|---:|---:|
| Destiny Art | 19 | 0.64 / 0.80 | 1.05 / 0.47 |
| SorAZ Art | 8 | 0.25 / 0.38 | 0.25 / 0.38 |
| Map Collab | 4 | 0.25 / 1.00 | 0.00 / 1.00 |
| SP recovery | 60 | 0.57 / 0.78 | 0.63 / 0.80 |

On seed 11000 with Sora going first, AZKi reached the turn-14 Destiny roll with four Power. Declaring 1 won immediately. Natural faces 1, 3 and 5 took one Life with no reply loss. Faces 2, 4 and 6 took none and cost AZKi one Life on the reply. Across the SP positions, both spending and holding allowed an Art next turn in 59 of 60 positions. The small Map and SorAZ samples offer limited evidence for unusual board states. [Branch records](evidence/azki_review.json)

## Frozen opponents and full matches

The reference policies for Start01 are Sora transfer on the Sora seat and AZKi Oshi on the AZKi seat (desktop identifier `azki`). The prior AZKi reference is Limited Support. Both AZKi policies played the same fixed Sora transfer opponent with matching opening deck orders and both starting orders. Scores count AZKi wins.

| Seeds | Starting player | Previous AZKi | Revised AZKi |
|---|---|---:|---:|
| 11200–11299 | Sora | 48/100 | 54/100 |
| 11200–11299 | AZKi | 63/100 | 72/100 |
| 11500–11699 | Sora | 94/200 | 110/200 |
| 11500–11699 | AZKi | 125/200 | 133/200 |
| All | Both | 330/600 | 369/600 |

On matched deals, 63 previous losses became wins and 24 wins became losses. The combined improvement was 6.5 percentage points. This benchmark measures strength against Sora transfer on these two decks. Keep these evaluation seeds out of training and reserve fresh deals for final agent evaluation. Historical reference code and raw match traces are included in this release.

[Initial baseline](evidence/azki_base.json) · [Initial revision](evidence/azki_new.json) · [Confirmation baseline](evidence/azki_confirm_base.json) · [Confirmation revision](evidence/azki_confirm_new.json)

From the Simulator directory, this command reproduces the revised confirmation set. Omit the variant flag for the historical baseline.

```sh
python -m examples.compare_azki --start 11500 --seeds 200 --audit 0 --variant --workers 4 --output azki_confirmation.json
```
