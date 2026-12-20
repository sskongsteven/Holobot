# Choosing a search target and a Bloom host

Choose **Rematch options → Play vs Bloom-aware bot**. The opponent builds on Defensive. It can keep a card in hand when an ordinary Bloom would weaken the attack, and the defensive comparison can still select a protective Bloom or Baton Pass.

Great PC archives one stage Cheer and searches for one non-Buzz 1st or 2nd. The bot compares legal payments by the Arts they leave available. If every payment breaks a projected winning attack, it can keep the Support in hand. After paying, it evaluates eligible search targets on the resulting board. At an actual Bloom decision it compares the engine’s legal physical card and host pairs again.

The bot evaluates which Center and Collab Arts can take Life now, including a possible ready Back entering a free Collab. It checks names, Bloom level, remaining HP and this turn’s deployment and Bloom timing. For the next own turn it compares the Arts that White and Green would each unlock, assuming the host survives and receives the regular Cheer. Both colours receive equal weight when the Cheer deck has cards. Future opposing plays and hidden draws are uncertain. The bot discounts bench and delayed plans, and gives a spare copy less value when it already holds the same card.

Two controlled tests illustrate the choice. A one-Green AZKi Debut can find and Bloom a playable 1st to take the final Life immediately. In a different position, an AZKi 1st with two Green can Bloom to AZKi 2nd and have its three-Cheer Art payable with either next colour. A separate test searches SorAZ when it can bridge a Sora host to an already held AZKi 2nd.

## Match results

Seeds 7200–7299 ran twice each with the policy assignments reversed. Sora takes the first turn under the shared setup policy. Bloom-aware won 22 and lost 78 as Sora, and won 92 and lost eight as AZKi. The combined result is 114 wins and 86 losses against Defensive. This measures these policies on the two supplied Start01 decks.

| Effect and bot | Cards picked | Used for a Bloom | Used an Art | Helped take Life |
| --- | ---: | ---: | ---: | ---: |
| Great PC · Bloom-aware | 297 | 256 (86.2%) | 126 (42.4%) | 81 (27.3%) |
| Great PC · Defensive | 286 | 171 (59.8%) | 101 (35.3%) | 52 (18.2%) |
| First Gravity · Bloom-aware | 363 | 93 (25.6%) | 32 (8.8%) | 15 (4.1%) |
| First Gravity · Defensive | 372 | 128 (34.4%) | 54 (14.5%) | 21 (5.6%) |

Great PC offers a choice among individual evolved holomem. First Gravity inspects four and can take multiple eligible Sora or AZKi holomem, including Debuts. Both bots take every eligible card from First Gravity. Several can compete for the same host. The First Gravity figures declined across all three measures. A Debut deployed directly can attack but cannot itself be played as a Bloom. Each percentage uses all picked holomem for that effect and policy as its denominator.

Each pick is followed from selection until the end of the owner’s next turn, game end, or the physical copy leaving hand and stage after an action. A Bloom means that copy was played onto a host. An Art means that copy was the attacker. A Life contribution means that copy damaged the same opposing holomem on the turn it went Down, and the opponent subsequently lost at least one Life from that Down. Two attackers can both earn credit. An attack ending a match through an empty stage can earn an Art without a Life transfer. The percentages measure what happened during play and do not establish what would have happened for another pick from the same position.

In seed 7200 with Bloom-aware playing AZKi, the Great PC pick on turn 8 was AZKi 2nd. The selected copy Bloomed, attacked and helped take Life within the window. In seed 7201 with the same seats, the turn 6 SorAZ pick did all three as a 1st.

## Reproduce

Run from the Simulator folder. The report contains every pick and one action hash per match. A separate run of the first three seeds, in both seats, reproduced all six match records. The full suite covers both desktop seats, duplicate copies, shared contributions to a Down, illegal Bloom timing, search payment and compatible hosts.

```sh
python -m unittest discover -s tests -v
python -m examples.compare_bloom --start 7200 --seeds 100 --output bloom_results.json
```

[Per-match evidence and search outcomes](evidence/bloom_matches.json)
