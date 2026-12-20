"""Deck-swapped Life-policy matches and a branch audit of attacks and Sora's SP."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import pickle
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from engine.validation import inventory, check_invariants
from examples.collab_policy import CollabPolicy
from examples.coordinated_policy import CoordinatedPolicy
from examples.life_policy import LifePolicy
from examples.demo_start01_setup import make_game


def outcome(game, start, seat, initial_buzz=False):
    """Count cards actually removed from Life, including terminal transfers of only one card."""
    buzz=initial_buzz
    life=buzz_life=buzz_down=0
    for event in game.public_events[start:]:
        if event.get('player_id')==seat:
            continue
        if event['type']=='member_down':
            buzz=event['life_damage']==2
            buzz_down+=int(buzz)
        if event['type']=='life_attached':
            life+=1
            buzz_life+=int(buzz)
    return dict(win=game.game_over and game.winner==seat,life=life,buzz_life=buzz_life,buzz_down=buzz_down)


def at_tactical_choice(view, legal, action):
    if action['type']=='attack' or action.get('step')=='swap':
        return True
    return (view['players'][view['current_player_id']]['oshi']=='hSD01-001'
            and action['type'] in ('sp_oshi_skill','oshi_skill','end_main')
            and any(a['type']=='sp_oshi_skill' for a in legal))


def audit_turn(game,seat,policies,challenger=None):
    """Exhaust attacks, Sora SP activation/hold and swap targets; other decisions use the playing bots."""
    turn,start=game.current_turn,len(game.public_events)
    def walk(branch,held,path,explore,actors):
        while not branch.game_over and branch.current_turn==turn:
            pid=branch.current_player_id
            view=branch.observation_for(pid)
            legal=branch.legal_actions(pid)
            if held and pid==seat:
                legal=[a for a in legal if a['type']!='sp_oshi_skill']
            action,_=actors[pid].choose(view,legal)
            alternatives=[]
            if pid==seat and at_tactical_choice(view,legal,action):
                if action['type']=='attack':
                    alternatives=[(a,held) for a in legal if a['type']=='attack']
                elif action.get('step')=='swap':
                    alternatives=[(a,held) for a in legal]
                else:
                    sp=next(a for a in legal if a['type']=='sp_oshi_skill')
                    other,_=actors[pid].choose(view,[a for a in legal if a!=sp])
                    alternatives=[(sp,False),(other,True)]
            if explore and len(alternatives)>1:
                snapshot=pickle.dumps(branch)
                for a,hold in alternatives:
                    fork=pickle.loads(snapshot)
                    fork.apply_action(pid,a)
                    yield from walk(fork,hold,path+[a],True,actors)
                return
            if alternatives:
                path=path+[action]
            branch.apply_action(pid,action)
        yield outcome(branch,start,seat),path

    state=pickle.dumps(game)
    actual,path=next(walk(pickle.loads(state),False,[],False,policies))
    branches=list(walk(pickle.loads(state),False,[],True,policies))
    branches.append((actual,path))
    best,best_path=max(branches,key=lambda p:(p[0]['win'],p[0]['life'],p[0]['buzz_life']))
    trial={}
    if challenger is not None:
        revised, sequence=next(walk(pickle.loads(state),False,[],False,{**policies,seat:challenger}))
        trial=dict(revised=revised,revised_actions=sequence)
    return dict(**trial,turn=turn,actual=actual,actual_actions=path,best=best,best_actions=best_path,
                possible_buzz_down=max(x['buzz_down'] for x,_ in branches),
                possible_win=any(x['win'] for x,_ in branches))


def play(seed,seat,*,historical,audit,expected=None):
    game,catalog=make_game(seed,rules_mode='start01')
    other='A' if seat=='B' else 'B'
    policies={seat:CoordinatedPolicy(catalog) if historical else LifePolicy(catalog),
              other:CollabPolicy(catalog) if historical else CoordinatedPolicy(catalog)}
    challenger=LifePolicy(catalog) if historical else None
    old_inventory=inventory(game)
    game.start()
    trace=hashlib.sha256()
    stats={p:Counter() for p in policies}
    audits={p:[] for p in policies}
    checked=set()
    actual_checks=[]
    for _ in range(4000):
        pid=game.current_player_id
        view,legal=game.observation_for(pid),game.legal_actions(pid)
        action,_=policies[pid].choose(view,legal)
        key=(game.current_turn,pid)
        if audit and (not historical or pid==seat) and key not in checked and at_tactical_choice(view,legal,action):
            checked.add(key)
            row=audit_turn(game,pid,policies,challenger)
            audits[pid].append(row)
            actual_checks.append((pid,game.current_turn,len(game.public_events),row))
        last_turn=game.current_turn
        game.apply_action(pid,action)
        trace.update(json.dumps([pid,action],sort_keys=True).encode()+b'\n')
        if game.game_over or game.current_turn!=last_turn:
            for owner,turn,start,row in actual_checks:
                if outcome(game,start,owner)!=row['actual']:
                    raise AssertionError(f'Audit differs from actual turn {turn} of seed {seed}')
            actual_checks.clear()
        if game.game_over:break
    else:
        raise RuntimeError(f'Unfinished match {seed}')
    check_invariants(game,old_inventory)
    if expected and expected!=trace.hexdigest():
        raise AssertionError(f'Historical hash mismatch {seed}/{seat}')
    for p in policies:
        totals=outcome(game,0,p)
        stats[p].update({k:v for k,v in totals.items() if k!='win'})
        for a in audits[p]:
            stats[p]['audited_turns']+=1
            stats[p]['winning_opportunities']+=int(a['possible_win'])
            stats[p]['missed_wins']+=int(a['possible_win'] and not a['actual']['win'])
            stats[p]['missed_buzz_turns']+=int(a['possible_buzz_down']>a['actual']['buzz_down'])
    return dict(seed=seed,deck='Sora' if seat=='A' else 'AZKi',result='draw' if game.winner=='Draw'
                else 'win' if game.winner==seat else 'loss',turns=game.current_turn,trace_sha256=trace.hexdigest(),
                candidate=dict(stats[seat]),opponent=dict(stats[other]),audit_candidate=audits[seat],audit_opponent=audits[other])


def summarize(rows):
    counts={}
    for name in ('candidate','opponent'):
        totals=Counter()
        for r in rows:totals.update(r[name])
        counts[name]=dict(totals)
    counts['by_deck']={d:dict(Counter(r['result'] for r in rows if r['deck']==d)) for d in ('Sora','AZKi')}
    return counts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--historical',action='store_true')
    p.add_argument('--start-seed',type=int,default=5000)
    p.add_argument('--seeds',type=int,default=100)
    p.add_argument('--audit-seeds',type=int,default=10)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if not 0<=args.audit_seeds<=args.seeds or args.seeds<1:p.error('Invalid seed counts')
    expected={}
    if args.historical:
        prior=json.loads((ROOT/'docs/evidence/coordination_matches.json').read_text())
        expected={(r['seed'],r['deck']):r['trace_sha256'] for r in prior['matches']}
    rows=[play(n,s,historical=args.historical,audit=n<args.start_seed+args.audit_seeds,
               expected=expected[n,'Sora' if s=='A' else 'AZKi'] if args.historical else None)
          for n in range(args.start_seed,args.start_seed+args.seeds) for s in ('A','B')]
    summary=summarize(rows)
    args.output.write_text(json.dumps(dict(summary=summary,matches=rows),indent=2)+'\n')
    print(json.dumps(summary,indent=2))
