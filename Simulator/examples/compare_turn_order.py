"""Measure both starting orders for the same shuffled Start01 matchup."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.validation import check_invariants,inventory
from examples.demo_start01_setup import make_game
from examples.limited_policy import LimitedPolicy
from examples.sora_transfer_policy import SoraTransferPolicy

SEATS=('A','B')


class HoldRegularPolicy(LimitedPolicy):
    """Experimental control that always saves the regular skill's Holo Power."""
    def choose(self, view, actions):
        return super().choose(view,[a for a in actions if a['type']!='oshi_skill'])


def rest_of_turn(game, agents, hold=False):
    turn=game.current_turn
    before=len(game.players['B'].life)
    while not game.game_over and game.current_turn==turn:
        pid=game.current_player_id
        legal=game.legal_actions(pid)
        if pid=='A' and hold:
            legal=[a for a in legal if a['type']!='oshi_skill']
        move,_=agents[pid].choose(game.observation_for(pid),legal)
        game.apply_action(pid,move)
    return dict(life=before-len(game.players['B'].life),win=game.game_over and game.winner=='A')


def audit_activation(game,agents,reviewer):
    recommended,_=reviewer.choose(game.observation_for('A'),game.legal_actions('A'))
    original=deepcopy(game)
    hold=rest_of_turn(original,agents,hold=True)
    paid=deepcopy(game)
    paid.apply_action('A',dict(type='oshi_skill'))
    options=paid.legal_actions('A')
    if not options or options[0].get('step')!='reattach':
        return dict(turn=game.current_turn,chosen=None,hold=hold,branches=[],paid=rest_of_turn(paid,agents))
    if recommended['type']=='oshi_skill':
        revised,_=reviewer.choose(paid.observation_for('A'),options)
    else:
        revised=None
    chosen,_=agents['A'].choose(paid.observation_for('A'),options)
    branches=[]
    for move in options:
        fork=deepcopy(paid)
        fork.apply_action('A',move)
        branches.append(dict(action=move,**rest_of_turn(fork,agents)))
    return dict(turn=game.current_turn,chosen=chosen,reviewed=revised,hold=hold,branches=branches)


def play(job):
    seed,first,audit,policy=job
    g,catalog=make_game(seed,rules_mode='start01')
    base=LimitedPolicy(catalog)
    agents={'A':base,'B':base}
    reviewer=SoraTransferPolicy(catalog) if policy=='transfer' or audit else None
    if policy=='transfer':
        agents['A']=reviewer
    elif policy=='hold':
        agents['A']=HoldRegularPolicy(catalog)
    initial=inventory(g)
    g.start()
    decks=[[c.id for c in pile] for seat in SEATS for pile in (g.players[seat].deck,g.players[seat].cheer_deck)]
    setup=hashlib.sha256(json.dumps(decks).encode()).hexdigest()
    trace=hashlib.sha256()
    stats={p:dict(first_art=None,first_art_global=None,performances=0,empty=0) for p in SEATS}
    first_life=None
    audits=[]
    pending=None
    skills=Counter()
    for _ in range(4000):
        if g.game_over:
            break
        pid=g.current_player_id
        options=g.legal_actions(pid)
        if options[0]['type']=='choose_first':
            action=next(a for a in options if a['first_player_id']==first)
        else:
            action,_=agents[pid].choose(g.observation_for(pid),options)
        if audit and pid=='A' and action['type']=='oshi_skill':
            result=audit_activation(g,agents,reviewer)
            audits.append(result)
            actual=next((b for b in result['branches'] if b['action']==result['chosen']),result.get('paid'))
            pending=(g.current_turn,len(g.players['B'].life),actual)
        turn=g.current_turn
        start=len(g.public_events)
        g.apply_action(pid,action)
        trace.update(json.dumps([pid,action],sort_keys=True).encode()+b'\n')
        if pending and (g.game_over or g.current_turn!=pending[0]):
            assert pending[1]-len(g.players['B'].life)==pending[2]['life']
            assert (g.game_over and g.winner=='A')==pending[2]['win']
            pending=None
        for event in g.public_events[start:]:
            if event['type']=='oshi_skill_used' and event['player_id']=='A':
                skills[event['effect_id']]+=1
            if event['type']=='main_completed' and not event['performance_skipped']:
                row=stats[pid]
                row['performances']+=1
                if any(a['type']=='attack' for a in g.legal_actions(pid)):
                    if row['first_art'] is None:
                        row['first_art']=(turn+1)//2
                        row['first_art_global']=turn
                else:
                    row['empty']+=1
            elif event['type']=='life_attached' and first_life is None:
                first_life='A' if event['player_id']=='B' else 'B'
    else:
        raise RuntimeError('Match exceeded action limit')
    check_invariants(g,initial)
    return dict(seed=seed,first=first,winner=g.winner,first_life=first_life,stats=stats,
                setup=setup,trace=trace.hexdigest(),transfers=audits,sora_skills=skills)


def summarize(rows):
    results={}
    for first in SEATS:
        games=[r for r in rows if r['first']==first]
        detail={}
        for p in SEATS:
            turns=[r['stats'][p]['first_art'] for r in games if r['stats'][p]['first_art'] is not None]
            detail[p]=dict(wins=sum(r['winner']==p for r in games),first_life=sum(r['first_life']==p for r in games),
                           first_art_median=median(turns) if turns else None,never_had_art=len(games)-len(turns),
                           empty=sum(r['stats'][p]['empty'] for r in games),
                           performances=sum(r['stats'][p]['performances'] for r in games))
        results[first]=detail
    transitions=Counter()
    pairs={}
    for r in rows:
        pairs.setdefault(r['seed'],{})[r['first']]=r
    for pair in pairs.values():
        assert pair['A']['setup']==pair['B']['setup']
        transitions[pair['A']['winner']+pair['B']['winner']]+=1
    audited=branches=missed_life=missed_wins=0
    for r in rows:
        for f in r['transfers']:
            candidates=f['branches']
            actual=next((c for c in candidates if c['action']==f['chosen']),f.get('paid'))
            outcomes=[*candidates,f['hold']]
            audited+=1
            branches+=len(outcomes) if candidates else 2
            missed_life+=any(c['life']>actual['life'] and c['win']>=actual['win'] for c in outcomes)
            missed_wins+=any(c['win'] and not actual['win'] for c in outcomes)
    return dict(by_first=results,paired_winners=transitions,activations=audited,branches=branches,
                missed_life=missed_life,missed_wins=missed_wins)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',type=int,default=9000)
    p.add_argument('--seeds',type=int,default=100)
    p.add_argument('--audit',type=int,default=10)
    p.add_argument('--sora-policy',choices=('limited','transfer','hold'),default='limited')
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    jobs=[(n,s,n<args.start+args.audit,args.sora_policy) for n in range(args.start,args.start+args.seeds) for s in SEATS]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(play,jobs))
    summary=summarize(rows)
    args.output.write_text(json.dumps(dict(sora=args.sora_policy,azki='limited',
                                          summary=summary,matches=rows),indent=2)+'\n')
    print(json.dumps(summary))
