"""Tests for Two-PC Relay / Handoff synchronization (rl_v2.relay_sync)."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import torch

from rl_v2 import SCHEMA_V2
from rl_v2 import relay_sync


def _write_fake_ckpt(path: Path, matches: int, updates: int = 100) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            'schema': SCHEMA_V2,
            'matches': matches,
            'updates': updates,
            'active_decks': ['start01_sora', 'start01_azki'],
            'model_state': {'w': torch.tensor([float(matches)])},
        },
        path,
    )


class RelaySyncTests(unittest.TestCase):
    def test_push_pull_roundtrip_and_incremental_league(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pc1_run = root / 'pc1_run'
            pc2_run = root / 'pc2_run'
            sync_dir = root / 'shared_relay'
            status_path = root / 'relay_status.json'

            _write_fake_ckpt(pc1_run / 'latest.pt', matches=12000, updates=375)
            _write_fake_ckpt(pc1_run / 'league' / 'league_0004000.pt', matches=4000)
            _write_fake_ckpt(pc1_run / 'league' / 'league_0008000.pt', matches=8000)
            (pc1_run / 'validation_0012000.json').write_text(
                json.dumps({'matches': 12000, 'vs_rules_wins': 72, 'vs_ppo_v1_5480k_wins': 45}),
                encoding='utf-8',
            )

            push_res = relay_sync.relay_push(
                run_dir=pc1_run, sync_dir=sync_dir, status_path=status_path, with_git=False
            )
            self.assertEqual(push_res['matches'], 12000)
            self.assertEqual(push_res['league_copied'], 2)
            self.assertTrue(status_path.is_file())

            pull_res = relay_sync.relay_pull(
                run_dir=pc2_run, sync_dir=sync_dir, status_path=status_path, with_git=False
            )
            self.assertEqual(pull_res['matches'], 12000)
            self.assertEqual(pull_res['league_copied'], 2)
            self.assertTrue((pc2_run / 'latest.pt').is_file())
            self.assertTrue((pc2_run / 'validation_0012000.json').is_file())

            # Train further on PC2 and push back; existing league files should be skipped incrementally
            _write_fake_ckpt(pc2_run / 'latest.pt', matches=16000, updates=500)
            _write_fake_ckpt(pc2_run / 'league' / 'league_0016000.pt', matches=16000)
            push2 = relay_sync.relay_push(
                run_dir=pc2_run, sync_dir=sync_dir, status_path=status_path, with_git=False
            )
            self.assertEqual(push2['league_copied'], 1)
            self.assertEqual(push2['league_skipped'], 2)

            # PC1 check_ready should now block until PC1 pulls 16000
            with self.assertRaises(RuntimeError):
                relay_sync.check_ready_to_train(run_dir=pc1_run, status_path=status_path)

            pull2 = relay_sync.relay_pull(
                run_dir=pc1_run, sync_dir=sync_dir, status_path=status_path, with_git=False
            )
            self.assertEqual(pull2['matches'], 16000)
            self.assertEqual(pull2['league_copied'], 1)
            self.assertEqual(pull2['league_skipped'], 2)
            ready = relay_sync.check_ready_to_train(run_dir=pc1_run, status_path=status_path)
            self.assertTrue(ready['ready'])

    def test_guards_against_rollback_stale_cloud_and_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            run_a = root / 'run_a'
            run_b = root / 'run_b'
            sync_dir = root / 'shared'
            status_path = root / 'relay_status.json'

            _write_fake_ckpt(run_a / 'latest.pt', matches=20000)
            relay_sync.relay_push(run_dir=run_a, sync_dir=sync_dir, status_path=status_path)

            # Monotonicity guard on push: older run_b cannot overwrite 20000 without --force
            _write_fake_ckpt(run_b / 'latest.pt', matches=10000)
            with self.assertRaises(RuntimeError):
                relay_sync.relay_push(run_dir=run_b, sync_dir=sync_dir, status_path=status_path)

            # Stale cloud guard on pull: Git baton ahead of shared folder manifest
            baton = json.loads(status_path.read_text(encoding='utf-8'))
            baton['matches'] = 24000
            status_path.write_text(json.dumps(baton), encoding='utf-8')
            with self.assertRaises(RuntimeError):
                relay_sync.relay_pull(run_dir=run_b, sync_dir=sync_dir, status_path=status_path)

            # Restore baton, corrupt shared latest.pt -> SHA256 guard must reject
            baton['matches'] = 20000
            status_path.write_text(json.dumps(baton), encoding='utf-8')
            (sync_dir / 'latest.pt').write_bytes(b'corrupted-partial-cloud-download')
            with self.assertRaises(RuntimeError):
                relay_sync.relay_pull(run_dir=run_b, sync_dir=sync_dir, status_path=status_path)

    def test_pack_and_unpack_usb_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_run = root / 'src_run'
            dst_run = root / 'dst_run'
            bundle = root / 'handoff.zip'

            _write_fake_ckpt(src_run / 'latest.pt', matches=32000)
            for m in (4000, 8000, 12000, 16000, 20000, 24000):
                _write_fake_ckpt(src_run / 'league' / f'league_{m:07d}.pt', matches=m)
            (src_run / 'validation_0032000.json').write_text('{"matches": 32000}', encoding='utf-8')

            packed = relay_sync.pack_bundle(bundle, run_dir=src_run, max_league=3)
            self.assertEqual(packed['matches'], 32000)
            self.assertEqual(packed['league_included'], 3)

            unpacked = relay_sync.unpack_bundle(bundle, run_dir=dst_run)
            self.assertEqual(unpacked['matches'], 32000)
            self.assertEqual(unpacked['league_extracted'], 3)
            self.assertEqual(unpacked['validations_extracted'], 1)


if __name__ == '__main__':
    unittest.main()
