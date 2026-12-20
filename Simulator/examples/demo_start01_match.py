"""Run a seeded Sora (A) vs AZKi (B) match with Start01 card effects."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine.catalog import DEFAULT_DATA_DIR
from engine.start01_effects import AZKI_OSHI
from engine.validation import check_invariants, inventory
from examples.basic_policy import choose_action
from examples.demo_start01_setup import make_game


def decide(view, actions, score_card):
    first = actions[0]
    if first['type'] == 'effect_choice':
        step = first['step']
        if step == 'look_and_order':
            eligible = set(first['eligible'])
            inspected = first['looked']
            ranked = sorted(inspected, key=lambda row: score_card(row['card_number']), reverse=True)
            take = [r['card_id'] for r in ranked if r['card_id'] in eligible][:first['max_take']]
            return dict(type='effect_choice', step=step, take=take,
                        bottom=[r['card_id'] for r in inspected if r['card_id'] not in take])
        if step == 'roll':
            return next((a for a in actions if a.get('declare') == 1), first)
        if step == 'replace_power':
            return min(actions, key=lambda a: score_card(a['card_number']))
        if step in ('search', 'look_power'):
            return max(actions, key=lambda a: score_card(a['card_number']) if a.get('card_number') else -1)
        if step == 'reattach':
            return next((a for a in actions if a['zone'] == 'Center' and a['source'] != 'Center'), first)
        return first
    for kind in ('bloom', 'deploy', 'play_support', 'collab', 'sp_oshi_skill', 'oshi_skill'):
        subset = [a for a in actions if a['type'] == kind]
        if subset:
            if kind in ('bloom', 'deploy', 'collab'):
                return choose_action(view, subset, score_card)
            return subset[0]
    return choose_action(view, actions, score_card)


def run_match(seed=42, *, verbose=False, data_dir=DEFAULT_DATA_DIR):
    game, catalog = make_game(seed, data_dir, rules_mode='start01')
    scores = {}
    for cid in catalog.card_ids:
        row = catalog.definition(cid)
        scores[cid] = (row['hp'] or 0) + 2 * max((a['base_damage'] for a in row['arts']), default=0)
    original = inventory(game)
    game.start()
    checks = check_invariants(game, original)
    digest = hashlib.sha256()
    decisions = 0
    if verbose:
        print(f'Sora (A) vs AZKi (B) | Start01 | seed {seed}')
    while not game.game_over:
        if decisions >= 4000:
            raise RuntimeError('Action limit reached before game over')
        pid = game.current_player_id
        view = game.observation_for(pid)
        a = decide(view, game.legal_actions(pid), scores.__getitem__)
        previous_turn = game.current_turn
        index = len(game.public_events)
        game.apply_action(pid, a)
        digest.update(json.dumps([pid, a], sort_keys=True).encode() + b'\n')
        decisions += 1
        checks += check_invariants(game, original)
        if verbose:
            if previous_turn == 0 and game.current_turn == 1:
                print(f'Turn 1 | {game.first_player_id}')
            for e in game.public_events[index:]:
                if e['type'] == 'turn_started':
                    print(f"Turn {e['turn']} | {e['player_id']}")
                elif e['type'] == 'effect_started' or (e['type'] == 'oshi_skill_used' and e['effect_id'] == AZKI_OSHI):
                    info = catalog.effect(e['effect_id'])
                    name = info.get('name_ja') or catalog.definition(info['card_id'])['name_ja']
                    print(f"  {pid} uses {name} ({e['effect_id']})")
                elif e['type'] == 'effect_draw':
                    print(f"    Draws {e['count']} card(s)")
                elif e['type'] == 'arts_bonus':
                    print(f"    {e['card_number']} gains +{e['amount']} Arts this turn")
                elif e['type'] == 'effect_cheer':
                    print(f"    Sends {e['card_number']} to {e['zone']}")
                elif e['type'] == 'attack':
                    print(f"  {pid} attacks {e['target_player']} {e['target']} for {e['damage']}")
                elif e['type'] == 'die_roll':
                    print(f"  Roll {e['rolled']}, effective result {e['result']}")
                elif e['type'] == 'member_down':
                    print(f"  {e['card_number']} goes down")
    # AZKi's regular skill interrupts a roll and has no separate effect_started event.
    counts = Counter(
        event['effect_id'] for event in game.public_events
        if event['type'] == 'effect_started'
        or (event['type'] == 'oshi_skill_used' and event['effect_id'] == AZKI_OSHI)
    )
    summary = dict(
        seed=seed, winner=game.winner, reason=game.end_reason, turns=game.current_turn,
        actions=decisions, checks=checks, action_sha256=digest.hexdigest(),
        activated=dict(sorted(counts.items())),
    )
    return summary, game.public_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--json-out', type=Path)
    args = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    summary, events = run_match(args.seed, verbose=not args.quiet)
    print(json.dumps(summary, indent=2))
    if args.json_out:
        args.json_out.write_text(json.dumps(dict(summary=summary, public_events=events), indent=2) + '\n', encoding='utf-8')

if __name__ == '__main__':
    main()
