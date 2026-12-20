# Holobot Start01 data package

These JSON files preserve the supplied starter decks and normalized card data. In M3b, the project loads them with `CardCatalog.load(effects_enabled=True)`. The historical import status in `effects.json` records the data-preparation stage. The Start01 runtime reads its reviewed bindings from `engine/start01_bindings.json`. See [implemented effects](../../docs/START01_EFFECTS.md).

## Original data preparation notes

## Recommended design

Keep static card definitions and deck lists in JSON. Keep effect descriptions, IDs and eventually simple action parameters in JSON; implement state changes, timing, choices, costs and validation in Python. A database is unnecessary for these 23 card definitions. Load this shared catalogue once and construct separate in-game card instances; do not store mutable match state on a shared definition.

## Files

- cards.json: one definition per card number, 23 cards; shared by both decks.
- effects.json: effect/rule text inventory with stable IDs and original Japanese text. Every entry is explicitly not_implemented, with handler_id=null. It does not contain executable effect logic.
- decks/start01_sora.json and decks/start01_azki.json: named objects replacing positional arrays; exact quantities preserved.
- reference/cards_source_subset.json: all 37 matching source records, including alternate printings, unchanged as JSON values.
- reference/effects_source_subset.json: all 13 matching foreign effect entries, unchanged as JSON values. Reference only; do not feed these numeric codes into Holobot.
- reference/start01_*.source.json: original deck structures preserved as JSON values.
- validation_report.json: checks, source hashes, duplicate selection, corrections and integration limitations.

## Data conventions

All files use UTF-8 and project files use schema_version=1.0.0. cards and effects are objects keyed by their stable IDs. CardNumber is the identity; the source numeric Id identifies a printing only. The first source record associated with the starter product is selected; all alternatives remain in reference. The trailing deck values (all zero) are retained as opaque source_selector values because their source schema was not supplied. They are not used as indexes into cards_final.json.

HP, Life, damage, quantities and costs are integers; absent scalar values are null and empty collections are []. Card types, colors and Bloom levels use descriptive English strings. Names, tags and rules retain Japanese spelling for reliable identity matching. Multi-color SorAZ has both white and green. Buzz remains a separate flag from Bloom level; Spot remains its own level. LIMITED is a card flag; its shared per-turn restriction still needs engine enforcement. baton_pass_cost is the number of supplied diamond symbols, and null for non-holomem cards.

Each art has its own ID, cost, base_damage, printed_damage, optional color_bonus and effect_ids. color_bonus is separate from base damage. A '+' damage suffix indicates conditional additions; do not add these automatically. cards[*].effect_ids includes every effect/rule entry for that card; arts[*].effect_ids is the subset for that art. Choose the relevant timing/handler; do not execute every card effect together. kind labels describe the source category and are not a complete timing model.

effects.json preserves all nonempty OshiSkill, SPOshiSkill, Gift, Arts.Effect, AbilityText and Extra text from selected records. Some entries contain multiple clauses. Core Cheer text appears once per Cheer card; this is a documentation inventory, not a requirement to duplicate core-rule handlers. Oshi costs and printed usage limits are extracted, but activation conditions and resolution behavior remain in text until implemented. A missing imported_reference_keys list means no matching foreign entry was supplied, not that the card has no ability.

The 50-card main decks and 20-card Cheer decks are identical. Only the Oshi differs. The supplied lists, rather than the full commercial starter product list, define this package's scope.

## Corrections and verification

Two source numeric Damage fields were zero even though the attack names carried damage suffixes. In project cards.json only, hSD01-006 art 2 now has base_damage=60 and hSD01-011 art 2 has base_damage=100; their damage suffixes are separated from their names. Original source values remain unchanged in reference. Verified against:

- https://hololive-official-cardgame.com/cardlist/?id=6&view=text
- https://hololive-official-cardgame.com/cardlist/?expansion=hSD01&id=11&view=image

Other fields are normalized from the uploads, not certified by a complete official-card audit. The source simulator's enums and repository revision were not supplied. In particular, Sora's imported SP entry has no obvious swap step, and Koyori's filters contain Azki instead of AZKi. These require review before implementing behavior; this package does not guess the foreign numeric-code meanings.

## Later integration

1. Add a loader and schema validation for these files; convert IDs to the existing Holobot card definitions.
2. Implement Python handlers for draw, search, movement, Cheer attachment, die rolls, damage modifiers and conditional effects, with explicit timing, costs and player choices.
3. Bind effect IDs to handlers and validate each complete effect against card text. SorAZ name aliases, Buzz life loss, Spot restrictions, LIMITED limits and Cheer rules also need engine support.
4. Route die rolls and shuffles through the existing seeded RNG. Verify effect behavior and deterministic replay before marking handlers implemented. Until then, unsupported effects should be reported explicitly rather than silently treated as fully implemented.

Repository attribution can be completed once the original GitHub URLs/revisions are known; source filenames and SHA-256 hashes are recorded now.
