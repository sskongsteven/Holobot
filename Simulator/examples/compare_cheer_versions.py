"""Compare a change to regular Cheer placement with the original Unity policy on fresh paired seeds."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.validation import inventory, check_invariants
from examples.cheer_policy import CheerPolicy
from examples.collab_policy import CollabPolicy
from examples.compare_start01_policies import totals
from examples.demo_start01_match import decide
from examples.demo_start01_setup import make_game


def play(seed, candidate, change="cheer"):
    game, catalog = make_game(seed, rules_mode='start01')
    policy = CheerPolicy(catalog)
    revised = CollabPolicy(catalog) if change=="collab" else policy
    original = inventory(game)
    game.start()
    digest = hashlib.sha256()
    changes = 0
    for _ in range(4000):
        pid = game.current_player_id
        view, legal = game.observation_for(pid), game.legal_actions(pid)
        old = policy.choose(view,legal)[0] if change=='collab' else decide(view,legal,policy.scores.__getitem__)
        action = revised.choose(view,legal)[0] if pid == candidate else old
        if change=='collab' and action!=old and old['type']!='collab':
            raise RuntimeError('A non-Collab decision changed')
        changes += action != old
        game.apply_action(pid, action)
        digest.update(json.dumps([pid,action], sort_keys=True).encode()+b'\n')
        if game.game_over:
            break
    else:
        raise RuntimeError(f'Unfinished seed {seed}')
    check_invariants(game, original)
    result = 'draw' if game.winner=='Draw' else 'win' if game.winner==candidate else 'loss'
    return dict(seed=seed, deck='Sora' if candidate=='A' else 'AZKi', result=result,
                turns=game.current_turn, trace_sha256=digest.hexdigest(), **{'changed_collabs' if change=='collab' else 'changed_placements':changes})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-seed', type=int, default=2000)
    parser.add_argument('--seeds', type=int, default=50)
    parser.add_argument('--change',choices=('cheer','collab'),default='cheer')
    parser.add_argument('--json-out', type=Path)
    args=parser.parse_args()
    if args.seeds < 1:
        parser.error('--seeds must be positive')
    rows=[play(n,s,args.change) for n in range(args.start_seed,args.start_seed+args.seeds) for s in ('A','B')]
    summary={d:totals([r for r in rows if r['deck']==d]) for d in ('Sora','AZKi')}
    summary['overall']=totals(rows)
    if args.json_out:
        args.json_out.write_text(json.dumps(dict(summary=summary,matches=rows),indent=2)+'\n')
    print(json.dumps(summary,indent=2))
