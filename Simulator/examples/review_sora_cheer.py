"""Replay the baseline Sora losses and branch each ordinary multi-target Cheer decision."""
import copy
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples.cheer_policy import CheerPolicy
from examples.compare_start01_policies import random_action
from examples.demo_start01_match import decide
from examples.demo_start01_setup import make_game


def choose(game, rng, scores):
    seat = game.current_player_id
    options = game.legal_actions(seat)
    return (decide(game.observation_for(seat), options, scores.__getitem__)
            if seat == 'A' else random_action(options, rng))


def branch_damage(game, rng, scores, action):
    branch = copy.deepcopy(game)
    stream = copy.deepcopy(rng)
    start = len(branch.public_events)
    branch.apply_action('A', action)
    while not branch.game_over and branch.current_turn == game.current_turn:
        branch.apply_action(branch.current_player_id, choose(branch, stream, scores))
    return sum(e['damage'] for e in branch.public_events[start:]
               if e['type'] == 'attack' and e['player_id'] == 'A')


def review(row):
    seed = row['seed']
    game, catalog = make_game(seed, rules_mode='start01')
    candidate = CheerPolicy(catalog)
    scores = candidate.scores
    rng = random.Random(f'holobot/random-legal/{seed}')
    digest = hashlib.sha256()
    game.start()
    choices = []
    while not game.game_over:
        seat = game.current_player_id
        action = choose(game, rng, scores)
        options = game.legal_actions(seat)
        if seat == 'A' and action['type'] == 'attach_cheer' and len(options) > 1:
            damage = {o['zone']: branch_damage(game, rng, scores, o) for o in options}
            proposed, reason = candidate.choose(game.observation_for(seat), options)
            choices.append(dict(turn=game.current_turn, cheer=game.pending_cheer.number,
                                proposed=proposed['zone'], reason=reason,
                                chosen=action['zone'], damage_by_recipient=damage))
        game.apply_action(seat, action)
        digest.update(json.dumps([seat, action], sort_keys=True).encode() + b'\n')
    if digest.hexdigest() != row['trace_sha256'] or game.winner != 'B':
        raise RuntimeError(f'Baseline replay mismatch for seed {seed}')
    return dict(seed=seed, trace_sha256=digest.hexdigest(), choices=choices)


if __name__ == '__main__':
    evidence = ROOT/'docs/evidence'
    baseline = json.loads((evidence/'start01_baseline.json').read_text())
    results = [review(row) for row in baseline['matches'] if row['bot_deck']=='Sora' and row['result']=='loss']
    (evidence/'sora_cheer_review.json').write_text(json.dumps(results, indent=2)+'\n')
    for row in results:
        better = [c for c in row['choices'] if max(c['damage_by_recipient'].values())>c['damage_by_recipient'][c['chosen']]]
        print(row['seed'], len(row['choices']), len(better), better[:1])
