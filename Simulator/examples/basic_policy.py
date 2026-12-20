"""Deterministic presentation policy; reads only a player view and legal actions.
Not a trained or competitively evaluated AI.
"""
from engine.db import get_card_raw_data


def card_score(number):
    raw = get_card_raw_data(number)
    return max((a['damage'] for a in raw.get('arts', [])), default=0) * 2 + raw.get('hp', 0)


def choose_action(view, actions, score_card=card_score):
    pid = view['current_player_id']
    side = view['players'][pid]
    zones = side['zones']
    def candidates(kind):
        return [a for a in actions if a['type'] == kind]
    def hand_number(cid):
        return next(c['card_number'] for c in side['hand'] if c['card_id'] == cid)
    if candidates('choose_first'):
        return next(a for a in actions if a['first_player_id'] == 'A')
    if candidates('voluntary_mulligan'):
        return actions[0]
    if candidates('choose_center'):
        return max((a for a in actions if a['card_id'] is not None),
                   key=lambda a: score_card(hand_number(a['card_id'])))
    if candidates('choose_penalty'):
        a = actions[0]
        ids = sorted(a['candidate_card_ids'], key=lambda i: score_card(hand_number(i)))
        return {'type': 'choose_penalty', 'ordered_card_ids': ids[:a['count']]}
    for kind in ('place_back', 'deploy', 'bloom'):
        options = candidates(kind)
        if options:
            return max(options, key=lambda a: score_card(hand_number(a['card_id'])))
    for kind in ('attach_cheer', 'attach_life'):
        options = candidates(kind)
        if options:
            def score(action):
                z = action['zone']
                member = zones[z]
                n = sum(c.get('card_type') == 'Cheer' for c in member['attached'])
                needed = max((len(a['cost']) for a in member['arts'].values()), default=1)
                return (n < needed, z == 'Center' and n < needed, -n, score_card(member['card_number']))
            return max(options, key=score)
    for kind in ('promote_center', 'collab'):
        if candidates(kind):
            return max(candidates(kind), key=lambda a:
                       (len(zones[a['zone']]['attached']), score_card(zones[a['zone']]['card_number'])))
    if candidates('attack'):
        opponent = next(p for p in view['players'] if p != pid)
        def score(action):
            art = zones[action['source']]['arts'][action['art_index']]
            target = view['players'][opponent]['zones'][action['target']]
            damage = art['damage'] + (art.get('advantageAmount', 0)
                                     if art.get('advantage') in target['color'] else 0)
            return (damage >= target['hp'] - target['damage'], damage, action['target'] == 'Center')
        return max(candidates('attack'), key=score)
    # Paid switching has dedicated test positions; no baton heuristic here.
    return actions[0]
