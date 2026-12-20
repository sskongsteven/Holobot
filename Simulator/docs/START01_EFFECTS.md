# Start01 effects

Use `rules_mode="start01"` with `CardCatalog.load(effects_enabled=True)`. The two decks share 23 different card definitions. The table covers the 25 printed effect and rule entries. Ordinary printed Arts use the existing cost and damage calculation.

## Implemented card text

| Card and entry | Effect during play |
| --- | --- |
| hSD01-001 Sora, regular Oshi | Pay 1 Holo Power to reattach a stage Cheer once per turn. Choosing its current Holomem leaves it there. |
| hSD01-001 Sora, SP Oshi | Pay 2 Holo Power once per game. Swap the opposing Center with a chosen Back Holomem if possible. Give the current white Center +50 Arts for the turn, including when the swap cannot happen. |
| hSD01-002 AZKi, regular Oshi | Once per turn, pay 3 Holo Power before rolling for a Holomem ability. Declare a number from 1 to 6. Record the natural roll and use the declared result. |
| hSD01-002 AZKi, SP Oshi | Once per game, pay 3 Holo Power and send any number of archived Cheer to one green Holomem. The player may stop after any selection. |
| hSD01-004 Sora, Collab | Give the current Center +20 Arts for the turn. |
| hSD01-006 Sora, second Art and Buzz rule | Add 50 damage if an AZKi is on the player's stage. When this Buzz goes Down, it costs two Life. |
| hSD01-007 IRyS, Collab | Privately inspect Holo Power, reveal one to hand, then place a chosen hand card face down in Holo Power. |
| hSD01-009 AZKi, Collab | Optionally roll. On 1–4 send the top Cheer to a Back Holomem if possible. On 1 the Collab Holomem may then move to an empty Back position. |
| hSD01-011 AZKi, first Art | With Sora on the player's stage, send the top Cheer to a chosen Holomem before damage. |
| hSD01-011 AZKi, second Art | Optionally roll. An odd result gives +50 damage, with another +50 on 1. |
| hSD01-012 Iofi, Collab | Optionally send one archived white or green Cheer to the Center. |
| hSD01-013 SorAZ, first Art and name rule | Optionally roll. Odd sends the top Cheer to SorAZ, even draws a card. SorAZ also has the names Sora and AZKi for all name checks, including Bloom and searches. |
| hSD01-014 Kanata and hSD01-015 Koyori, Spot rules | Each Spot can enter the stage and cannot Bloom. |
| hSD01-015 Koyori, Collab | Sora at Center draws one. AZKi at Center receives the top Cheer. Both clauses resolve with SorAZ at Center. |
| hSD01-016 Nodoka | Draw three, or as many as remain. LIMITED. |
| hSD01-017 Manager | Requires another card in hand. Shuffle the rest of the hand into the deck, then draw five or as many as remain. LIMITED. |
| hSD01-018 Sub PC | Privately inspect the top five. Reveal up to one LIMITED Support to hand and put the remainder at the bottom in the player's chosen order. |
| hSD01-019 Great PC | Archive a stage Cheer as the cost. Search for a non-Buzz 1st or 2nd Holomem, reveal a selected card to hand and shuffle even if none is selected. LIMITED. |
| hSD01-020 Listeners | Requires an archived Cheer to play. Roll once. On 3–6, send one archived Cheer to a chosen Holomem. AZKi's regular skill applies only to Holomem abilities. |
| hSD01-021 First Gravity | Requires at most six other cards in hand. Inspect the top four, reveal any number of Sora or AZKi Holomem to hand and order the rest at the bottom. LIMITED. |
| hY01-001 white Cheer and hY02-001 green Cheer | Each follows its attached Holomem during a stage move. Archive the selected Cheer for a Baton Pass cost, or all attached Cheer when the Holomem leaves the stage. |

LIMITED Support is unavailable on the starting player's first turn and is limited to one per turn after that. Oshi costs come from the supplied JSON and spend the most recently placed Holo Power first. Temporary Arts increases stay with the affected Holomem through stage moves and Bloom and expire at turn end.

## Validation and scope

`tests/test_start01_effects.py` drives the normal game action interface from controlled positions. It exercises each effect family, checks privacy and verifies that rejected choices preserve the state and RNG. Seeds 0–19 reached a winner and exercised 18 of the 19 active entries. Sora's SP skill is covered by a separate test with a resting Back target and another position with no swap available. The other six entries are persistent rules about Buzz, names, Spot and Cheer.

The standard-library demonstration policy chooses A to start. The saved seed-42 public trace and a 42, 46, 42 replay check make it possible to distinguish a repeatable outcome from an accidental win. This delivery covers the two deck lists. Other expansions, general trigger scheduling and policy evaluation are outside this milestone.

## Rule references

The supplied v1.9.0 reference covers hidden zones and Holo Power (4.1 and 4.15), shuffle, draw and inspection (5.6–5.11), Bloom and movement (5.14–5.21), dice (5.24), Main actions, Support and Collab (8), choosing hidden cards (10.7.2.3), Down and Life (11), Oshi skills and Arts (12), and LIMITED (13.2). The stable IDs above identify the card text in the supplied catalogue. [Comprehensive rules v1.9.0](https://hololive-official-cardgame.com/wp-content/themes/tcg/assets/img/rule/whole_rule_ver190.pdf) · [Official card list and card FAQs](https://hololive-official-cardgame.com/cardlist/)
