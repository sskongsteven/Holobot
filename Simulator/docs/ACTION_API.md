# Start01 match API

```python
from examples.demo_start01_setup import make_game
from examples.demo_start01_match import run_match

game, catalog = make_game(seed=42, rules_mode="start01")
game.start()
owner = game.current_player_id
view = game.observation_for(owner)
choices = game.legal_actions(owner)
# An interactive client selects one valid action and then requests a fresh view.
summary, public_events = run_match(seed=42)  # complete independent match
```

Main can offer `play_support`, `oshi_skill` and `sp_oshi_skill` alongside ordinary actions. A Great PC action identifies the stage zone and the Cheer to spend. Own face-up attachments expose their local IDs to support cost selection. AZKi's regular skill appears as a declaration inside a Holomem roll decision.

When an effect needs a decision, only its owner receives legal options. Use `apply_action(owner, action)` for the selected option. For `step="look_and_order"`, the legal entry describes the inspected cards, eligible runtime IDs and maximum to take. Submit `{"type": "effect_choice", "step": "look_and_order", "take": [...], "bottom": [...]}`. Partition all inspected IDs exactly once. The first ID in `bottom` goes closest to the top of the deck among the returned cards. The owner can decline a hidden selection by including all inspected cards in `bottom`.

`observation_for` includes public turn limits, temporary bonuses by zone, stage information and events. Only a deliberate public reveal appears by card number in the replay. Private draws record a count. Never pass another player's private action response to an agent.

## Earlier Start01 setup preview API

Use CardCatalog.load(), load a named deck JSON, then pass it to
validate_and_prepare_deck(document, catalog=catalog). Construct fresh PlayerSide
instances and Game(..., rules_mode="setup_preview"). The setup actions below
are reused. On success the profile stops at GamePhase.FIRST_TURN_PENDING:
current_player_id=None, current_turn=0, turn_phase=None, game_over=False,
winner=None and at_implementation_boundary=True. No further actions are legal;
apply_action rejects them before mutation. Clients must check this boundary
instead of waiting for game_over. Setup losses can still terminate normally.

The default rules_mode="basic" keeps the M2 behavior below and rejects Support
decks at start. No play_support or Oshi skill actions have been introduced.
See START01_INTEGRATION.md for the loader example and remaining effects.

## Retained M2 API

# BASIC action API

Construct fresh instances, call start(), then after each action obtain:
`pid = game.current_player_id`, `game.observation_for(pid)` and
`game.legal_actions(pid)`. Submit `game.apply_action(pid, action)`.
The decision owner can differ from the turn owner during Life allocation.

| Step | Action | Notes |
| --- | --- | --- |
| Setup | choose_first, voluntary_mulligan, choose_center, choose_penalty, place_back, finish_back | Existing sequence, strict schemas |
| Reset | reset_step | Ready own stage; return Collab resting to first free Back slot |
| Reset / End | promote_center: zone | Mandatory when offered; ready Back candidates have priority |
| Draw | draw_step | Draw one; inability on empty main deck loses |
| Cheer | reveal_cheer | Reveal first; empty Cheer deck advances without loss |
| Cheer | attach_cheer: zone | Choose own stage target after reveal |
| Main | deploy: card_id, zone | Debut / Spot; six-character stage maximum |
| Main | bloom: card_id, zone | Same name, appropriate level/HP and turn restrictions |
| Main | collab: zone | Ready reserve; once per turn; hidden power from main deck |
| Main | baton_pass: zone, cheer_ids | Once per turn; archive selected attached Cheer |
| Main | end_main | Starting player's first attack step is skipped |
| Performance | attack: source, art_index, target | Center/Collab only; Cheer is not spent |
| Performance | end_performance | Enter End |
| Pending Life | attach_life: zone | Defender chooses one revealed resource at a time |
| End | end_turn | After required Center replacement |

Examples (IDs/positions must come from actual legal actions):

```python
{"type": "attack", "source": "Center", "art_index": 0, "target": "Collab"}
{"type": "baton_pass", "zone": "Back1", "cheer_ids": [52]}
{"type": "choose_penalty", "ordered_card_ids": [7, 8]}
```

Most offered actions can be submitted unchanged. Two are descriptors:

- choose_penalty: submit only type/ordered_card_ids, exactly count distinct
  candidate IDs, in intended deck-bottom order.
- baton_pass: submit only type/zone/cheer_ids, exactly cost distinct IDs from
  candidate_cheer_ids. Use [] for zero cost. Descriptor fields themselves must
  not be included in the submitted action.

Illegal actions reject before mutation. Bool cannot replace integer card IDs or
Art indices. Skill/Support actions raise NotImplementedError. No actions are
available after game over. Winner is a player ID or Draw. Views are detached.

BASIC supports single-target attacks, not a general effect queue. Empty Center
remains empty during the opponent's attack step; replacement occurs at the
owner's Reset or End. Back slots are equivalent in this profile, so returning
Collab uses the first free slot deterministically.
