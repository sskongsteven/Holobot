"""Train against the frozen Start01 bots. All matches, updates and files are local."""
from contextlib import contextmanager
import argparse
import json
import os
from pathlib import Path

# Small dense layers are faster on many PCs with a single BLAS thread.
for var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[var] = os.environ.get('HOLOBOT_BLAS_THREADS', '1')

from rl.match import reset_deal, schedule, training_env
from rl.ppo import PPO, trajectory

TRAIN_BASE = 1_000_000
ROLLOUT = 16


@contextmanager
def training_lock(directory):
    # The OS releases the lock if the process exits between updates.
    with (directory/'.train.lock').open('a+b') as stream:
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(f'Another training process may be using {directory}.') from exc
        yield


def train(target, directory, resume=False, seed=42):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with training_lock(directory):
        return _train(target, directory, resume, seed)


def _train(target, directory, resume, seed):
    checkpoint = directory/'latest.npz'
    if not resume and any(p.name != '.train.lock' for p in directory.iterdir()):
        raise ValueError('Choose an empty run directory or use --resume.')
    match = training_env()
    initial, _ = reset_deal(match, *schedule(0, TRAIN_BASE))
    model = PPO.load(checkpoint, len(initial)) if resume else PPO(len(initial), seed)
    if target < model.matches:
        raise ValueError(f'Checkpoint already contains {model.matches} matches.')
    while model.matches < target:
        batch, wins = [], 0
        for index in range(model.matches, min(target, model.matches+ROLLOUT)):
            obs, _ = reset_deal(match, *schedule(index, TRAIN_BASE))
            rows = []
            while True:
                mask = match.action_masks()
                action, logp, value = model.choose(obs, mask)
                next_obs, reward, done, _, _ = match.step(action)
                rows.append((obs, mask, action, logp, value, reward))
                obs = next_obs
                if done:
                    wins += reward == 1
                    break
            batch.extend(trajectory(rows))
        completed = index + 1 - model.matches
        loss = model.update(batch)
        model.matches = index + 1
        model.save(checkpoint)
        if model.matches % 400 == 0 or model.matches == target:
            # Save snapshots atomically, including the last requested batch.
            model.save(directory/f'match_{model.matches:06d}.npz')
        print(json.dumps(dict(matches=model.matches, batch_matches=completed, batch_wins=wins,
                              learner_decisions=len(batch), mean_loss=round(loss,5))), flush=True)
    return model


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--matches', type=int, default=10000, help='total completed matches including a resumed run')
    p.add_argument('--run', type=Path, default=Path('runs/start01'))
    p.add_argument('--resume', action='store_true')
    p.add_argument('--model-seed', type=int, default=42, help='initial weights and sampling RNG for a new run')
    a = p.parse_args()
    if a.matches < 1:
        p.error('Provide a positive match total.')
    train(a.matches, a.run, a.resume, a.model_seed)


if __name__ == '__main__':
    main()
