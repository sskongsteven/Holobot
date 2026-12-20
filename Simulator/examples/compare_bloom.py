"""Run deck-swapped matches and follow each searched holomem through its owner's next turn."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.validation import check_invariants, inventory
from examples.defensive_policy import DefensivePolicy
from examples.bloom_policy import BloomPolicy
from examples.demo_start01_match import make_game


class SearchTracker:
    def __init__(self):
        self.rows = []
        self.live = {}
        self.hits = {}
        self.last_attack = None
        self.contributors = ()

    def observe(self, game, pid, action, turn, events, source_target):
        side = game.players[pid]
        step = action.get('step')
        if step=='search' and action.get('card_id') is not None:
            picks = [action['card_id']]
        elif step=='look_and_order':
            picks = action['take']
        else:
            picks = []
        for cid in picks:
            card = next(c for c in side.hand if c.id==cid)
            if card.cardType!='Holomem':
                continue
            row = dict(turn=turn,seat=pid,source='Great PC' if step=='search' else 'First Gravity',
                       copy=cid,number=card.number,level=card.level,bloom=False,art=False,life=False)
            self.rows.append(row)
            self.live[(pid,cid)]=row
        if action['type']=='bloom':
            row=self.live.get((pid,action['card_id']))
            if row:
                row['bloom']=True
        if source_target:
            self.last_attack = source_target
        for e in events:
            if e['type']=='turn_started':
                self.hits.clear()
                self.contributors=()
            elif e['type']=='attack':
                actor,cid,target_id=self.last_attack
                row=self.live.get((actor,cid))
                if row:
                    row['art']=True
                    if e['damage']>0:
                        self.hits.setdefault(target_id,[]).append(row)
                self.last_attack=None
            elif e['type']=='member_down':
                self.contributors=self.hits.pop(target_id,[])
            elif e['type']=='life_attached':
                for row in self.contributors:
                    row['life']=True
        # End the window on leaving hand/stage or when the next own turn has finished.
        for key,row in list(self.live.items()):
            owner,cid=key
            player=game.players[owner]
            if (game.current_turn>row['turn']+2 or
                not any(c and c.id==cid for c in [*player.hand,*player.zones.values()])):
                del self.live[key]


def play(job):
    seed,seat=job
    game,catalog=make_game(seed,rules_mode='start01')
    other='B' if seat=='A' else 'A'
    agents={seat:BloomPolicy(catalog),other:DefensivePolicy(catalog)}
    original=inventory(game)
    tracker=SearchTracker()
    digest=hashlib.sha256()
    game.start()
    for _ in range(4000):
        if game.game_over:
            break
        pid=game.current_player_id
        legal=game.legal_actions(pid)
        action,_=agents[pid].choose(game.observation_for(pid),legal)
        actors=None
        if action['type']=='attack':
            actors=(pid,game.active_player.zones[action['source']].id,game.passive_player.zones[action['target']].id)
        turn=game.current_turn
        start=len(game.public_events)
        game.apply_action(pid,action)
        tracker.observe(game,pid,action,turn,game.public_events[start:],actors)
        digest.update(json.dumps([pid,action],sort_keys=True).encode()+b'\n')
    else:
        raise RuntimeError('Unfinished match')
    check_invariants(game,original)
    return dict(seed=seed,seat=seat,winner=game.winner,trace=digest.hexdigest(),searches=tracker.rows)


def summary(rows):
    results={s:dict(Counter('win' if r['winner']==s else 'draw' if r['winner']=='Draw' else 'loss'
                            for r in rows if r['seat']==s)) for s in ('A','B')}
    usage={}
    for r in rows:
        for pick in r['searches']:
            name=('Bloom-aware' if pick['seat']==r['seat'] else 'Defensive')+' / '+pick['source']
            group=usage.setdefault(name,Counter())
            group.update(dict(picks=1,bloom=int(pick['bloom']),art=int(pick['art']),life=int(pick['life'])))
    return dict(results=results,usage=usage)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',type=int,default=7200)
    p.add_argument('--seeds',type=int,default=100)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    jobs=[(n,s) for n in range(args.start,args.start+args.seeds) for s in ('A','B')]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(play,jobs))
    totals=summary(rows)
    args.output.write_text(json.dumps(dict(**totals,matches=rows),indent=2)+'\n')
    print(json.dumps(totals))
