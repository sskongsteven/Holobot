"""Run directly in IntelliJ or with python -m examples.demo_basic_match.
--pause waits before each turn; --quiet shows summary; --json-out saves public evidence.
"""
from __future__ import annotations
import argparse
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine.db import get_card_raw_data
from engine.deck_validator import validate_and_prepare_deck
from engine.game import Game, GamePhase
from engine.player_side import PlayerSide
from engine.validation import inventory, check_invariants
from examples.basic_policy import choose_action
DECK_PATH = Path(__file__).with_name('basic_deck.json')


def make_game(seed=42):
    deck_list = json.loads(DECK_PATH.read_text())
    def player(pid):
        oshi, deck, cheers, valid, message = validate_and_prepare_deck(deck_list)
        if not valid:
            raise ValueError(message)
        return PlayerSide(pid, 'Player ' + pid, oshi, deck, cheers)
    return Game(player('A'), player('B'), seed=seed, rules_mode='basic')


def label(number):
    raw = get_card_raw_data(number)
    level = {-1: 'Spot', 0: 'Debut', 1: '1st', 2: '2nd'}.get(raw.get('level'), '')
    return ' / '.join(raw.get('name', [number])) + (f' [{level}]' if level else '')


def describe(e):
    k, p = e['type'], e.get('player_id', '')
    if k == 'choose_first_player': return f"Decks shuffled. {e['chooser_id']} chooses who starts."
    if k == 'first_player_selected': return f"{e['first_player_id']} goes first. Both players draw seven private starting cards."
    if k == 'voluntary_mulligan_decision': return f"{p} chooses to {'redraw' if e['redraw'] else 'keep'} the opening hand."
    if k == 'forced_mulligan_redraw': return f'{p} must redraw: no basic character in opening hand.'
    if k == 'center_decision': return f"{p} {'places a face-down Center' if e['placed'] else 'declines Center'}."
    if k == 'back_placement': return f'{p} places a face-down reserve.'
    if k == 'setup_member_revealed': return f"Setup reveal: {p} {e['zone']} = {label(e['card_number'])}."
    if k == 'mulligan_penalty' and e['count']: return f"{p} returns {e['count']} hand cards privately to the deck."
    if k == 'hand_step_draw': return f'{p} draws one card (identity private).'
    if k == 'cheer_attached': return f"{p} attaches a resource to {e['zone']}."
    if k == 'member_deployed': return f"{p} places {label(e['card_number'])} in {e['zone']}."
    if k == 'member_bloomed': return f"{p} upgrades {e['zone']}: {label(e['previous_card'])} -> {label(e['card_number'])}; damage carried over = {e['damage']}."
    if k == 'collab': return f"{p} moves {e['source']} to Collab (second attacker); hidden power +{e['holopower_added']}."
    if k == 'collab_returned_rested': return f"{p}'s previous Collab returns to {e['zone']} resting."
    if k == 'reset_completed': return f'{p} completes Reset: other stage characters become ready.'
    if k == 'main_completed' and e['performance_skipped']: return f"{p} skips attacks: starting player's first turn."
    if k == 'attack': return f"{p} {e['source']} attacks {e['target_player']} {e['target']}: {e['damage']} damage; target damage {e['total_damage']}/{e['hp']} HP."
    if k == 'member_down': return f"{p} {e['zone']} is defeated; character, upgrades and attachments go to Archive."
    if k == 'life_revealed': return f'{p} reveals one Life resource; {p} chooses its destination.'
    if k == 'life_attached': return f"{p} sends Life resource to {e['zone']}; Life remaining: {e['life_remaining']}."
    if k == 'center_promoted': return f"{p} moves {e['source']} to Center; rested={e['rested']}."
    if k == 'cheer_deck_empty': return f'{p} has no resource to reveal; play continues.'
    if k == 'game_over': return f"MATCH COMPLETE: winner {e['winner']}. Reason: {e['reason']}."
    return None


def board_line(game):
    parts = []
    for pid, side in game.players.items():
        center = side.zones['Center']
        center_label = f'{label(center.number)} ({center.hp + center.extra_hp - center.damage} HP left)' if center else 'empty'
        parts.append(f'{pid}: Life {len(side.life)}, hand {len(side.hand)}, deck {len(side.deck)}, Center {center_label}')
    return ' | '.join(parts)


def run_match(seed=42, verbose=True, pause=False, max_actions=3000):
    with redirect_stdout(io.StringIO()):
        game = make_game(seed)
    original = inventory(game)
    game.start()
    checks = check_invariants(game, original)
    actions_taken, event_cursor, displayed_turn = [], 0, None
    if verbose:
        print('HOLOBOT | REPRODUCIBLE BASIC MATCH | seed', seed)
        print('Two fixed 50-character decks + 20 resources + one leader each.')
        print('Card text, Support and leader skills are DISABLED. Printed attack stats apply.')
        print('Center = main attacker; Collab = second attacker; Bloom = upgrade.')
        print('Life = remaining defeat allowance; Archive = discard. Hidden cards stay hidden.\n')
    while not game.game_over:
        if len(actions_taken) >= max_actions:
            raise RuntimeError('Safety action limit reached: run is INCOMPLETE, no winner fabricated.')
        if game.phase == GamePhase.PLAYING and displayed_turn != game.current_turn:
            displayed_turn = game.current_turn
            if verbose:
                print(f'\nTURN {game.current_turn} | Player {game.active_player.player_id} | {game.turn_phase.name}')
                print(board_line(game))
                if pause:
                    input('Press Enter to demonstrate this turn...')
        pid = game.current_player_id
        action = choose_action(game.observation_for(pid), game.legal_actions(pid))
        actions_taken.append({'player_id': pid, 'action': action})
        game.apply_action(pid, action)
        checks += check_invariants(game, original)
        if verbose:
            for event in game.public_events[event_cursor:]:
                line = describe(event)
                if line:
                    print('  ' + line)
        event_cursor = len(game.public_events)
    counts = Counter(e['type'] for e in game.public_events)
    digest = hashlib.sha256(json.dumps(actions_taken, sort_keys=True).encode()).hexdigest()
    summary = {'rules_mode': 'basic', 'seed': seed, 'winner': game.winner,
               'reason': game.end_reason, 'turns': game.current_turn, 'actions': len(actions_taken),
               'checks_passed': checks, 'event_counts': dict(sorted(counts.items())),
               'action_sha256': digest, 'deck_sha256': hashlib.sha256(DECK_PATH.read_bytes()).hexdigest()}
    if verbose:
        print('\nFINAL BOARD | ' + board_line(game))
        print(f'PASS: {checks} invariant checks across {len(actions_taken)} actions; no cards lost or duplicated.')
        print('PASS: hidden-zone views checked after every action.')
        print('Replay action SHA-256:', digest)
    return summary, game.public_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--pause', action='store_true')
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--json-out', type=Path)
    args = parser.parse_args()
    summary, events = run_match(args.seed, not args.quiet, args.pause)
    if args.quiet:
        print(json.dumps(summary, indent=2))
    if args.json_out:
        args.json_out.write_text(json.dumps({'summary': summary, 'public_events': events}, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
