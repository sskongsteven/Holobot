"""Two-PC Relay / Handoff & Auto-Git sync helper for HolobotNet-v2.

Keeps code, exported Unity models (.npz), and the relay baton (relay_status.json)
in Git, while transferring heavy PyTorch checkpoints (latest.pt, incremental
league/*.pt, and validation_*.json) through a user-configured shared folder
(OneDrive, Google Drive, Syncthing, LAN share, or USB) or compact zip bundle.

Safety guarantees:
- Acquires training_lock before reading/writing runs/league_v2 so live training
  cannot collide with a sync.
- Verifies SHA256 checksums so partially synced cloud files are never loaded.
- Enforces match-count monotonicity so an older checkpoint never silently
  overwrites a newer one (unless --force is passed).
- Cross-checks Git's relay_status.json against the shared folder manifest to
  catch stale cloud sync before resuming training.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import NamedTemporaryFile
from typing import Any
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RUN_DIR = SIM_DIR / 'runs' / 'league_v2'
DEFAULT_CONFIG_PATH = REPO_ROOT / 'relay_config.local.json'
DEFAULT_STATUS_PATH = SIM_DIR / 'relay_status.json'
MANIFEST_NAME = 'handoff_manifest.json'


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=dst.parent, delete=False, suffix='.tmp') as tmp:
        tmp_path = Path(tmp.name)
    try:
        shutil.copy2(src, tmp_path)
        os.replace(tmp_path, dst)
    finally:
        tmp_path.unlink(missing_ok=True)


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False) + '\n'
    with NamedTemporaryFile(dir=path.parent, delete=False, suffix='.tmp', mode='w', encoding='utf-8') as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)
    try:
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


@contextmanager
def run_lock(run_dir: Path):
    """Acquire the same non-blocking OS lock used by league_train.py."""
    run_dir.mkdir(parents=True, exist_ok=True)
    lock_path = run_dir / '.train.lock'
    with lock_path.open('a+b') as stream:
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(
                f'Training appears to be active in {run_dir}. Stop training before syncing.'
            ) from exc
        yield


def inspect_checkpoint(pt_path: Path) -> dict[str, Any]:
    """Read metadata from a HolobotNet-v2 .pt checkpoint using PyTorch if available."""
    info: dict[str, Any] = {
        'exists': pt_path.is_file(),
        'path': str(pt_path),
    }
    if not pt_path.is_file():
        return info
    info['size_bytes'] = pt_path.stat().st_size
    info['sha256'] = sha256_file(pt_path)
    try:
        import torch  # local import so stdlib Python can still run pull/status
        ckpt = torch.load(pt_path, map_location='cpu', weights_only=False)
        info['schema'] = ckpt.get('schema')
        info['matches'] = int(ckpt.get('matches', 0))
        info['updates'] = int(ckpt.get('updates', 0))
        info['active_decks'] = list(ckpt.get('active_decks', []))
    except ImportError:
        info['torch_unavailable'] = True
    return info


def latest_validation_summary(run_dir: Path) -> dict[str, Any] | None:
    files = sorted(run_dir.glob('validation_*.json'))
    if not files:
        return None
    best_doc = None
    for vf in reversed(files):
        try:
            doc = json.loads(vf.read_text(encoding='utf-8'))
            best_doc = {
                'file': vf.name,
                'matches': doc.get('matches'),
                'vs_rules_wins': doc.get('vs_rules_wins'),
                'vs_ppo_v1_5480k_wins': doc.get('vs_ppo_v1_5480k_wins'),
            }
            if 'expansion_vs_heuristic_wins' in doc:
                best_doc['expansion_vs_heuristic_wins'] = doc.get('expansion_vs_heuristic_wins')
                best_doc['expansion_vs_heuristic_games'] = doc.get('expansion_vs_heuristic_games')
            if 'expansion_vs_baseline_wins' in doc:
                best_doc['expansion_vs_baseline_wins'] = doc.get('expansion_vs_baseline_wins')
                best_doc['expansion_vs_baseline_games'] = doc.get('expansion_vs_baseline_games')
            break
        except (OSError, json.JSONDecodeError):
            continue
    return best_doc


def load_local_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    if not config_path.is_file():
        return {}
    return json.loads(config_path.read_text(encoding='utf-8'))


def save_local_config(sync_dir: Path, workers: int | None = None, config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    cfg = load_local_config(config_path)
    cfg['sync_dir'] = str(sync_dir)
    if workers is not None:
        cfg['workers'] = int(workers)
    atomic_write_json(config_path, cfg)
    return cfg


def resolve_sync_dir(cli_sync_dir: Path | None, config_path: Path = DEFAULT_CONFIG_PATH) -> Path:
    if cli_sync_dir is not None:
        return Path(cli_sync_dir)
    env_dir = os.environ.get('HOLOBOT_RELAY_DIR', '').strip()
    if env_dir:
        return Path(env_dir)
    cfg = load_local_config(config_path)
    if cfg.get('sync_dir'):
        return Path(cfg['sync_dir'])
    raise ValueError(
        'No relay sync folder configured. Run:\n'
        '  relay_sync.py init-config --sync-dir "<OneDrive/GoogleDrive/Syncthing/USB folder>"\n'
        'or pass --sync-dir "<folder>".'
    )


def _select_league_files(league_dir: Path, max_league: int | None = None) -> list[Path]:
    if not league_dir.is_dir():
        return []
    files = sorted(league_dir.glob('league_*.pt'))
    if not max_league or max_league <= 0 or len(files) <= max_league:
        return files
    if max_league == 1:
        return [files[-1]]
    # Evenly sample across history, always including oldest and newest
    indices = sorted({round(i * (len(files) - 1) / (max_league - 1)) for i in range(max_league)})
    return [files[i] for i in indices]


def _sync_incremental_files(files: list[Path], dst_dir: Path) -> tuple[int, int]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    skipped = 0
    for src in files:
        dst = dst_dir / src.name
        if dst.is_file() and dst.stat().st_size == src.stat().st_size:
            skipped += 1
            continue
        atomic_copy(src, dst)
        copied += 1
    return copied, skipped


def _read_json_if_exists(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding='utf-8'))


def _git_run(args: list[str], cwd: Path = REPO_ROOT, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['git', *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=check,
    )


def git_current_branch(repo_root: Path = REPO_ROOT) -> str:
    res = _git_run(['rev-parse', '--abbrev-ref', 'HEAD'], cwd=repo_root, check=False)
    branch = res.stdout.strip()
    return branch if res.returncode == 0 and branch and branch != 'HEAD' else 'main'


def git_has_origin(repo_root: Path = REPO_ROOT) -> bool:
    res = _git_run(['remote', 'get-url', 'origin'], cwd=repo_root, check=False)
    return res.returncode == 0 and bool(res.stdout.strip())


def git_pull(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    if not git_has_origin(repo_root):
        return {'pulled': False, 'reason': 'no_origin_remote'}
    branch = git_current_branch(repo_root)
    # Check whether the remote branch exists yet
    ls = _git_run(['ls-remote', '--heads', 'origin', branch], cwd=repo_root, check=False)
    if ls.returncode != 0:
        raise RuntimeError(f'git ls-remote failed: {ls.stderr.strip()}')
    if not ls.stdout.strip():
        return {'pulled': False, 'reason': f'remote_branch_{branch}_not_yet_created'}
    res = _git_run(['pull', '--rebase', '--autostash', 'origin', branch], cwd=repo_root, check=False)
    if res.returncode != 0:
        raise RuntimeError(f'git pull failed:\n{res.stdout}\n{res.stderr}'.strip())
    return {'pulled': True, 'branch': branch, 'output': res.stdout.strip()}


def git_sync(
    repo_root: Path = REPO_ROOT,
    message: str | None = None,
    push_remote: bool = True,
    status_path: Path = DEFAULT_STATUS_PATH,
) -> dict[str, Any]:
    status_res = _git_run(['status', '--porcelain'], cwd=repo_root)
    committed = False
    commit_msg = ''
    if status_res.stdout.strip():
        _git_run(['add', '-A'], cwd=repo_root)
        if not message:
            relay_doc = _read_json_if_exists(status_path)
            host = socket.gethostname()
            if relay_doc and relay_doc.get('matches') is not None:
                commit_msg = f"Relay sync from {host} (matches: {int(relay_doc['matches']):,})"
            else:
                commit_msg = f"Auto-sync from {host} ({_utc_now_iso()})"
        else:
            commit_msg = message
        res = _git_run(['commit', '-m', commit_msg], cwd=repo_root, check=False)
        if res.returncode != 0 and 'nothing to commit' not in (res.stdout + res.stderr).lower():
            raise RuntimeError(f'git commit failed:\n{res.stdout}\n{res.stderr}'.strip())
        committed = res.returncode == 0

    branch = git_current_branch(repo_root)
    if not push_remote:
        return {'committed': committed, 'commit_message': commit_msg, 'pushed': False, 'reason': 'push_disabled'}
    if not git_has_origin(repo_root):
        return {'committed': committed, 'commit_message': commit_msg, 'pushed': False, 'reason': 'no_origin_remote'}

    pull_info = git_pull(repo_root)
    push_res = _git_run(['push', '-u', 'origin', branch], cwd=repo_root, check=False)
    if push_res.returncode != 0:
        raise RuntimeError(f'git push failed:\n{push_res.stdout}\n{push_res.stderr}'.strip())
    return {
        'committed': committed,
        'commit_message': commit_msg,
        'pulled': pull_info.get('pulled', False),
        'pushed': True,
        'branch': branch,
    }


def relay_push(
    run_dir: Path = DEFAULT_RUN_DIR,
    sync_dir: Path | None = None,
    status_path: Path = DEFAULT_STATUS_PATH,
    max_league: int | None = None,
    force: bool = False,
    with_git: bool = False,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    if sync_dir is None:
        raise ValueError('sync_dir is required for relay_push')
    sync_dir = Path(sync_dir)
    run_dir = Path(run_dir)
    latest_pt = run_dir / 'latest.pt'
    if not latest_pt.is_file():
        raise FileNotFoundError(f'No local checkpoint found at {latest_pt}')

    with run_lock(run_dir):
        local_meta = inspect_checkpoint(latest_pt)
        if 'matches' not in local_meta:
            raise RuntimeError(
                'PyTorch is required to inspect latest.pt during push. '
                'Run relay_sync using Simulator/.venv-rl/Scripts/python.exe.'
            )
        local_matches = int(local_meta['matches'])

        remote_manifest = _read_json_if_exists(sync_dir / MANIFEST_NAME)
        if not force and remote_manifest and int(remote_manifest.get('matches', -1)) > local_matches:
            raise RuntimeError(
                f"Refusing to overwrite newer shared checkpoint ({remote_manifest['matches']:,} matches "
                f"from {remote_manifest.get('hostname', 'unknown')}) with older local checkpoint "
                f"({local_matches:,} matches). Run Relay_Pull first or pass --force."
            )

        git_status = _read_json_if_exists(status_path)
        if not force and git_status and int(git_status.get('matches', -1)) > local_matches:
            raise RuntimeError(
                f"Refusing to overwrite newer Git baton ({git_status['matches']:,} matches "
                f"from {git_status.get('hostname', 'unknown')}) with older local checkpoint "
                f"({local_matches:,} matches). Run Relay_Pull first or pass --force."
            )

        sync_dir.mkdir(parents=True, exist_ok=True)
        atomic_copy(latest_pt, sync_dir / 'latest.pt')

        league_files = _select_league_files(run_dir / 'league', max_league=max_league)
        league_copied, league_skipped = _sync_incremental_files(league_files, sync_dir / 'league')

        val_files = sorted(run_dir.glob('validation_*.json'))
        val_copied, val_skipped = _sync_incremental_files(val_files, sync_dir / 'validations')

        baseline_pt = run_dir / 'baseline_expansion_zero_shot.pt'
        if baseline_pt.is_file():
            dst_base = sync_dir / baseline_pt.name
            if not (dst_base.is_file() and dst_base.stat().st_size == baseline_pt.stat().st_size):
                atomic_copy(baseline_pt, dst_base)

        now = _utc_now_iso()
        host = socket.gethostname()
        val_summary = latest_validation_summary(run_dir)
        manifest = {
            'schema': local_meta.get('schema'),
            'matches': local_matches,
            'updates': int(local_meta.get('updates', 0)),
            'active_decks': local_meta.get('active_decks', []),
            'latest_sha256': local_meta['sha256'],
            'latest_size_bytes': local_meta['size_bytes'],
            'league_count': len(league_files),
            'league_files': [f.name for f in league_files],
            'validation_count': len(val_files),
            'latest_validation': val_summary,
            'hostname': host,
            'timestamp_utc': now,
        }
        atomic_write_json(sync_dir / MANIFEST_NAME, manifest)

        baton = {
            'matches': local_matches,
            'updates': int(local_meta.get('updates', 0)),
            'active_decks': local_meta.get('active_decks', []),
            'latest_sha256': local_meta['sha256'],
            'league_count': len(league_files),
            'latest_validation': val_summary,
            'hostname': host,
            'timestamp_utc': now,
        }
        atomic_write_json(status_path, baton)

    result: dict[str, Any] = {
        'action': 'push',
        'matches': local_matches,
        'updates': int(local_meta.get('updates', 0)),
        'latest_sha256': local_meta['sha256'][:12],
        'sync_dir': str(sync_dir),
        'league_copied': league_copied,
        'league_skipped': league_skipped,
        'validations_copied': val_copied,
        'validations_skipped': val_skipped,
    }
    if with_git:
        result['git'] = git_sync(repo_root=repo_root, status_path=status_path)
    return result


def relay_pull(
    run_dir: Path = DEFAULT_RUN_DIR,
    sync_dir: Path | None = None,
    status_path: Path = DEFAULT_STATUS_PATH,
    force: bool = False,
    with_git: bool = False,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    if sync_dir is None:
        raise ValueError('sync_dir is required for relay_pull')
    sync_dir = Path(sync_dir)
    run_dir = Path(run_dir)

    git_res = None
    if with_git:
        git_res = git_pull(repo_root=repo_root)

    manifest = _read_json_if_exists(sync_dir / MANIFEST_NAME)
    if not manifest:
        raise FileNotFoundError(
            f'No {MANIFEST_NAME} found in {sync_dir}. Run Relay_Push on the source PC first.'
        )

    remote_pt = sync_dir / 'latest.pt'
    if not remote_pt.is_file():
        raise FileNotFoundError(f'Missing {remote_pt} in relay folder.')

    remote_matches = int(manifest['matches'])

    # Guard 1: Check whether Git baton is ahead of cloud sync folder
    git_baton = _read_json_if_exists(status_path)
    if not force and git_baton and int(git_baton.get('matches', -1)) > remote_matches:
        raise RuntimeError(
            f"Shared folder is behind Git! Git relay_status.json expects {git_baton['matches']:,} matches "
            f"(from {git_baton.get('hostname', 'unknown')}), but {sync_dir} only has {remote_matches:,} matches. "
            f"Wait for OneDrive/Google Drive/Syncthing to finish syncing, then retry (or pass --force)."
        )

    # Guard 2: Verify SHA256 integrity of shared latest.pt
    actual_sha = sha256_file(remote_pt)
    expected_sha = manifest.get('latest_sha256')
    if expected_sha and actual_sha != expected_sha:
        raise RuntimeError(
            f'SHA256 mismatch for {remote_pt}! Expected {expected_sha[:12]}..., got {actual_sha[:12]}.... '
            'Cloud sync may still be in progress. Wait and retry.'
        )

    with run_lock(run_dir):
        local_pt = run_dir / 'latest.pt'
        if local_pt.is_file() and not force:
            local_meta = inspect_checkpoint(local_pt)
            if 'matches' in local_meta and int(local_meta['matches']) > remote_matches:
                raise RuntimeError(
                    f"Refusing to overwrite newer local checkpoint ({local_meta['matches']:,} matches) "
                    f"with older shared checkpoint ({remote_matches:,} matches). "
                    "Push from this PC instead, or pass --force."
                )

        atomic_copy(remote_pt, local_pt)

        remote_league_dir = sync_dir / 'league'
        league_files = sorted(remote_league_dir.glob('league_*.pt')) if remote_league_dir.is_dir() else []
        league_copied, league_skipped = _sync_incremental_files(league_files, run_dir / 'league')

        remote_val_dir = sync_dir / 'validations'
        val_files = sorted(remote_val_dir.glob('validation_*.json')) if remote_val_dir.is_dir() else []
        val_copied, val_skipped = _sync_incremental_files(val_files, run_dir)

        remote_base = sync_dir / 'baseline_expansion_zero_shot.pt'
        if remote_base.is_file():
            dst_base = run_dir / remote_base.name
            if not (dst_base.is_file() and dst_base.stat().st_size == remote_base.stat().st_size):
                atomic_copy(remote_base, dst_base)

    result: dict[str, Any] = {
        'action': 'pull',
        'matches': remote_matches,
        'updates': int(manifest.get('updates', 0)),
        'from_host': manifest.get('hostname', 'unknown'),
        'latest_sha256': actual_sha[:12],
        'league_copied': league_copied,
        'league_skipped': league_skipped,
        'validations_copied': val_copied,
        'validations_skipped': val_skipped,
    }
    if git_res is not None:
        result['git'] = git_res
    return result


def pack_bundle(
    out_zip: Path,
    run_dir: Path = DEFAULT_RUN_DIR,
    max_league: int = 16,
) -> dict[str, Any]:
    """Create a portable zip bundle (e.g. for USB transfer) without bulky match_*.pt files."""
    run_dir = Path(run_dir)
    latest_pt = run_dir / 'latest.pt'
    if not latest_pt.is_file():
        raise FileNotFoundError(f'No local checkpoint found at {latest_pt}')

    with run_lock(run_dir):
        local_meta = inspect_checkpoint(latest_pt)
        if 'matches' not in local_meta:
            raise RuntimeError('PyTorch is required to pack latest.pt metadata.')
        league_files = _select_league_files(run_dir / 'league', max_league=max_league)
        val_files = sorted(run_dir.glob('validation_*.json'))
        manifest = {
            'schema': local_meta.get('schema'),
            'matches': int(local_meta['matches']),
            'updates': int(local_meta.get('updates', 0)),
            'active_decks': local_meta.get('active_decks', []),
            'latest_sha256': local_meta['sha256'],
            'league_files': [f.name for f in league_files],
            'validation_count': len(val_files),
            'hostname': socket.gethostname(),
            'timestamp_utc': _utc_now_iso(),
        }

        out_zip = Path(out_zip)
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=out_zip.parent, delete=False, suffix='.tmp') as tmp:
            tmp_path = Path(tmp.name)
        try:
            # .pt files are already zip-compressed; ZIP_STORED makes packing much faster
            with zipfile.ZipFile(tmp_path, 'w', compression=zipfile.ZIP_STORED) as zf:
                zf.writestr(MANIFEST_NAME, json.dumps(manifest, indent=2) + '\n')
                zf.write(latest_pt, 'latest.pt')
                for lf in league_files:
                    zf.write(lf, f'league/{lf.name}')
                for vf in val_files:
                    zf.write(vf, f'validations/{vf.name}')
            os.replace(tmp_path, out_zip)
        finally:
            tmp_path.unlink(missing_ok=True)

    return {
        'action': 'pack',
        'bundle': str(out_zip),
        'size_mb': round(out_zip.stat().st_size / (1024 * 1024), 2),
        'matches': manifest['matches'],
        'league_included': len(league_files),
        'validations_included': len(val_files),
    }


def unpack_bundle(
    in_zip: Path,
    run_dir: Path = DEFAULT_RUN_DIR,
    force: bool = False,
) -> dict[str, Any]:
    in_zip = Path(in_zip)
    run_dir = Path(run_dir)
    if not in_zip.is_file():
        raise FileNotFoundError(f'Bundle not found: {in_zip}')

    with zipfile.ZipFile(in_zip, 'r') as zf:
        manifest = json.loads(zf.read(MANIFEST_NAME).decode('utf-8'))
        bundle_matches = int(manifest['matches'])

        with run_lock(run_dir):
            local_pt = run_dir / 'latest.pt'
            if local_pt.is_file() and not force:
                local_meta = inspect_checkpoint(local_pt)
                if 'matches' in local_meta and int(local_meta['matches']) > bundle_matches:
                    raise RuntimeError(
                        f"Refusing to overwrite newer local checkpoint ({local_meta['matches']:,} matches) "
                        f"with older bundle ({bundle_matches:,} matches). Pass --force to override."
                    )

            # Extract latest.pt atomically and verify SHA256
            with NamedTemporaryFile(dir=run_dir, delete=False, suffix='.tmp') as tmp:
                tmp_path = Path(tmp.name)
            try:
                with zf.open('latest.pt') as src, tmp_path.open('wb') as dst:
                    shutil.copyfileobj(src, dst)
                actual_sha = sha256_file(tmp_path)
                if manifest.get('latest_sha256') and actual_sha != manifest['latest_sha256']:
                    raise RuntimeError('Bundle latest.pt failed SHA256 verification.')
                os.replace(tmp_path, local_pt)
            finally:
                tmp_path.unlink(missing_ok=True)

            league_dir = run_dir / 'league'
            league_dir.mkdir(parents=True, exist_ok=True)
            league_extracted = 0
            val_extracted = 0
            for member in zf.namelist():
                if member.startswith('league/') and member.endswith('.pt'):
                    name = Path(member).name
                    dst = league_dir / name
                    if not dst.is_file():
                        with zf.open(member) as src, dst.open('wb') as out:
                            shutil.copyfileobj(src, out)
                        league_extracted += 1
                elif member.startswith('validations/') and member.endswith('.json'):
                    name = Path(member).name
                    dst = run_dir / name
                    if not dst.is_file():
                        with zf.open(member) as src, dst.open('wb') as out:
                            shutil.copyfileobj(src, out)
                        val_extracted += 1

    return {
        'action': 'unpack',
        'matches': bundle_matches,
        'from_host': manifest.get('hostname', 'unknown'),
        'league_extracted': league_extracted,
        'validations_extracted': val_extracted,
    }


def relay_status(
    run_dir: Path = DEFAULT_RUN_DIR,
    sync_dir: Path | None = None,
    status_path: Path = DEFAULT_STATUS_PATH,
    config_path: Path = DEFAULT_CONFIG_PATH,
) -> dict[str, Any]:
    local_pt = run_dir / 'latest.pt'
    local_meta = inspect_checkpoint(local_pt)
    if local_meta.get('sha256'):
        local_meta['sha256_short'] = local_meta.pop('sha256')[:12]
    local_meta['league_count'] = len(list((run_dir / 'league').glob('league_*.pt'))) if (run_dir / 'league').is_dir() else 0
    local_meta['validation_count'] = len(list(run_dir.glob('validation_*.json'))) if run_dir.is_dir() else 0

    cfg = load_local_config(config_path)
    resolved_sync = sync_dir or (Path(cfg['sync_dir']) if cfg.get('sync_dir') else None)
    shared_manifest = _read_json_if_exists(resolved_sync / MANIFEST_NAME) if resolved_sync else None
    git_baton = _read_json_if_exists(status_path)

    return {
        'hostname': socket.gethostname(),
        'local': local_meta,
        'git_baton': git_baton,
        'sync_dir': str(resolved_sync) if resolved_sync else None,
        'shared_manifest': {
            'matches': shared_manifest.get('matches'),
            'hostname': shared_manifest.get('hostname'),
            'timestamp_utc': shared_manifest.get('timestamp_utc'),
            'league_count': shared_manifest.get('league_count'),
            'latest_sha256_short': (shared_manifest.get('latest_sha256') or '')[:12],
        } if shared_manifest else None,
    }


def check_ready_to_train(
    run_dir: Path = DEFAULT_RUN_DIR,
    status_path: Path = DEFAULT_STATUS_PATH,
) -> dict[str, Any]:
    """Verify local latest.pt is not behind Git's relay_status.json before training."""
    baton = _read_json_if_exists(status_path)
    if not baton or baton.get('matches') is None:
        return {'ready': True, 'reason': 'no_relay_baton'}
    baton_matches = int(baton['matches'])
    local_pt = Path(run_dir) / 'latest.pt'
    if not local_pt.is_file():
        raise RuntimeError(
            f"Git relay_status.json records {baton_matches:,} matches (from {baton.get('hostname', 'unknown')}), "
            f"but no local checkpoint exists at {local_pt}. Run Relay_Pull.cmd first!"
        )
    local_meta = inspect_checkpoint(local_pt)
    if 'matches' in local_meta and int(local_meta['matches']) < baton_matches:
        raise RuntimeError(
            f"Local checkpoint ({local_meta['matches']:,} matches) is BEHIND Git relay_status.json "
            f"({baton_matches:,} matches from {baton.get('hostname', 'unknown')}). "
            "Run Relay_Pull.cmd before training so you don't diverge or waste compute!"
        )
    return {
        'ready': True,
        'local_matches': local_meta.get('matches'),
        'baton_matches': baton_matches,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)

    p_init = sub.add_parser('init-config', help='Save per-PC relay_config.local.json (gitignored)')
    p_init.add_argument('--sync-dir', type=Path, required=True, help='Shared folder (OneDrive/Google Drive/Syncthing/USB)')
    p_init.add_argument('--workers', type=int, default=None, help='Default worker count for this PC')

    p_stat = sub.add_parser('status', help='Compare local checkpoint, Git baton, and shared relay folder')
    p_stat.add_argument('--run', type=Path, default=DEFAULT_RUN_DIR)
    p_stat.add_argument('--sync-dir', type=Path, default=None)

    p_push = sub.add_parser('push', help='Hand off local checkpoint to shared folder (and optionally Git)')
    p_push.add_argument('--run', type=Path, default=DEFAULT_RUN_DIR)
    p_push.add_argument('--sync-dir', type=Path, default=None)
    p_push.add_argument('--max-league', type=int, default=None, help='Optional cap on league snapshots synced')
    p_push.add_argument('--force', action='store_true')
    p_push.add_argument('--git', action='store_true', help='Also auto-commit and push Git changes')

    p_pull = sub.add_parser('pull', help='Import latest checkpoint from shared folder (and optionally Git pull first)')
    p_pull.add_argument('--run', type=Path, default=DEFAULT_RUN_DIR)
    p_pull.add_argument('--sync-dir', type=Path, default=None)
    p_pull.add_argument('--force', action='store_true')
    p_pull.add_argument('--git', action='store_true', help='Also git pull --rebase before importing checkpoint')

    p_pack = sub.add_parser('pack', help='Pack a compact handoff .zip (for USB or manual transfer)')
    p_pack.add_argument('output', type=Path)
    p_pack.add_argument('--run', type=Path, default=DEFAULT_RUN_DIR)
    p_pack.add_argument('--max-league', type=int, default=16)

    p_unpack = sub.add_parser('unpack', help='Unpack a handoff .zip into runs/league_v2')
    p_unpack.add_argument('bundle', type=Path)
    p_unpack.add_argument('--run', type=Path, default=DEFAULT_RUN_DIR)
    p_unpack.add_argument('--force', action='store_true')

    p_git = sub.add_parser('git-sync', help='Auto-commit tracked project changes, pull --rebase, and push')
    p_git.add_argument('--message', '-m', type=str, default=None)
    p_git.add_argument('--no-push', action='store_true')

    p_check = sub.add_parser('check-ready', help='Ensure local latest.pt is not behind Git relay_status.json')
    p_check.add_argument('--run', type=Path, default=DEFAULT_RUN_DIR)

    p_workers = sub.add_parser('print-workers', help='Print configured worker count for this PC')
    p_workers.add_argument('--default', type=int, default=6)

    args = p.parse_args(argv)
    try:
        if args.cmd == 'init-config':
            res = save_local_config(args.sync_dir, workers=args.workers)
        elif args.cmd == 'status':
            res = relay_status(run_dir=args.run, sync_dir=args.sync_dir)
        elif args.cmd == 'push':
            sdir = resolve_sync_dir(args.sync_dir)
            res = relay_push(run_dir=args.run, sync_dir=sdir, max_league=args.max_league, force=args.force, with_git=args.git)
        elif args.cmd == 'pull':
            sdir = resolve_sync_dir(args.sync_dir)
            res = relay_pull(run_dir=args.run, sync_dir=sdir, force=args.force, with_git=args.git)
        elif args.cmd == 'pack':
            res = pack_bundle(args.output, run_dir=args.run, max_league=args.max_league)
        elif args.cmd == 'unpack':
            res = unpack_bundle(args.bundle, run_dir=args.run, force=args.force)
        elif args.cmd == 'git-sync':
            res = git_sync(message=args.message, push_remote=not args.no_push)
        elif args.cmd == 'check-ready':
            res = check_ready_to_train(run_dir=args.run)
        elif args.cmd == 'print-workers':
            cfg = load_local_config()
            print(int(os.environ.get('HOLOBOT_WORKERS') or cfg.get('workers') or args.default))
            return 0
        else:
            p.error(f'Unknown command: {args.cmd}')
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
