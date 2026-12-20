"""Run a small uniform-legal pilot across paired deals, decks and starting orders."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import numpy as np

from rl.match import reset_deal, schedule, Match


def play(index):
    deal, seat, first = schedule(index, 20_000)
    rng = np.random.default_rng(30_000 + index)
    match = Match(audit=True)
    obs, _ = reset_deal(match, deal, seat, first)
    while True:
        assert np.isfinite(obs).all() and (obs >= 0).all() and (obs <= 1).all()
        valid = np.flatnonzero(match.action_masks())
        assert len(valid) >= 2
        obs, reward, done, truncated, info = match.step(rng.choice(valid))
        assert not truncated
        if done:
            assert not match.action_masks().any()
            assert reward == (0 if info['winner'] == 'Draw' else 1 if info['winner'] == seat else -1)
            return info
        assert reward == 0


def summarize(rows):
    result = {}
    for seat in ('A','B'):
        for first in ('A','B'):
            group = [r for r in rows if r['seat'] == seat and r['first'] == first]
            result[f'{seat}_first_{first}'] = {
                'games': len(group), 'wins': sum(r['reward'] == 1 for r in group),
                'draws': sum(r['reward'] == 0 for r in group)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--matches', type=int, default=100)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--output', type=Path, default=Path('pilot.json'))
    args = parser.parse_args()
    if not 4 <= args.matches <= 200 or args.matches % 4:
        parser.error('Use 4–200 matches in groups of four.')
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(play, range(args.matches)))
        repeats = list(pool.map(play, range(4)))
    if repeats != rows[:4]:
        raise AssertionError('Seeded replay mismatch')
    summary = summarize(rows)
    args.output.write_text(json.dumps(dict(policy='uniform legal menu choices', summary=summary,
            replay_checks=len(repeats), matches=rows), indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
