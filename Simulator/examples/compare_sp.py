"""Paired Sora SP timing matches and earliest differing-attack replays."""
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
from examples.demo_start01_setup import make_game
from examples.limited_policy import LimitedPolicy
from examples.sora_transfer_policy import SoraTransferPolicy


def replay(parent, policies, mode, zone=None):
    g=deepcopy(parent)
    turn=g.current_turn
    life={p:len(s.life) for p,s in g.players.items()}
    attacks=[]
    current_target=None
    activated=[]
    pulls=[]
    for step in range(450):
        if g.game_over or g.current_turn>turn+2:
            break
        pid=g.current_player_id
        legal=g.legal_actions(pid)
        if mode=='hold' and pid=='A' and g.current_turn==turn:
            legal=[a for a in legal if a['type']!='sp_oshi_skill']
        if mode=='pull' and step==0:
            move=next(a for a in legal if a['type']=='sp_oshi_skill')
        elif mode=='pull' and step==1 and legal[0].get('step')=='swap':
            move=next(a for a in legal if a['zone']==zone)
        else:
            move,_=policies[pid].choose(g.observation_for(pid),legal)
        t=g.current_turn
        if move['type']=='attack':
            current_target=g.passive_player.zones[move['target']].id
        start=len(g.public_events)
        g.apply_action(pid,move)
        for e in g.public_events[start:]:
            if pid=='A' and e['type']=='oshi_skill_used' and e['effect_id']=='hSD01-001.sp_oshi':
                activated.append(t)
            if e['type']=='oshi_swap' and e['player_id']=='A':
                pulls.append([t,e['back']])
            if e['type']=='attack' and t==turn:
                attacks.append([e['source'],e['art_index'],current_target,e['target_card'],e['damage']])
    else:
        raise RuntimeError('Replay exceeded action limit')
    return dict(taken=life['B']-len(g.players['B'].life),lost=life['A']-len(g.players['A'].life),
                winner=g.winner if g.game_over else None,attacks=attacks,sp_turns=activated,pulls=pulls)


def audit(g, policies, view):
    enemy=view['players']['B']
    zones=[z for z,c in enemy['zones'].items() if z.startswith('Back') and c and enemy['zones']['Center']]
    hold=replay(g,policies,'hold')
    options=[dict(zone=z,**replay(g,policies,'pull',z)) for z in zones or [None]]
    if all(o['attacks']==hold['attacks'] for o in options):
        return None
    public={z:dict(number=c['card_number'],hp_left=c['hp']-c['damage'],cheer=sum(
        a.get('card_type')=='Cheer' for a in c['attached'])) for z,c in enemy['zones'].items() if c}
    return dict(turn=g.current_turn,board=public,own_life=view['players']['A']['life_count'],
                enemy_life=enemy['life_count'],hold=hold,pulls=options,normal=replay(g,policies,'normal'))


def play(job):
    seed,first,variant,inspect=job
    g,c=make_game(seed,rules_mode='start01')
    policies={'A':SoraTransferPolicy(c),'B':LimitedPolicy(c)}
    if variant:
        from examples.sp_policy import SPPolicy
        policies['A']=SPPolicy(c)
    original=inventory(g)
    g.start()
    setup=hashlib.sha256(json.dumps([[x.id for x in pile] for s in g.players.values()
                        for pile in (s.deck,s.cheer_deck)]).encode()).hexdigest()
    trace=hashlib.sha256()
    fork=None
    used=False
    for _ in range(4000):
        if g.game_over:
            break
        pid=g.current_player_id
        legal=g.legal_actions(pid)
        v=g.observation_for(pid)
        if legal[0]['type']=='choose_first':
            move=next(a for a in legal if a['first_player_id']==first)
        else:
            move,_=policies[pid].choose(v,legal)
        if inspect and pid=='A' and fork is None and any(a['type']=='sp_oshi_skill' for a in legal):
            fork=audit(g,policies,v)
        if move['type']=='sp_oshi_skill' and pid=='A':
            used=True
        trace.update(json.dumps([pid,move],sort_keys=True).encode()+b'\n')
        g.apply_action(pid,move)
    else:
        raise RuntimeError('Unfinished match')
    check_invariants(g,original)
    return dict(seed=seed,first=first,winner=g.winner,sp=used,setup=setup,trace=trace.hexdigest(),audit=fork)


def summary(rows):
    wins={p:sum(r['winner']=='A' for r in rows if r['first']==p) for p in ('A','B')}
    forks=[r['audit'] for r in rows if r['audit']]
    counts=Counter()
    for f in forks:
        actual=f['normal']
        counts['branches']+=1+len(f['pulls'])
        def rank(o):
            return (int(o['winner']=='A')-int(o['winner']=='B'),o['taken']-o['lost'])
        counts['better_hold']+=rank(f['hold'])>rank(actual)
        counts['better_pull']+=any(rank(o)>rank(actual) for o in f['pulls'])
        counts['better_any']+=max(rank(o) for o in [f['hold'],*f['pulls']])>rank(actual)
    return dict(wins=wins,sp=sum(r['sp'] for r in rows),forks=len(forks),**counts)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start',type=int,default=10000)
    parser.add_argument('--seeds',type=int,default=100)
    parser.add_argument('--audit',type=int,default=30)
    parser.add_argument('--variant',action='store_true')
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    jobs=[(n,p,args.variant,n<args.start+args.audit) for n in range(args.start,args.start+args.seeds) for p in ('A','B')]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(play,jobs))
    totals=summary(rows)
    args.output.write_text(json.dumps(dict(summary=totals,matches=rows),indent=2)+'\n')
    print(totals)
