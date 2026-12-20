"""Replay ten consecutive Sora games and try every legal Collab in each multi-candidate position."""
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples.cheer_policy import CheerPolicy
from examples.collab_policy import CollabPolicy
from examples.demo_start01_match import decide
from examples.demo_start01_setup import make_game


def choose(game, policy):
    pid = game.current_player_id
    legal = game.legal_actions(pid)
    view = game.observation_for(pid)
    return policy.choose(view, legal)[0] if pid=='A' else decide(view, legal, policy.scores.__getitem__)


def branch(game, action, policy):
    match = copy.deepcopy(game)
    start = len(match.public_events)
    match.apply_action('A', action)
    while not match.game_over and match.current_turn == game.current_turn:
        match.apply_action(match.current_player_id, choose(match, policy))
    events = match.public_events[start:]
    attacks = [e for e in events if e['type']=='attack' and e['player_id']=='A']
    return dict(card=game.players['A'].zones[action['zone']].number,
                arts=[(e['source'],e['art_index']+1) for e in attacks],
                damage=sum(e['damage'] for e in attacks),
                knockouts=sum(e['type']=='member_down' and e['player_id']=='B' for e in events),
                effects=[e['effect_id'] for e in events if e['type']=='effect_started' and
                         e['player_id']=='A' and e['effect_id'].endswith('.collab')])


def review(row):
    game, catalog = make_game(row['seed'], rules_mode='start01')
    policy = CheerPolicy(catalog)
    revised = CollabPolicy(catalog)
    game.start()
    digest = hashlib.sha256()
    choices = []
    while not game.game_over:
        seat = game.current_player_id
        action = choose(game, policy)
        if seat=='A' and action['type']=='collab':
            options = [a for a in game.legal_actions(seat) if a['type']=='collab']
            if len(options)>1:
                proposed, reason = revised.choose(game.observation_for(seat), game.legal_actions(seat))
                choices.append(dict(turn=game.current_turn, chosen=action['zone'], proposed=proposed['zone'], reason=reason,
                                    branches={a['zone']:branch(game,a,policy) for a in options}))
        game.apply_action(seat, action)
        digest.update(json.dumps([seat,action],sort_keys=True).encode()+b'\n')
    if digest.hexdigest()!=row['trace_sha256']:
        raise ValueError(f"Replay mismatch for seed {row['seed']}")
    return dict(seed=row['seed'],trace_sha256=digest.hexdigest(),choices=choices)


if __name__=='__main__':
    evidence=ROOT/'docs/evidence'
    matches=json.loads((evidence/'cheer_head_to_head.json').read_text())['matches']
    result=[review(r) for r in matches if r['deck']=='Sora' and 2000<=r['seed']<2010]
    (evidence/'sora_collab_review.json').write_text(json.dumps(result,indent=2)+'\n')
