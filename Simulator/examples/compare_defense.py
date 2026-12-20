"""Paired deck-swapped matches and short same-position counterfactuals."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.validation import check_invariants, inventory
from examples.defensive_policy import DefensivePolicy
from examples.life_policy import LifePolicy
from examples.demo_start01_match import make_game


def short_branch(game, seat, policies, prior, stay):
    game = deepcopy(game)
    start = game.current_turn
    initial = len(game.public_events)
    def cards():
        return {p:len(s.life) for p,s in game.players.items()}
    before = cards()
    for _ in range(300):
        if game.game_over or game.current_turn > start+1:
            break
        actor = game.current_player_id
        bot = prior if stay and actor==seat and game.current_turn==start else policies[actor]
        action,_ = bot.choose(game.observation_for(actor),game.legal_actions(actor))
        game.apply_action(actor,action)
    else:
        raise RuntimeError('Branch did not finish')
    hits = [e['damage'] for e in game.public_events[initial:] if e['type']=='attack' and e['player_id']==seat]
    after = cards()
    other = next(p for p in before if p!=seat)
    return dict(life_lost=before[seat]-after[seat], life_taken=before[other]-after[other],
                attack_damage=sum(hits), winner=game.winner if game.game_over else None)


def play(job):
    seed,seat,audit = job
    game,catalog = make_game(seed,rules_mode='start01')
    prior = LifePolicy(catalog)
    other = 'B' if seat=='A' else 'A'
    policies = {seat:DefensivePolicy(catalog),other:prior}
    initial = inventory(game)
    trace = hashlib.sha256()
    moves = Counter()
    branches = []
    game.start()
    for _ in range(4000):
        if game.game_over:
            break
        actor = game.current_player_id
        view = game.observation_for(actor)
        options = game.legal_actions(actor)
        action,reason = policies[actor].choose(view,options)
        if actor==seat and (action['type']=='baton_pass' or (action['type']=='bloom' and reason)):
            center = view['players'][seat]['zones']['Center']
            label = 'Buzz' if center['card_number'] in policies[seat].buzz else str(center['level'])
            moves[action['type']+'_'+label] += 1
            if audit and (not branches or branches[-1]['turn'] != game.current_turn) and prior.choose(view,options)[0]!=action:
                branches.append(dict(turn=game.current_turn,action=action['type'],center=center['card_number'],
                        defense=short_branch(game,seat,policies,prior,False),
                        life_aware=short_branch(game,seat,policies,prior,True)))
        game.apply_action(actor,action)
        trace.update(json.dumps([actor,action],sort_keys=True).encode()+b'\n')
    else:
        raise RuntimeError('Match did not finish')
    check_invariants(game,initial)
    return dict(seed=seed,seat=seat,result='win' if game.winner==seat else 'draw' if game.winner=='Draw' else 'loss',
                moves=dict(moves),branches=branches,trace_sha256=trace.hexdigest())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',type=int,default=6000)
    p.add_argument('--seeds',type=int,default=100)
    p.add_argument('--audit',type=int,default=10)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    jobs=[(n,seat,n<args.start+args.audit) for n in range(args.start,args.start+args.seeds) for seat in ('A','B')]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(play,jobs))
    result={s:dict(Counter(r['result'] for r in rows if r['seat']==s)) for s in ('A','B')}
    args.output.write_text(json.dumps(dict(results=result,matches=rows),indent=2)+'\n')
    print(result)
