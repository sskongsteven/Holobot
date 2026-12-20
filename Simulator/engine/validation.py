"""Development invariants independent of presentation and policy."""
from collections import Counter


def physical_cards(side):
    def walk(card):
        yield card
        for child in card.onTopOf + card.attached:
            yield from walk(child)
    roots = [side.oshi, *side.deck, *side.cheer_deck, *side.hand, *side.life,
             *side.archive, *side.holopower, *side.revealed,
             *(c for c in side.zones.values() if c is not None)]
    return [c for root in roots for c in walk(root)]


def inventory(game):
    return {pid: Counter(id(c) for c in physical_cards(s)) for pid, s in game.players.items()}


def check_invariants(game, original):
    checks = 0
    def require(condition, message):
        nonlocal checks
        if not condition:
            raise AssertionError(message)
        checks += 1
    for pid, side in game.players.items():
        cards = physical_cards(side)
        require(Counter(id(c) for c in cards) == original[pid], f'{pid}: card conservation')
        require(len({id(c) for c in cards}) == len(cards), f'{pid}: duplicate physical location')
        require(len({c.id for c in cards}) == len(cards), f'{pid}: duplicate runtime ID')
        require(sum(c is not None for c in side.zones.values()) <= 6, f'{pid}: stage capacity')
        for c in side.zones.values():
            if c is None:
                continue
            require(c.cardType == 'Holomem' and c.onstage, f'{pid}: invalid stage member')
            require(c.damage >= 0, f'{pid}: negative damage')
            for att in c.attached:
                require(att.attachedTo == c.id, f'{pid}: attachment host')
        opponent = next(p for p in game.players if p != pid)
        view = game.observation_for(opponent)['players'][pid]
        require(view['hand'] is None, f'{pid}: hand privacy')
        for name in ('deck', 'cheer_deck', 'life', 'holopower'):
            require(name not in view, f'{pid}: hidden {name} exposed')
    if game.game_over:
        require(game.current_player_id is None, 'Terminal game requests input')
        require(all(not p.is_turn for p in game.players.values()), 'Terminal turn flags')
    elif game.phase.value == 'playing':
        require(sum(p.is_turn for p in game.players.values()) == 1, 'One active turn')
        require(bool(game.legal_actions(game.current_player_id)), 'Decision deadlock')
    elif game.rules_mode == 'setup_preview' and game.phase.value == 'first_turn_pending':
        require(game.current_player_id is None, 'Preview boundary requests input')
        require(all(not p.is_turn for p in game.players.values()), 'Preview started a turn')
        require(game.winner is None, 'Preview fabricated a winner')
        require(all(not game.legal_actions(pid) for pid in game.players), 'Preview offers turn actions')
    return checks
