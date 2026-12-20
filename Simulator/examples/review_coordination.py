"""Track Cheer predictions against actual Collabs and replay alternative placements to the end of the turn."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.enums import TurnPhase
from examples.cheer_policy import CheerPolicy
from examples.collab_policy import CollabPolicy
from examples.demo_start01_setup import make_game


def old_prediction(view, policy, recipient):
    zones = view['players'][view['current_player_id']]['zones']
    ready = [z for z,c in zones.items() if z.startswith('Back') and c and not c['rested']]
    if zones['Collab'] or not ready:
        return None
    return max(ready,key=lambda z:(len(zones[z]['attached']) + (recipient==z),policy.scores[zones[z]['card_number']]))


def continue_turn(game, seat, action, policies):
    branch = copy.deepcopy(game)
    turn = branch.current_turn
    first_event = len(branch.public_events)
    branch.apply_action(seat,action)
    source = member = None
    payable_arts = None
    while not branch.game_over and branch.current_turn == turn:
        pid = branch.current_player_id
        legal = branch.legal_actions(pid)
        if (pid==seat and branch.turn_phase==TurnPhase.PERFORMANCE and payable_arts is None
                and any(a['type']=='end_performance' for a in legal)):
            payable_arts = sorted({(a['source'],a['art_index']+1) for a in legal if a['type']=='attack'})
        a,_ = policies[pid].choose(branch.observation_for(pid),legal)
        if pid == seat and a['type']=='collab':
            source = a['zone']
            member = branch.players[pid].zones[source].id
        branch.apply_action(pid,a)
    events = branch.public_events[first_event:]
    attacks = [e for e in events if e['type']=='attack' and e['player_id']==seat]
    return dict(collab=source, member=member, payable_arts=len(payable_arts or []),
                opening_arts=payable_arts or [], arts=len(attacks), damage=sum(e['damage'] for e in attacks),
                knockouts=sum(e['type']=='member_down' and e['player_id']!=seat for e in events))


def review(row, candidate_class):
    seat = 'A' if row['deck']=='Sora' else 'B'
    game,catalog = make_game(row['seed'],rules_mode='start01')
    previous = CollabPolicy(catalog)
    candidate = candidate_class(catalog) if candidate_class else None
    policies = {seat:previous, 'B' if seat=='A' else 'A':CheerPolicy(catalog)}
    digest = hashlib.sha256()
    game.start()
    turns = []
    while not game.game_over:
        pid = game.current_player_id
        view = game.observation_for(pid)
        legal = game.legal_actions(pid)
        action,_ = policies[pid].choose(view,legal)
        if pid==seat and action['type']=='attach_cheer':
            predicted = old_prediction(view,previous,action['zone'])
            zones = view['players'][pid]['zones']
            branches = {a['zone']:continue_turn(game,seat,a,policies) for a in legal}
            def prediction(z):
                return dict(zone=z, member=zones[z]['card_id'] if z else None)
            entry = dict(turn=game.current_turn, chosen=action['zone'], predicted=prediction(predicted),
                         cheer=view['pending_cheer']['card_number'], branches=branches)
            if candidate:
                alternative,_=candidate.choose(view,legal)
                zone=alternative['zone']
                plan=candidate.project(view,zone)[0]
                entry.update(revised=zone, revised_prediction=prediction(plan))
            turns.append(entry)
        game.apply_action(pid,action)
        digest.update(json.dumps([pid,action],sort_keys=True).encode()+b'\n')
    if digest.hexdigest()!=row['trace_sha256']:
        raise ValueError(f"Replay mismatch at seed {row['seed']} for {row['deck']}")
    return dict(seed=row['seed'],deck=row['deck'],trace_sha256=digest.hexdigest(),turns=turns)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-revision',action='store_true')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    candidate_class=None
    if args.with_revision:
        from examples.coordinated_policy import CoordinatedPolicy
        candidate_class=CoordinatedPolicy
    rows=json.loads((ROOT/'docs/evidence/collab_head_to_head.json').read_text())['matches']
    result=[review(r,candidate_class) for r in rows if 3000<=r['seed']<3010]
    args.output.write_text(json.dumps(result,indent=2)+'\n')
