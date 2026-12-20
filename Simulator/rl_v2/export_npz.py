"""Export a PyTorch HolobotNet-v2 (.pt) checkpoint to a standalone (.npz) bundle.

Allows Unity's bundled stdlib Python 3.13 (Tools/Python/python.exe) and packaged
Windows builds (Builds/Windows/Holobot.exe) to execute the 3-layer Multi-Head
Self-Attention Entity-Transformer + Pointer Actor offline without PyTorch or NumPy.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import torch

from rl_v2 import SCHEMA_V2

DEFAULT_PT = Path(__file__).resolve().parents[1] / 'runs' / 'league_v2' / 'match_0058000.pt'
DEFAULT_NPZ = Path(__file__).resolve().parents[1] / 'data' / 'start01' / 'ppo_v2_latest.npz'


def export_v2_to_npz(pt_path: Path | str = DEFAULT_PT, npz_path: Path | str = DEFAULT_NPZ) -> Path:
    pt_path = Path(pt_path)
    npz_path = Path(npz_path)
    ckpt = torch.load(pt_path, map_location='cpu', weights_only=False)
    if ckpt.get('schema') != SCHEMA_V2:
        raise ValueError(f"Expected {SCHEMA_V2}, got {ckpt.get('schema')!r}")
    state = ckpt['model_state']
    arrays = {k: v.detach().cpu().to(torch.float32).numpy() for k, v in state.items()}
    meta = dict(
        schema=SCHEMA_V2,
        config=ckpt['config'],
        matches=int(ckpt.get('matches', 0)),
        updates=int(ckpt.get('updates', 0)),
        active_decks=list(ckpt.get('active_decks', [])),
        source_checkpoint=pt_path.name,
    )
    npz_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=npz_path.parent, delete=False, suffix='.tmp') as tmp:
        tmp_path = Path(tmp.name)
    try:
        with tmp_path.open('wb') as stream:
            np.savez_compressed(stream, meta=json.dumps(meta), **arrays)
        os.replace(tmp_path, npz_path)
    finally:
        tmp_path.unlink(missing_ok=True)
    return npz_path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('checkpoint', nargs='?', type=Path, default=DEFAULT_PT)
    p.add_argument('--out', type=Path, default=DEFAULT_NPZ)
    args = p.parse_args()
    out = export_v2_to_npz(args.checkpoint, args.out)
    print(f'Exported {args.checkpoint} -> {out} ({out.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
