"""Evaluate a saved checkpoint greedily on paired, held-out deals."""
import argparse
import os
import json
from pathlib import Path

for var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[var] = os.environ.get('HOLOBOT_BLAS_THREADS', '1')

from rl.match import reset_deal, schedule, training_env
from rl.pilot import summarize
from rl.ppo import PPO


def evaluate(checkpoint, count, final=False):
    base = 500_000 if final else 100_000
    if not 4 <= count <= 400_000 or count % 4:
        raise ValueError('Use a multiple of four between 4 and 400000.')
    match = training_env(audit=True)
    obs, _ = reset_deal(match, *schedule(0, base))
    model = PPO.load(checkpoint, len(obs))
    results = []
    for i in range(count):
        obs, _ = reset_deal(match, *schedule(i, base))
        while True:
            action, _, _ = model.choose(obs, match.action_masks(), greedy=True)
            obs, _, done, _, info = match.step(action)
            if done:
                results.append(info)
                break
    return dict(checkpoint=Path(checkpoint).name, training_matches=model.matches,
                split='final' if final else 'validation', summary=summarize(results), matches=results)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('checkpoint', type=Path)
    p.add_argument('--matches', type=int, default=100)
    p.add_argument('--final', action='store_true', help='reserve this split for the selected agent')
    p.add_argument('--output', type=Path, default=Path('evaluation.json'))
    args = p.parse_args()
    report = evaluate(args.checkpoint, args.matches, args.final)
    args.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report['summary']))


if __name__ == '__main__':
    main()
