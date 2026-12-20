"""Complete fixed-seed matches; fails immediately on invariant or action-limit errors."""
import argparse
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from examples.demo_basic_match import run_match


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=20)
    parser.add_argument('--json-out', type=Path)
    args = parser.parse_args()
    if args.count < 1:
        parser.error('--count must be positive')
    results = []
    for seed in range(args.count):
        result, _ = run_match(seed, verbose=False)
        if result['winner'] not in ('A', 'B', 'Draw'):
            raise AssertionError('Missing terminal result')
        results.append(result)
        print(f"PASS seed={seed:2} turns={result['turns']:2} winner={result['winner']} checks={result['checks_passed']}", flush=True)
    print(f"PASS: {len(results)} complete matches; {sum(r['checks_passed'] for r in results)} invariant checks.")
    if args.json_out:
        args.json_out.write_text(json.dumps(results, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
