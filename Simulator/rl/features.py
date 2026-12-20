"""Bounded, player-relative Start01 observations. Runtime card IDs never become features."""
from engine.enums import TurnPhase
from engine.game import GamePhase
from engine.start01_effects import ACTIVE
from rl.choices import CARDS, FIELDS, INDEX, KINDS, TOKENS, ZONES

EFFECTS = tuple(sorted(ACTIVE))
PHASES = tuple(x.value for x in GamePhase) + tuple(x.name for x in TurnPhase)
CARD_INDEX = {name: i for i, name in enumerate(CARDS)}


def encode_raw(view, pid, prompt):
    values = []

    def one(value, vocabulary):
        values.extend(value == item for item in vocabulary)

    def counts(numbers):
        v = [0] * len(CARDS)
        for n in numbers:
            v[CARD_INDEX[n]] += 1
        values.extend(min(x / 20, 1) for x in v)

    other = 'B' if pid == 'A' else 'A'
    effect = view['effect_state']
    values.extend((pid == 'A', pid == view['first_player_id'], pid == view['active_player_id'],
                   min(view['current_turn']/100, 1), view['collab_used'], effect['limited_used'],
                   effect['oshi_used'], pid in effect['sp_used_by'], other in effect['sp_used_by']))
    one(view['phase'], PHASES)
    one(view['turn_phase'], PHASES)
    pending_choice = view['pending_choice'] or {}
    one(pending_choice.get('effect_id'), EFFECTS)
    revealed = (view['pending_cheer'] or {}).get('card_number') or pending_choice.get('card_number')
    if pending_choice.get('step') == 'send_top':
        revealed = next(e['card_number'] for e in reversed(view['public_events'])
                        if e['type'] == 'effect_cheer_revealed')
    one(revealed, CARDS)
    pending = view['pending_art'] or {}
    one(pending.get('source'), ZONES)
    one(pending.get('target'), ZONES)
    one(pending.get('art_index'), (0, 1))
    for seat in (pid, other):
        side = view['players'][seat]
        values.extend((side['first_turn'], side['life_count']/6, side['hand_count']/50,
                       side['deck_count']/50, side['cheer_deck_count']/20, side['holopower_count']/50))
        counts(side['archive'])
        for zone in ZONES:
            card = side['zones'][zone] or {}
            one(card.get('card_number'), CARDS)
            values.extend((bool(card), card.get('face_down', False), card.get('rested', False),
                           card.get('hp', 0)/500, card.get('damage', 0)/500,
                           card.get('entered_this_turn', False), card.get('bloomed_this_turn', False),
                           effect['bonus_by_zone'].get(zone, 0)/500 if seat == view['active_player_id'] else 0))
            attachments = card.get('attached', ())
            for number in ('hY01-001', 'hY02-001'):
                values.append(sum(c.get('card_number') == number for c in attachments)/20)
    counts(c['card_number'] for c in view['players'][pid]['hand'])
    one(prompt.field, FIELDS)
    # A path records the action being built. Zone, source and target have distinct roles.
    context = dict(prompt.path)
    for field, vocabulary in (('kind', KINDS), ('card', CARDS),
                              ('source', ZONES), ('cheer', CARDS), ('zone', ZONES), ('art', ('art0','art1'))):
        one(context.get(field), vocabulary)
    for i in range(5):
        one(prompt.looked[i] if i < len(prompt.looked) else None, CARDS)
    counts(prompt.remaining)
    values.append(prompt.needed/50)
    allowed = tuple(INDEX[v] for v in prompt.options)
    mask_flags = [False] * len(TOKENS)
    for idx in allowed:
        mask_flags[idx] = True
    values.extend(mask_flags)
    clipped = [0.0 if x <= 0.0 else (1.0 if x >= 1.0 else float(x)) for x in values]
    return clipped, allowed


def encode(view, pid, prompt):
    import numpy as np
    values, allowed = encode_raw(view, pid, prompt)
    mask = np.zeros(len(TOKENS), dtype=np.bool_)
    mask[list(allowed)] = True
    return np.asarray(values, dtype=np.float32), mask
