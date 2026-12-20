# Earlier M3a setup-only integration

The current full-match mode is documented in [Start01 effects](START01_EFFECTS.md). This page records the earlier setup preview and its acceptance criteria.

The uploaded card data is sufficient for this integration step. It provides all
23 definitions needed by the two decks and readable card text for future effect
work. The foreign effectList subset is incomplete and depends on its original
engine; it is not executable Holobot logic.

## Architecture and API

JSON definitions -> explicit CardCatalog adapter -> fresh Card instances ->
PlayerSide -> the existing Game controller. The legacy database remains separate.
The adapter uses Python's standard library; it needs no pip installation.

```python
from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.deck_validator import validate_and_prepare_deck
from engine.player_side import PlayerSide
from engine.game import Game

catalog = CardCatalog.load()

def player(pid, name):
    document = catalog.load_deck(DEFAULT_DATA_DIR / 'decks' / f'start01_{name}.json')
    oshi, main, cheers, valid, message = validate_and_prepare_deck(document, catalog=catalog)
    if not valid:
        raise ValueError(message)
    return PlayerSide(pid, name, oshi, main, cheers)

game = Game(player('A', 'sora'), player('B', 'azki'), seed=42,
            rules_mode='setup_preview')
game.start()
```

Use the demo for the full action-driving loop. It checks game_over and the
FIRST_TURN_PENDING boundary. The latter is not a completed match: winner is null,
no turn has started, and all subsequent player actions are rejected.

CardCatalog.definition(), effect() and raw_card() return detached copies. Card
also copies metadata so edits to one runtime card do not change another copy,
the catalogue or a later match. The source_selector values remain uninterpreted
printing selectors; runtime IDs are newly allocated, unique within each player.

The loader rejects duplicate JSON keys, unsupported schema versions, missing
cards, broken effect references, inconsistent datasets and executable effect
claims. Deck validation rejects malformed quantities (including booleans),
duplicate rows, wrong zone types, wrong totals and ordinary four-copy violations
before creating Card instances. Default limits follow the existing rulebook
baseline sections 6.1.2-4; text exceptions in 6.1.5 are not implemented.

## Metadata mapping

| Project field | Existing runtime field |
| --- | --- |
| card_id | Card.number |
| name_ja | name list |
| colors | White/Green/etc. strings; colorless -> COLORLESS |
| hp, life | hp, life integers |
| debut / 1st / 2nd / spot | level 0 / 1 / 2 / -1 |
| is_buzz | buzz flag |
| baton_pass_cost | baton_pass_cost |
| art cost entries | W/G/B/R/P/Y/N string; N means generic cost |
| base_damage | arts[index].damage |
| color_bonus | advantage and advantageAmount |
| effect_ids / effect definitions | retained metadata; no execution |
| limited / support_subtype | limited / supportType |
| Oshi holo_power_cost | skill_cost / spskill_cost and skills metadata |

Art arrays map to zero-based runtime indices. The source art ID remains in the
runtime metadata. The corrected 60 and 100 base damage values remain separate
from pending conditional bonuses. Mixed-color SorAZ retains both colors; its
name-alias effect is retained as text but not applied by this integration.

## What can run now

- Exact Sora and AZKi setup with all Support cards retained in their deck/hand.
- Existing shuffling, mulligans, Center/Back placement and Life allocation.
- Seeded reproducibility, physical-card conservation and private observations.
- The original M2 BASIC match with its original character-only deck.

What cannot run yet: full turns using these exact Support-containing decks,
Support/Oshi actions, collab/Arts text, or a general effect/choice resolver.
No Support cards are removed or replaced to manufacture a playable exact-deck
match. No M2 scope restrictions are silently relaxed. JSON execution_ready and
all 25 implementation statuses remain unchanged.

## Verification

163 tests pass: the original 141 plus 22 integration tests. The new tests verify
numeric/type errors, exact source counts, effect references, 60/100 damage,
colored costs, fresh instances, catalogue isolation, pre-shuffle rejection,
setup privacy, action atomicity and a hard pre-turn boundary.

Seed 42: setup completes in 14 decisions / 360 invariant checks, with 5 Life
for Sora and 6 for AZKi. Seeds 0-19 reach the boundary. Running 42, then 46,
then 42 reproduces the first seed-42 summary and public trace. This promise
assumes the same data, policy, code and runtime.

The original M2 seed-42 match remains A wins on turn 23, 274 actions, replay
hash 5e11c7011dbce93870a8436c870fa0c44b8a1754b6bca4e274f807e1876fe72c.
These are engineering checks, not competitive AI results or exhaustive rules
conformance. Current evidence lives under docs/evidence/start01/.

## Next implementation stage

Start with validated draw/search/movement primitives and pending player choices,
then Support cards, Oshi skills, collab effects, Arts modifiers and special name
handling. Each handler needs complete cost/target preflight, explicit resolution
timing, deterministic RNG where needed, and visibility/illegal-action tests.
Core behaviors such as Buzz's Life penalty already exist in BASIC; effect text
entries should be marked implemented only after their full behavior is checked.

Repository URLs/revisions and foreign enums were not supplied. They are needed
only if reusing or interpreting that simulator's code; Holobot can implement
handlers independently from authoritative card text and the project rulebook.
