"""Load the exact Sora/AZKi decks and verify seeded setup; stop before turn play.

Run this file directly in IntelliJ. No packages beyond Python's standard library.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.deck_validator import validate_and_prepare_deck
from engine.game import Game, GamePhase
from engine.player_side import PlayerSide
from engine.validation import check_invariants, inventory


def make_game(seed=42, data_dir=DEFAULT_DATA_DIR, *, rules_mode="setup_preview"):
    directory = Path(data_dir)
    catalog = CardCatalog.load(directory, effects_enabled=rules_mode == "start01")
    players = []
    for pid, deck_id in [('A', 'start01_sora'), ('B', 'start01_azki')]:
        document = catalog.load_deck(directory / 'decks' / (deck_id + '.json'))
        oshi, main, cheers, valid, message = validate_and_prepare_deck(document, catalog=catalog)
        if not valid:
            raise ValueError(message)
        players.append(PlayerSide(pid, document['name'], oshi, main, cheers))
    return Game(*players, seed=seed, rules_mode=rules_mode), catalog


def choose_setup_action(view, actions):
    """Use only a player's observation and legal actions; never hidden state."""
    if not actions:
        raise RuntimeError('Unexpected setup decision with no legal actions')
    kind = actions[0]['type']
    if kind == 'choose_first':
        return next(a for a in actions if a['first_player_id'] == 'A')
    if kind == 'choose_center':
        return next(a for a in actions if a['card_id'] is not None)
    if kind == 'choose_penalty':
        a = actions[0]
        return {'type': kind, 'ordered_card_ids': a['candidate_card_ids'][:a['count']]}
    if kind == 'finish_back':
        return next((a for a in actions if a['type'] == 'place_back'), actions[0])
    return actions[0]


def run_preview(seed=42, data_dir=DEFAULT_DATA_DIR, max_actions=200):
    game, catalog = make_game(seed, data_dir)
    composition = {pid: {'oshi': s.oshi.number, 'main_count': len(s.deck),
        'main_types': dict(Counter(c.cardType for c in s.deck)),
        'cheer_count': len(s.cheer_deck)} for pid, s in game.players.items()}
    original = inventory(game)
    game.start()
    checks = check_invariants(game, original)
    actions_taken = []
    while not game.game_over and game.phase != GamePhase.FIRST_TURN_PENDING:
        if len(actions_taken) >= max_actions:
            raise RuntimeError('Setup action limit reached: preview INCOMPLETE')
        pid = game.current_player_id
        action = choose_setup_action(game.observation_for(pid), game.legal_actions(pid))
        actions_taken.append({'player_id': pid, 'action': action})
        game.apply_action(pid, action)
        checks += check_invariants(game, original)
    for pid, side in game.players.items():
        composition[pid]['life_count_after_setup'] = len(side.life)
    directory = Path(data_dir)
    hashes = {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in [directory / 'cards.json', directory / 'effects.json',
                           directory / 'decks/start01_sora.json', directory / 'decks/start01_azki.json']}
    summary = {'rules_mode': 'setup_preview', 'seed': seed,
        'setup_complete': game.phase == GamePhase.FIRST_TURN_PENDING,
        'full_match_played': False, 'full_gameplay_ready': False,
        'phase': game.phase.value, 'winner': game.winner, 'end_reason': game.end_reason,
        'actions': len(actions_taken), 'checks_passed': checks,
        'card_definitions': len(catalog.card_ids), 'effect_text_entries': len(catalog.effect_ids),
        'implemented_effects': 0, 'decks': composition,
        'action_sha256': hashlib.sha256(json.dumps(actions_taken, sort_keys=True).encode()).hexdigest(),
        'data_sha256': hashes,
        'next_requirement': 'Implement and test effect handlers before enabling turn play for these decks.'}
    return summary, game.public_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument('--json-out', type=Path)
    args = parser.parse_args()
    summary, events = run_preview(args.seed, args.data_dir)
    print('HOLOBOT | START01 DATA INTEGRATION | SETUP PREVIEW ONLY')
    print('Exact decks: 34 Holomem + 16 Support + 20 Cheer + 1 Oshi per player.')
    print('Card effects are NOT implemented. This preview stops before turn play.')
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if args.json_out:
        args.json_out.write_text(json.dumps({'summary': summary, 'public_events': events},
                                           ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
