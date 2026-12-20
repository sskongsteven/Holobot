# Turn order and Sora’s regular Oshi skill

To try the revised Sora, play **human AZKi** and select **Rematch options → Play vs Sora transfer bot**. This opponent uses the Limited Support policy when controlling AZKi. The two deck lists and the human player's legal choices are shared with the earlier release.

## Does starting order explain Sora’s losses?

Limited Support controlled both decks. Seeds 9000–9099 ran twice, reversing the legal first-player choice on each seed. The draw piles and Cheer piles matched before setup in every pair. Mulligans, draws and later random events can diverge as the games progress.

| Starting deck | Deck measured | Wins | Took first Life | Median own turn of first payable Art | Performances with no payable Art |
| --- | --- | ---: | ---: | ---: | ---: |
| Sora | Sora | 6/100 | 44/100 | 2 | 65/673 (9.7%) |
| Sora | AZKi | 94/100 | 56/100 | 1 | 9/767 (1.2%) |
| AZKi | Sora | 6/100 | 17/100 | 1 | 79/684 (11.5%) |
| AZKi | AZKi | 94/100 | 83/100 | 2 | 10/678 (1.5%) |

Reversing the starter flipped the winner on 12 pairs, with six flips in each direction. The flip changed when the decks attacked and who took the first Life. AZKi's overall advantage under this policy persisted in both starting orders.

Art availability is sampled when a played Performance starts, using the engine’s legal attacks. The starter’s skipped first Performance is excluded. Life is credited to the opponent of the player whose Life card was actually transferred. A terminal Down with no Life transfer does not count as first Life. Each match record also contains the global turn of first Art availability and any missing first Art or first Life.

## What the Cheer replays showed

In both starting orders on the first ten diagnostic seeds, every Sora regular Oshi activation was replayed through the end of that turn. Each fork preserved the position and RNG state. The alternatives were every legal physical Cheer and destination, including staying on its current host after paying, and holding the skill for the entire turn without paying. Subsequent decisions used the original policies. The evaluator checked the chosen branch against the actual turn’s Life and terminal result.

There were 132 activations and 2,635 branches. On 25 activations a different choice took more Life that turn. Fifteen of those could improve simply by holding. No alternative exposed a missed same-turn match win. On seed 9001, Sora first, transferring a Back Cheer to Collab on turn 5 took one Life instead of zero. On turn 7 the original Collab-to-Center transfer took one Life. Keeping that Cheer where it was allowed two Life.

The revised Sora checks a proposed transfer on both hosts, applying the actual Cheer colour. It evaluates the payable attacks of Center and Collab together and considers a ready Back entering an empty Collab. It prioritises a visible win, then Life, then damage. For a damage-only improvement it discounts the one-Holo-Power cost, with a larger discount when payment would spend the second Power needed for its unused SP. When immediate attacks tie, it compares both hosts’ Arts after the possible next Cheer. It can leave the original attachments and save the activation. The model uses the acting seat’s observation. It does not predict every chance effect or future opponent play.

Imposing the revised transfer or hold choice on the original 132 snapshots and continuing with the original bot improved 24 positions, reduced Life taken in zero and left one missed opportunity. These replays measure the decision at that position, before the policies produce different game histories.

## Fresh matched games

The policy was then evaluated on seeds 9200–9299, each with both starting orders. AZKi always used Limited Support. A third Sora policy held its regular skill throughout, which tests how much simply keeping Cheer and Holo Power helps. Each cell below uses the same deals as the cells beside it.

| Sora policy | Sora wins going first | Sora wins going second | Total Sora wins | Regular uses | SP uses |
| --- | ---: | ---: | ---: | ---: | ---: |
| Limited Support | 7/100 | 3/100 | 10/200 | 1,412 | 0 |
| Always hold regular | 35/100 | 24/100 | 59/200 | 0 | 189 |
| Selective transfer | 52/100 | 36/100 | 88/200 | 241 | 187 |

Holding improved Sora’s results while also keeping the original attachments in place. Selective movement added a further 29 wins in aggregate over holding. Sora had no payable Art in 124/1,346 played Performances with the original policy, 25/1,250 with always-hold, and 7/1,235 with selective movement. These comparisons apply to these Start01 decks and policies. Preserving Power, access to SP and changes to the board interact during a match.

## Reproduction

From the Simulator folder, run the following commands. The output records each seed, starting order, shuffle fingerprint, action hash, first Life, Art availability, skill use and audited branches. The first three fresh seeds with selective transfers, in both starting orders, reproduced their complete records on a second run.

```sh
python -m unittest discover -s tests -v
python -m examples.compare_turn_order --start 9000 --output diagnosis.json
python -m examples.compare_turn_order --start 9200 --output limited.json
python -m examples.compare_turn_order --start 9200 --sora-policy hold --audit 0 --output hold.json
python -m examples.compare_turn_order --start 9200 --sora-policy transfer --output transfer.json
```

[Diagnosis](evidence/turn_order.json) · [Fresh baseline](evidence/limited_fresh.json) · [Always hold](evidence/hold_fresh.json) · [Selective transfer](evidence/transfer_fresh.json)
