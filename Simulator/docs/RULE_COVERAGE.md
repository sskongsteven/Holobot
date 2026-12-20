# M3b Start01 gameplay coverage

The two deck lists have four Oshi skills, six Support abilities, five Collab effects, four Arts effects and six persistent rule entries. The [card-by-card table](START01_EFFECTS.md) describes each, including the rule references and scope. The evidence includes 185 passing tests, a public seed-42 replay and a [20-seed run](evidence/effects/seeds_0_19.json).

## Earlier M3a setup-only coverage

This delivery adds data adaptation and a setup-only profile, not new card-effect
rules. The original v1.9.0 setup baseline (6.2) and default deck composition
(6.1.2-4) are reused. Text-based deckbuilding exceptions (6.1.5) remain unsupported.

| Integration behavior | Evidence |
| --- | --- |
| Exact 50/20/Oshi input and card zone types | CatalogTests; original quantity roundtrip |
| Typed data and independent runtime instances | CatalogTests |
| 5/6 Life setup, before-turn boundary | SetupPreviewTests |
| Rejected turn/skill actions do not mutate state | Serialized state comparison |
| Opponent hand/Life/deck privacy | Preview tests and per-action invariants |
| M2 behavior preserved | Original 141 tests and seed-42 replay hash |

There are 163 passing tests in total. The 25 text entries are an effect inventory,
not 25 executable effects. No full Start01 match conformance is claimed.

## Retained M2 coverage

# BASIC coverage - supplied rulebook v1.9.0

Scope is the effect-free BASIC profile; no full-rule completion percentage is claimed.

| Rule | Behavior | Evidence / limit |
| --- | --- | --- |
| 6.1.2-4 | Composition and default four-copy limit | Existing validator; demo avoids exceptions |
| 6.1.5 | Card-text deckbuilding exceptions | Not implemented |
| 6.2 | Setup/redraws/placement/Life/reveal | test_setup.py and prior component tests |
| 7.2.1 | Both first Resets skipped | Combined first-turn test |
| 7.2.2-3, .6 | Ready stage; Collab returns resting; Center choice | Reset tests |
| 7.3.2 | Mandatory draw, empty versus last card | test_turn_opening.py |
| 7.4.2 | Reveal Cheer then choose attachment | test_turn_opening.py |
| 7.5, 8.2 | Debut/Spot placement; six-character cap | Deployment tests |
| 8.3 | Bloom name/level/HP and first/new/same-turn limits | Bloom tests |
| 8.4 | Once-per-turn Collab; hidden power | Collab tests and complete match |
| 8.7 | Paid/free Baton, selected Cheer, readiness and once per turn | Baton tests |
| 7.6.1 | Starting player's first Performance skipped | Combined first-turn test |
| 9.1-2, 10.5, 12.3.3 | Attack sources/targets, colours, Cheer not spent | Attack/cost tests |
| 12.3.4.1, .3, .5 | Printed damage and colour-advantage icon | Damage test and complete match |
| 12.3.4.2, .4 | Attack text/other effect modifiers | Disabled, not resolved |
| 11.3-4 | Down, complete upgrade stack/attachment disposal | Down test |
| 2.11.2.2, 11.5 | Buzz two-Life trait; separate Life reveals/choices | Buzz/pending-choice tests |
| 11.2 | No Life/no stage defeat | Life/stage/terminal tests |
| 7.7.5-6 | End replacement and turn switch | End/reset-permission tests |
| 10 and step triggers | General triggers/check timing | No general effect-resolution engine |

Behavior tests above live in tests/test_basic_match.py unless noted.

Engineering evidence: per-action physical-card inventory, unique location/IDs,
capacity, attachment hosts, turn flags, available decisions and private views.
Illegal actions are checked against serialized complete state. Seed 42 is replayed
twice; seeds 0-19 complete. Hidden power, opponent hand and remaining Life stay
private. Constructed positions isolate edge cases; full demo never injects state.
141 tests and finite match sweeps are not exhaustive conformance or policy evaluation.

The Unity desktop adapter exposes the existing Start01 decisions, including private card selection and bottom ordering, to the human player. Desktop evidence is in test_desktop_bridge.py. The rules profile remains Start01.

Desktop playtest update: finalized hands with a Debut must place one at Center. Setup Back placement stays optional. The desktop groups equivalent empty Back destinations and displays one public bot step at a time. The paced seed-42 desktop regression compares public events with the direct engine.

Both Start01 decks support human play in Unity. The selected seat receives its own observations and choices; game rules and the seeded deal remain shared. Desktop regression tests replay the AZKi seat on seeds 42 and 46.

Unity table selection uses locations in the human observation to filter the current legal choices. A player can narrow an attack by attacker and defender, or a Bloom by hand copy and host. The action panel commits the original versioned choice. The desktop tests cover both seats, duplicate hand cards and private inspections.

The Unity playmat groups each holomem’s visible attached Cheer by printed colour. Both seats use the same public card numbers. The desktop regression checks White and Green Cheer before and after moving one between hosts.

The Unity Art picker submits the same versioned attack choice as the action panel. The desktop bridge describes resolved public attacks and Cheer movement in order for paced playback. Desktop checks cover both seats, attack targets, damage, transfers and stale choices.

Defensive-policy tests exercise the existing Reset, Bloom, Baton Pass and Buzz payout rules (§§7.2, 8.3, 8.7, 2.11.2.2 and 11.5). A legal SorAZ cover followed by AZKi 2nd is played through the phase machine and a one-Life Down. [Policy evidence](DEFENSIVE_DECISIONS.md)

Bloom-aware tests exercise Bloom timing (§8.3), including shared names, damage and newly deployed hosts, and use the existing Great PC and First Gravity effects. The observation exposes public deployment and Collab use flags for planning. [Search and Bloom tests and results](BLOOM_DECISIONS.md)

The Limited Support policy runs on the existing Start01 Support effects and Main-phase legal actions. Tests cover first-turn restrictions, payment, take-all First Gravity, hidden permutations and both desktop seats. [Support timing](LIMITED_DECISIONS.md)

The paired turn-order benchmark applies the existing first-player choice through the engine (§6.2). It excludes the starter’s skipped Performance (§7.6.1) from empty-Performance counts. Tests cover Sora’s regular skill payment, same-host choice, physical Cheer transfer and both Unity seats. [Results](TURN_ORDER_AND_CHEER.md)

SP timing tests exercise the existing Sora SP skill with a legal Back target, a Center bonus when no Back is available, and a reachable two-Life Buzz. The offline evaluation covers the opponent reply and Sora’s following turn. [Results](SP_TIMING.md)

AZKi Oshi tests exercise natural and declared rolls, remaining Center/Collab Arts, a two-Life Buzz Down and SP recovery from the archive. The acting bot sees the already announced Art and target. [Replay evidence](AZKI_OSHI_REVIEW.md)

The RL interface submits decisions to the Start01 engine, including mulligan penalty ordering, selected Baton payment and ordered private card inspections. The pilot covered 100 completed games. Targeted tests cover privacy, mask rejection and reward perspective. [Training evidence and scope](RL_START.md)
