# M3b progress

The exact Sora and AZKi decks now play to a winner with their card effects. The seeded policy has separate actions for targets, roll declarations, hidden inspections and the order of returned cards. The engine resolves Arts text before applying the resulting damage.

| Check | Result |
| --- | --- |
| Unit and integration tests | 185 passed, including the previous 163 |
| Start01 seed 42 | AZKi won by Life depletion on turn 20 after 286 actions |
| Seeds 0–19 | All 20 completed, with 282,377 invariant checks across 5,766 actions |
| Replay | Running 42, 46, 42 reproduced the first public trace and action hash |
| Earlier modes | The full M2 seed-42 replay and the M3a seed-42 setup replay matched the prior delivery |

See [effects and rulings](START01_EFFECTS.md) and [evidence](evidence/effects/).

## Earlier M3a delivery

Completed: validated JSON catalogue/adapter; both exact decks instantiated;
separate runtime copies; pending effect metadata attached to all card types;
setup preview with explicit pre-turn stop; repeatable seed and privacy checks.

Verified: 163 tests pass (141 retained + 22 new). Seed-42 preview: 14 decisions,
360 invariant checks, Sora Life 5 / AZKi Life 6. Twenty setup seeds complete.
42 -> 46 -> 42 yields identical seed-42 evidence. M2 seed-42 outcome and action
hash remain unchanged. Direct IntelliJ script works outside the project root.

Pending: Support actions, Oshi skills, collab/attack effect handlers, SorAZ
name-alias behavior, effect timing and full exact-deck matches. The imported
numeric effect references remain reference-only. No AI evaluation is claimed.
Current evidence: docs/evidence/start01/. Instructions: README.md.

## Historical M2 delivery report

# Holobot M2 - Basic Match Progress Report

17 November 2026 | Reference: user-supplied comprehensive rulebook v1.9.0.

## Completed

M1a stopped at the first Main step. M2 now initializes both players, alternates
complete turns, resolves simple attacks and defeated characters, allocates Life
resources and reaches a genuine match result under the explicit BASIC profile.
One Game controller owns the match; game_match.py is not used.

Added Main actions: Debut/Spot deployment, legal Bloom, Collab and Baton Pass.
Added Performance: resource/colour checks, legal sources/targets, printed damage,
colour-advantage icons, once-per-position/member attacks and Down processing.
Added Reset/End, first-turn restrictions, Center replacement and per-turn flags.
The defender owns pending Life allocation choices, then the attacker resumes.

Card text, text-dependent attack modifiers, Support cards and Oshi skills remain
disabled. Main decks must contain characters only. Printed stats and Buzz's
built-in two-Life penalty remain. This is not full official card behavior.

## Demonstration

Run presentation_tests/test_17_H01_basic_match.py directly as a Python script.
Add --pause to wait before each turn. Standard library only, Python 3.10+.
The console explains preparation, turns, upgrades, attacks, defeat, Life and winner.
It prints names and readable numeric results without exposing private hands.

Default seed 42: A wins by Life depletion on turn 23. The run contains 274
accepted actions, 39 attacks, 12 upgrades, 9 defeated characters and 14,162
successful invariant checks. The driver uses only observations and legal actions;
it never sets a winner, injects state, or reads the opponent's hidden cards.
An action safety limit fails as INCOMPLETE rather than declaring a winner.

Replay action SHA-256:
5e11c7011dbce93870a8436c870fa0c44b8a1754b6bca4e274f807e1876fe72c

## Verification

- 141 tests pass on Python 3.12.14, including 49 new BASIC/integration cases.
- All 16 previous standalone console demonstration files pass.
- Seed 42 is replayed twice: summaries, action hashes and public traces match.
- Seeds 0-19 all complete in 11-26 turns, with 223,293 invariant checks.
- Invalid-action tests compare serialized complete state before and after rejection.
- Checks cover resource colours, first turns, Bloom timing, paid/free switching,
  full upgrade-stack disposal, Life choices, last-Life and empty-stage loss,
  hidden information, detached observations and terminal action rejection.
- The direct-script entry point also runs from outside the project directory.
- Baton Pass and Buzz are tested in focused positions, not the default match trace.

These are finite regressions, not exhaustive official-rule conformance or an AI
performance evaluation. The presentation policy always chooses A to start.

## Files and compatibility

engine/game.py owns timing/decisions; player_side.py owns movement. New
basic_rules.py handles costs/damage and validation.py checks invariants.
The 999 damage cap was removed; Bloom correctly marks its underlying card as
not being the active stage member. Three old boundary assertions were updated
because Main is now implemented. The old large-damage regression now passes.

New fixed deck, deterministic view-only policy, full-match console entry point,
seed runner, tests, API guide, rule map and evidence are included. The source
card JSON is unchanged. Existing 16 component demos remain. No virtual
environment or machine-specific IntelliJ configuration is bundled.

## Why this helps and what comes next

The match loop, legal actions, private observations, pending choices and checks
are reusable simulator foundations for later card effects and AI experiments.
They demonstrate real engineering progress, not yet intelligent play.

Next: confirm research sets/decklists; implement required effect families and
timing; then compare policies using side swaps and held-out seeds. General
triggers, continuous/replacement effects, full card-text deckbuilding exceptions,
GUI and RL remain future milestones.

Evidence is in docs/evidence/: unit_tests.txt, default_console.txt,
default_match.json, seed_batch.txt/json, legacy_console_demos.txt,
outside_workdir.txt and legacy_setup_smoke.txt.

## Unity desktop connection

The local C# client starts a Python match, shows Sora's private view, accepts versioned human choices and advances the AZKi policy to the next human decision. A seed-42 C# process smoke test reached Center selection after the opening hand decision. The parent README lists client verification and Windows playtest steps.

Desktop playtest update: finalized hands with a Debut must place one at Center. Setup Back placement stays optional. The desktop groups equivalent empty Back destinations and displays one public bot step at a time. The paced seed-42 desktop regression compares public events with the direct engine.

Both Start01 decks support human play in Unity. The selected seat receives its own observations and choices; game rules and the seeded deal remain shared. Desktop regression tests replay the AZKi seat on seeds 42 and 46.

Unity table selection uses locations in the human observation to filter the current legal choices. A player can narrow an attack by attacker and defender, or a Bloom by hand copy and host. The action panel commits the original versioned choice. The desktop tests cover both seats, duplicate hand cards and private inspections.

The Unity playmat groups each holomem’s visible attached Cheer by printed colour. Both seats use the same public card numbers. The desktop regression checks White and Green Cheer before and after moving one between hosts.

The Unity table uses the supplied playmat, main and Cheer backs, attachment medals, Art cost symbols and SP Oshi badge. The desktop tests check that only a legal SP Oshi action receives the badge for either seat.

The Unity Art picker submits the same versioned attack choice as the action panel. The desktop bridge describes resolved public attacks and Cheer movement in order for paced playback. Desktop checks cover both seats, attack targets, damage, transfers and stale choices.
