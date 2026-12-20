"""Audit AZKi declarations and SP from a common snapshot, then compare paired full games."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.validation import inventory,check_invariants
from examples.demo_start01_setup import make_game
from examples.limited_policy import LimitedPolicy
from examples.sora_transfer_policy import SoraTransferPolicy


def branch(original,agents,first,face,hold_sp=False):
    game=deepcopy(original)
    turn=game.current_turn
    before={p:len(s.life) for p,s in game.players.items()}
    injected=False
    for i in range(400):
        if game.game_over:
            break
        pid=game.current_player_id
        legal=game.legal_actions(pid)
        if game.current_turn==turn+2 and game.turn_phase.name=='PERFORMANCE':
            break
        if pid=='B' and game.current_turn==turn and hold_sp:
            legal=[a for a in legal if a['type']!='sp_oshi_skill']
        if i==0 and first is not None:
            action=first
        else:
            action,_=agents[pid].choose(game.observation_for(pid),legal)
        if (not injected and pid=='B' and game.current_turn==turn and
                (i==0 or hold_sp or (first and first['type']=='sp_oshi_skill')) and
                action.get('step')=='roll' and action.get('roll')):
            # Consume the engine's normal roll, varying only this Holomem die on the private copy.
            ordinary=game.rng.randint
            def forced(lo,hi):
                assert (lo,hi)==(1,6)
                ordinary(lo,hi)
                return face
            with patch.object(game.rng,'randint',side_effect=forced):
                game.apply_action(pid,action)
            injected=True
        else:
            game.apply_action(pid,action)
    else:
        raise RuntimeError('Replay exceeded action limit')
    ready=None if game.game_over else any(a['type']=='attack' for a in game.legal_actions('B'))
    return dict(taken=before['A']-len(game.players['A'].life),lost=before['B']-len(game.players['B'].life),
                ready=ready,winner=game.winner if game.game_over else None,varied=injected)


def fork(game,agents,legal,action,kind):
    if kind=='SP':
        alternatives=[('hold',None),('sp',next(a for a in legal if a['type']=='sp_oshi_skill'))]
        selected='sp' if action['type']=='sp_oshi_skill' else 'defer'
    else:
        alternatives=[('skip' if not a['roll'] else str(a.get('declare','natural')),a) for a in legal]
        selected=next(k for k,a in alternatives if a==action)
    rows={}
    for label,choice in alternatives:
        # Fixed declarations overwrite the natural face and consume exactly the same RNG draw.
        # A declined roll does not sample that die. Enumerate all faces of the unforced roll.
        faces=range(1,7) if label in ('natural','hold','sp') else (1,)
        rows[label]=[branch(game,agents,choice,f,hold_sp=(label=='hold')) for f in faces]
    return dict(kind=kind,turn=game.current_turn,power=len(game.players['B'].holopower),selected=selected,branches=rows)


def play(job):
    seed,first,variant,inspect=job
    game,c=make_game(seed,rules_mode='start01')
    azki=LimitedPolicy(c)
    if variant:
        from examples.azki_policy import AzkiPolicy
        azki=AzkiPolicy(c)
    agents={'A':SoraTransferPolicy(c),'B':azki}
    initial=inventory(game)
    game.start()
    setup=hashlib.sha256(json.dumps([[c.id for c in pile] for s in game.players.values()
                        for pile in (s.deck,s.cheer_deck)]).encode()).hexdigest()
    trace=hashlib.sha256()
    audits={}
    counts=Counter()
    for _ in range(4000):
        if game.game_over:
            break
        pid=game.current_player_id
        legal=game.legal_actions(pid)
        view=game.observation_for(pid)
        if legal[0]['type']=='choose_first':
            action=next(a for a in legal if a['first_player_id']==first)
        else:
            action,_=agents[pid].choose(view,legal)
        if pid=='B':
            selectable=any('declare' in a for a in legal)
            effect=view['pending_choice']['effect_id'] if selectable else None
            if selectable:
                counts[effect+(' declared' if 'declare' in action else ' free')]+=1
            if action['type']=='sp_oshi_skill':
                counts['SP']+=1
            kind=None
            if selectable:
                kind=effect
            elif any(a['type']=='sp_oshi_skill' for a in legal) and action['type'] in ('collab','sp_oshi_skill','end_main'):
                kind='SP'
            if inspect and kind and kind not in audits:
                audits[kind]=fork(game,agents,legal,action,kind)
        game.apply_action(pid,action)
        trace.update(json.dumps([pid,action],sort_keys=True).encode()+b'\n')
    else:
        raise RuntimeError('Unfinished match')
    check_invariants(game,initial)
    return dict(seed=seed,first=first,winner=game.winner,counts=counts,setup=setup,trace=trace.hexdigest(),audits=audits)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',type=int,default=11000)
    p.add_argument('--seeds',type=int,default=100)
    p.add_argument('--audit',type=int,default=10)
    p.add_argument('--variant',action='store_true')
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    jobs=[(n,seat,args.variant,n<args.start+args.audit) for n in range(args.start,args.start+args.seeds) for seat in ('A','B')]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(play,jobs))
    wins={seat:sum(r['winner']=='B' for r in rows if r['first']==seat) for seat in ('A','B')}
    args.output.write_text(json.dumps(dict(azki_wins=wins,matches=rows),indent=2)+'\n')
    print(wins)
