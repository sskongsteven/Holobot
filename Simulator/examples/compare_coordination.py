"""Fresh deck-swapped matches, with same-turn alternative-placement checks on the first paired seeds."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.validation import inventory, check_invariants
from examples.collab_policy import CollabPolicy
from examples.coordinated_policy import CoordinatedPolicy
from examples.demo_start01_setup import make_game
from examples.review_coordination import old_prediction, continue_turn


def play(seed, candidate, audit):
    game,catalog = make_game(seed,rules_mode='start01')
    old, new = CollabPolicy(catalog), CoordinatedPolicy(catalog)
    opponent = 'B' if candidate=='A' else 'A'
    policies = {candidate:new,opponent:old}
    stats = {p:Counter() for p in policies}
    original = inventory(game)
    game.start()
    trace = hashlib.sha256()
    pending = None
    for _ in range(4000):
        pid = game.current_player_id
        policy = policies[pid]
        view = game.observation_for(pid)
        legal = game.legal_actions(pid)
        action,_ = policy.choose(view,legal)
        if action['type']=='attach_cheer':
            zone = action['zone']
            predicted = new.project(view,zone)[0] if pid==candidate else old_prediction(view,old,zone)
            zones = view['players'][pid]['zones']
            member = zones[predicted]['card_id'] if predicted else None
            pending = (pid,game.current_turn,member,predicted)
            stats[pid]['cheer_turns']+=1
            if predicted:
                stats[pid]['predicted']+=1
            if audit and len(legal)>1:
                branches={a['zone']:continue_turn(game,pid,a,policies) for a in legal}
                stats[pid]['audited_decisions']+=1
                for metric in ('payable_arts','arts','knockouts'):
                    gap=max(v[metric] for v in branches.values())-branches[zone][metric]
                    stats[pid]['missed_'+metric]+=gap
                    stats[pid]['turns_missing_'+metric]+=int(gap>0)
        if action['type']=='collab' and pending and pending[:2]==(pid,game.current_turn):
            if pending[2] is not None:
                stats[pid]['comparable']+=1
                actual = view['players'][pid]['zones'][action['zone']]['card_id']
                stats[pid]['member_mismatch']+=int(actual!=pending[2])
                stats[pid]['zone_mismatch']+=int(action['zone']!=pending[3])
            pending=None
        start=len(game.public_events)
        game.apply_action(pid,action)
        for e in game.public_events[start:]:
            if e['type']=='attack':
                stats[e['player_id']]['executed_arts']+=1
            if e['type']=='member_down':
                attacker='A' if e['player_id']=='B' else 'B'
                stats[attacker]['knockouts']+=1
        trace.update(json.dumps([pid,action],sort_keys=True).encode()+b'\n')
        if game.game_over: break
    else:
        raise RuntimeError(f'Unfinished game at seed {seed}')
    check_invariants(game,original)
    result='draw' if game.winner=='Draw' else 'win' if game.winner==candidate else 'loss'
    return dict(seed=seed,deck='Sora' if candidate=='A' else 'AZKi',result=result,turns=game.current_turn,
                coordinated=dict(stats[candidate]),collab=dict(stats[opponent]),trace_sha256=trace.hexdigest())


def summarize(rows):
    outcomes = {deck:dict(Counter(r['result'] for r in rows if r['deck']==deck)) for deck in ('Sora','AZKi')}
    metrics = {}
    for policy in ('coordinated','collab'):
        counts = Counter()
        for row in rows:
            counts.update(row[policy])
        metrics[policy] = dict(counts)
    return dict(by_coordinated_deck=outcomes,metrics=metrics)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-seed',type=int,default=4000)
    parser.add_argument('--seeds',type=int,default=100)
    parser.add_argument('--audit-seeds',type=int,default=5)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not 0<=args.audit_seeds<=args.seeds or args.seeds<1:
        parser.error('Choose a positive seed count and an audit count within that range.')
    rows=[play(seed,p,seed<args.start_seed+args.audit_seeds)
          for seed in range(args.start_seed,args.start_seed+args.seeds) for p in ('A','B')]
    report=dict(start_seed=args.start_seed,seeds=args.seeds,audit_seeds=args.audit_seeds,summary=summarize(rows),matches=rows)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['summary'],indent=2))
