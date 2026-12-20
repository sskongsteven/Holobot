"""Compare Limited Support timing and fork legal alternatives from identical snapshots."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.validation import inventory,check_invariants
from examples.bloom_policy import BloomPolicy
from examples.limited_policy import LimitedPolicy
from examples.demo_start01_setup import make_game


def branch(original, seat, agents, forced):
    game=deepcopy(original)
    initial=game.current_turn
    other='A' if seat=='B' else 'B'
    own_life=len(game.players[seat].life)
    enemy_life=len(game.players[other].life)
    if forced is not None:
        game.apply_action(seat,forced)
    ready=None
    for _ in range(400):
        if game.game_over:
            break
        pid=game.current_player_id
        legal=game.legal_actions(pid)
        if game.current_turn>=initial+2 and game.turn_phase.name=='PERFORMANCE':
            ready=any(a['type']=='attack' for a in legal)
            break
        view=game.observation_for(pid)
        if forced is None and game.current_turn==initial and pid==seat:
            blocked=[a for a,_ in agents[seat].options(view['players'][seat],legal)]
            legal=[a for a in legal if a not in blocked]
        action,_=agents[pid].choose(view,legal)
        game.apply_action(pid,action)
    else:
        raise RuntimeError('Branch exceeded step limit')
    return dict(taken=enemy_life-len(game.players[other].life),lost=own_life-len(game.players[seat].life),
                next_art=ready,winner=game.winner if game.game_over else None)


def play(job):
    seed,seat,audit=job
    game,catalog=make_game(seed,rules_mode='start01')
    challenger=LimitedPolicy(catalog)
    other='A' if seat=='B' else 'B'
    agents={seat:challenger,other:BloomPolicy(catalog)}
    initial=inventory(game)
    trace=hashlib.sha256()
    spent={p:Counter() for p in agents}
    fork=None
    game.start()
    for _ in range(4000):
        if game.game_over:
            break
        pid=game.current_player_id
        legal=game.legal_actions(pid)
        view=game.observation_for(pid)
        side=view['players'][pid]
        action,_=agents[pid].choose(view,legal)
        options=challenger.options(side,legal)
        number=next((n for a,n in options if a==action),None)
        if number:
            spent[pid][number]+=1
        # One comparable multi-card decision per audited match. Every legal copy/payment gets a branch.
        if (audit and fork is None and seat==pid and len({n for _,n in options})>=2
                and (number or action['type']=='end_main')):
            fork=dict(turn=game.current_turn,selected=action if number else None,
                      choices=[dict(card=n,action=a,**branch(game,seat,agents,a)) for a,n in options])
            fork['choices'].append(dict(card='hold',action=None,**branch(game,seat,agents,None)))
        trace.update(json.dumps([pid,action],sort_keys=True).encode()+b'\n')
        game.apply_action(pid,action)
    else:
        raise RuntimeError('Match exceeded step limit')
    check_invariants(game,initial)
    return dict(seed=seed,seat=seat,winner=game.winner,sha256=trace.hexdigest(),support=spent,audit=fork)


def summarize(rows):
    outcomes={seat:dict(Counter('win' if r['winner']==seat else 'draw' if r['winner']=='Draw' else 'loss'
                                for r in rows if r['seat']==seat)) for seat in ('A','B')}
    forks=[r['audit'] for r in rows if r['audit']]
    stats={}
    for key in ('selected','hold'):
        sample=[next(c for c in f['choices'] if c['action']==(f['selected'] if key=='selected' else None)) for f in forks]
        stats[key]=dict(life_taken=sum(c['taken'] for c in sample),life_lost=sum(c['lost'] for c in sample),
                        payable=sum(c['next_art'] is True for c in sample),
                        next_performance=sum(c['next_art'] is not None for c in sample))
    return dict(results=outcomes,forks=len(forks),branches=sum(len(f['choices']) for f in forks),audit=stats)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',type=int,default=8100)
    p.add_argument('--seeds',type=int,default=100)
    p.add_argument('--audit',type=int,default=10)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    jobs=[(n,s,n<args.start+args.audit) for n in range(args.start,args.start+args.seeds) for s in ('A','B')]
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        rows=list(executor.map(play,jobs))
    summary=summarize(rows)
    args.output.write_text(json.dumps(dict(**summary,matches=rows),indent=2)+'\n')
    print(json.dumps(summary))
