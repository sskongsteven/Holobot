"""Translate engine choices into small, stable menus of printed cards and board positions."""
from dataclasses import dataclass

from engine.start01_effects import POOL

CARDS = tuple(sorted(POOL))
ZONES = ('Center', 'Collab', *(f'Back{i}' for i in range(1, 7)))
KINDS = tuple("""voluntary_mulligan choose_center choose_penalty place_back finish_back
reset_step promote_center draw_step reveal_cheer attach_cheer deploy bloom collab baton_pass
end_main attack end_performance attach_life end_turn play_support oshi_skill sp_oshi_skill
look_and_order roll replace_power search look_power reattach swap green_target paint
recover_cheer send_top move_back green_cheer""".split())
TOKENS = (*KINDS, *CARDS, *ZONES, 'none', 'keep', 'redraw', 'skip', 'natural',
          *(f'face{i}' for i in range(1, 7)), 'art0', 'art1', 'finish_take')
INDEX = {name: i for i, name in enumerate(TOKENS)}
FIELDS = ('kind', 'card', 'source', 'cheer', 'zone', 'art', 'target', 'mulligan', 'die',
          'penalty', 'cost', 'take', 'bottom')


@dataclass
class Prompt:
    field: str
    options: tuple
    path: tuple
    looked: tuple = ()
    remaining: tuple = ()
    needed: int = 0


def choices(view, actions):
    """A generator yields only genuine decisions and returns one engine action."""
    own = view['players'][view['current_player_id']]
    ids = {c['card_id']: c['card_number'] for c in own['hand']}
    for host in own['zones'].values():
        if host:
            ids.update((c['card_id'], c['card_number']) for c in host['attached'] if 'card_id' in c)
    path = []

    def select(field, values, **context):
        values = tuple(sorted(set(values), key=INDEX.__getitem__))
        if len(values) == 1:
            selected = values[0]
        else:
            selected = yield Prompt(field, values, tuple(path), **context)
        path.append((field, selected))
        return selected

    def fields(a):
        yield 'kind', a.get('step', a['type'])
        if 'card_id' in a:
            cid = a['card_id']
            yield 'card', 'none' if cid is None else (a.get('card_number') or ids[cid])
        if 'source' in a:
            yield 'source', a['source']
        if 'cheer_id' in a:
            yield 'cheer', ids[a['cheer_id']]
        if 'zone' in a:
            yield 'zone', a['zone'] or 'none'
        if 'art_index' in a:
            yield 'art', f"art{a['art_index']}"
        if 'target' in a:
            yield 'target', a['target']
        if 'redraw' in a:
            yield 'mulligan', 'redraw' if a['redraw'] else 'keep'
        if 'roll' in a:
            yield 'die', ('skip' if not a['roll'] else
                          f"face{a['declare']}" if 'declare' in a else 'natural')

    rows = [(tuple(fields(a)), a) for a in actions]
    depth = 0
    while depth < len(rows[0][0]):
        field = rows[0][0][depth][0]
        selected = yield from select(field, (key[depth][1] for key, _ in rows))
        rows = [(key, a) for key, a in rows if key[depth][1] == selected]
        depth += 1
    action = rows[0][1]  # All remaining copies are equivalent in Start01.
    kind = action.get('step', action['type'])

    def pick_ids(field, pool, count, *, looked=(), eligible=None):
        selected = []
        while len(selected) < count:
            candidates = [i for i in pool if eligible is None or i in eligible]
            if not candidates:
                break
            names = [ids[i] for i in candidates]
            if eligible is not None:
                names.append('finish_take')
            name = yield from select(field, names, looked=looked, remaining=tuple(ids[i] for i in pool),
                                     needed=count-len(selected))
            if name == 'finish_take':
                break
            cid = next(i for i in candidates if ids[i] == name)
            selected.append(cid)
            pool.remove(cid)
        return selected

    if kind == 'choose_penalty':
        chosen = yield from pick_ids('penalty', list(action['candidate_card_ids']), action['count'])
        return dict(type=kind, ordered_card_ids=chosen)
    if kind == 'baton_pass':
        chosen = yield from pick_ids('cost', list(action['candidate_cheer_ids']), action['cost'])
        return dict(type=kind, zone=action['zone'], cheer_ids=chosen)
    if kind == 'look_and_order':
        ids.update((c['card_id'], c['card_number']) for c in action['looked'])
        pool = [c['card_id'] for c in action['looked']]
        looked = tuple(ids[i] for i in pool)
        taken = yield from pick_ids('take', pool, action['max_take'], looked=looked, eligible=action['eligible'])
        bottom = yield from pick_ids('bottom', pool, len(pool), looked=looked)
        return dict(type='effect_choice', step=kind, take=taken, bottom=bottom)
    return action
