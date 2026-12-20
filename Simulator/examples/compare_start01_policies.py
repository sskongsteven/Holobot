"""Compare the current Unity bot against a seeded random legal-action policy."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from examples.cheer_policy import CheerPolicy
from engine.validation import check_invariants, inventory
from examples.demo_start01_match import decide
from examples.demo_start01_setup import make_game


def random_action(actions, rng):
    """Choose a legal option row, then sample any required selections without replacement."""
    action = rng.choice(actions)
    if action['type'] == 'choose_penalty':
        return dict(type='choose_penalty', ordered_card_ids=rng.sample(action['candidate_card_ids'], action['count']))
    if action['type'] == 'baton_pass':
        return dict(type='baton_pass', zone=action['zone'], cheer_ids=rng.sample(action['candidate_cheer_ids'], action['cost']))
    if action.get('step') == 'look_and_order':
        count = rng.randint(0, min(action['max_take'], len(action['eligible'])))
        take = rng.sample(action['eligible'], count)
        bottom = [c['card_id'] for c in action['looked'] if c['card_id'] not in take]
        rng.shuffle(bottom)
        return dict(type='effect_choice', step='look_and_order', take=take, bottom=bottom)
    return action


def play(seed, bot_seat, version="original"):
    game, catalog = make_game(seed, rules_mode='start01')
    policy = CheerPolicy(catalog)
    rng = random.Random(f'holobot/random-legal/{seed}')
    original = inventory(game)
    game.start()
    trace = hashlib.sha256()
    decisions = 0
    while not game.game_over:
        if decisions >= 4000:
            raise RuntimeError(f'Action limit reached for seed {seed}, seat {bot_seat}')
        owner = game.current_player_id
        legal = game.legal_actions(owner)
        if owner == bot_seat:
            view = game.observation_for(owner)
            action = policy.choose(view, legal)[0] if version == 'cheer' else decide(view, legal, policy.scores.__getitem__)
        else:
            action = random_action(legal, rng)
        game.apply_action(owner, action)
        trace.update(json.dumps([owner, action], sort_keys=True).encode() + b'\n')
        decisions += 1
    check_invariants(game, original)
    decks = {'A': 'Sora', 'B': 'AZKi'}
    result = 'draw' if game.winner == 'Draw' else 'win' if game.winner == bot_seat else 'loss'
    return dict(seed=seed, bot_deck=decks[bot_seat], first_deck=decks[game.first_player_id],
                first_policy='current' if game.first_player_id == bot_seat else 'random',
                result=result, reason=game.end_reason, turns=game.current_turn, decisions=decisions,
                trace_sha256=trace.hexdigest())


def totals(rows):
    counts = Counter(r['result'] for r in rows)
    return dict(games=len(rows), wins=counts['win'], losses=counts['loss'], draws=counts['draw'],
                mean_turns=round(sum(r['turns'] for r in rows)/len(rows), 2) if rows else None)


def compare(start, count, version="original"):
    rows = [play(seed, seat, version) for seed in range(start, start+count) for seat in ('A', 'B')]
    return dict(start_seed=start, seed_count=count, overall=totals(rows),
                by_bot_deck={deck: totals([r for r in rows if r['bot_deck']==deck]) for deck in ('Sora','AZKi')},
                by_first_policy={p: totals([r for r in rows if r['first_policy']==p]) for p in ('current','random')},
                matches=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-seed', type=int, default=1000)
    parser.add_argument('--seeds', type=int, default=50)
    parser.add_argument('--policy', choices=('original','cheer'), default='original')
    parser.add_argument('--json-out', type=Path)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error('--seeds must be positive')
    report = compare(args.start_seed, args.seeds, args.policy)
    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='matches'}, indent=2))
