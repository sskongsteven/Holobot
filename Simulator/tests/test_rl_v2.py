"""Unit and integration tests for HolobotNet-v2, whole-hOCG card encoder, and PFSP league."""
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest

if find_spec('torch') is None:
    raise unittest.SkipTest('Install PyTorch in .venv-rl to run rl_v2 tests.')

import numpy as np
import torch

from engine.validation import check_invariants, inventory
from examples.demo_start01_setup import make_game
from rl_v2.card_encoder import D_CARD_STATIC, get_card_feature_db
from rl_v2.encoding import D_ENTITY, DecisionSession
from rl_v2.heuristic_bot import GenericHeuristicPolicy
from rl_v2.league_train import DeckRegistry, play_episode_v2, train_league
from rl_v2.network import FrozenV2Bot, HolobotNetV2, PPOTrainerV2


class HolobotNetV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = DeckRegistry()
        cls.db = get_card_feature_db()

    def test_whole_hocg_card_pool_and_new_hbp10_cards_keep_exact_same_network_shape(self):
        net = HolobotNetV2()
        params_before = net.count_parameters()
        # Encode ALL 1,322+ existing hOCG cards in cardData.json
        self.assertGreater(len(self.db._raw), 1300)
        for cid in list(self.db._raw.keys()):
            vec = self.db.static_features(cid)
            self.assertEqual(len(vec), D_CARD_STATIC)
            self.assertTrue(all(0.0 <= x <= 1.0 for x in vec), f'Out-of-range feature on {cid}')

        # Dynamically register brand-new unseen hBP10 cards (Oshi w/ stageSkill, Bloom Holomem, Tool Support)
        self.db.register_raw_card('hBP10-001', {
            'cardType': 'Oshi', 'color': ['Blue'], 'life': 5, 'name': ['Suisei'],
            'skills': [{'cost': 1, 'sp': False, 'stageSkill': True}, {'cost': 3, 'sp': True, 'stageSkill': False}],
        })
        self.db.register_raw_card('hBP10-025', {
            'cardType': 'Holomem', 'color': ['Blue', 'Red'], 'level': 2, 'buzz': False,
            'hp': 210, 'batonPassCost': 2, 'name': ['Suisei'], 'effect': 'Bloom Effect',
            'arts': [{'artIndex': 0, 'cost': 'BRN', 'damage': 140, 'hasEffect': True}],
        })
        self.db.register_raw_card('hBP10-088', {
            'cardType': 'Support', 'supportType': 'Tool', 'limited': False, 'color': [], 'name': ['Mic'],
        })
        for new_id in ('hBP10-001', 'hBP10-025', 'hBP10-088'):
            v = self.db.static_features(new_id)
            b = self.db.bucket(new_id)
            self.assertEqual(len(v), D_CARD_STATIC)
            self.assertGreater(sum(v), 0.0)
            self.assertTrue(1 <= b < 4096)
            # Zero-initialized hash residual guarantees 0 noise on day-1 unseen cards!
            self.assertEqual(float(net.hash_emb.weight[b].abs().sum().item()), 0.0)
        self.assertEqual(net.count_parameters(), params_before)

    def test_hidden_deck_and_opponent_hand_permutations_preserve_entity_encoding(self):
        game, _ = make_game(42, rules_mode='start01')
        game.start()
        game.apply_action(game.current_player_id, {'type': 'choose_first', 'first_player_id': 'A'})
        view1 = game.observation_for('A')
        legal1 = game.legal_actions('A')
        s1 = DecisionSession(view1, legal1, db=self.db).current_encoded

        # Permute opponent's hand/deck and own hidden deck
        opp = game.players['B']
        opp.hand[0], opp.deck[0] = opp.deck[0], opp.hand[0]
        opp.deck.reverse()
        game.players['A'].deck.reverse()

        view2 = game.observation_for('A')
        legal2 = game.legal_actions('A')
        s2 = DecisionSession(view2, legal2, db=self.db).current_encoded

        np.testing.assert_array_equal(s1.entity_feats, s2.entity_feats)
        np.testing.assert_array_equal(s1.entity_buckets, s2.entity_buckets)
        np.testing.assert_array_equal(s1.cand_kinds, s2.cand_kinds)
        np.testing.assert_array_equal(s1.cand_ctxs, s2.cand_ctxs)

    def test_compound_look_and_order_and_mixed_baton_pass_compile_to_valid_actions(self):
        game, _ = make_game(42, rules_mode='start01')
        game.start()
        game.apply_action(game.current_player_id, {'type': 'choose_first', 'first_player_id': 'A'})
        view = game.observation_for('A')

        # 1) look_and_order with 3 distinct cards
        looked = [{'card_id': 70 + i, 'card_number': f'hSD01-00{3+i}'} for i in range(3)]
        desc = [{'type': 'effect_choice', 'step': 'look_and_order', 'looked': looked, 'eligible': [70, 72], 'max_take': 2}]
        sess = DecisionSession(view, desc, db=self.db)
        steps = 0
        while sess.final_action is None:
            self.assertEqual(sess.current_encoded.entity_feats.shape[1], D_ENTITY)
            sess.choose_candidate(0)
            steps += 1
        act = sess.final_action
        self.assertEqual(act['step'], 'look_and_order')
        self.assertEqual(sorted(act['take'] + act['bottom']), [70, 71, 72])
        self.assertGreaterEqual(steps, 2)

        # 2) mixed-color baton_pass
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-006', 'hp': 240, 'damage': 0,
            'attached': [
                {'card_id': 501, 'card_number': 'hY01-001', 'card_type': 'Cheer'},
                {'card_id': 502, 'card_number': 'hY02-001', 'card_type': 'Cheer'},
            ],
        }
        b_desc = [
            {'type': 'end_main'},
            {'type': 'baton_pass', 'zone': 'Back1', 'cost': 1, 'candidate_cheer_ids': [501, 502]},
        ]
        bsess = DecisionSession(view, b_desc, db=self.db)
        bsess.choose_candidate(1)  # pick baton_pass
        self.assertIsNone(bsess.final_action)  # must ask whether to archive White or Green Cheer!
        bsess.choose_candidate(1)  # pick second Cheer colour
        self.assertEqual(bsess.final_action, {'type': 'baton_pass', 'zone': 'Back1', 'cheer_ids': [502]})

    def test_generic_heuristic_policy_completes_audited_matches(self):
        for seed in (42, 46):
            game = self.registry.make_match_game(seed, 'start01_sora', 'start01_azki')
            bot = GenericHeuristicPolicy()
            orig = inventory(game)
            game.start()
            while not game.game_over:
                pid = game.current_player_id
                act, _ = bot.choose(game.observation_for(pid), game.legal_actions(pid))
                game.apply_action(pid, act)
            check_invariants(game, orig)
            self.assertIn(game.winner, ('A', 'B'))

    def test_ppo_v2_episode_gradients_and_checkpoint_roundtrip(self):
        trainer = PPOTrainerV2(lr=3e-4, seed=7)
        opp = self.registry.anchor_bot_for('start01_azki')
        trans, info = play_episode_v2(
            self.registry, trainer.model,
            {'seed': 42, 'deck_a': 'start01_sora', 'deck_b': 'start01_azki', 'seat': 'A', 'first': 'A', 'rng_seed': 99},
            opp, greedy_learner=False, audit=True,
        )
        self.assertGreater(len(trans), 5)
        self.assertIn(info['winner'], ('A', 'B'))
        stats = trainer.update(trans, epochs=2, minibatch_size=32)
        self.assertTrue(np.isfinite(stats['loss']))
        # Hash embedding must now receive non-zero gradient updates on seen Start01 cards!
        self.assertGreater(float(trainer.model.hash_emb.weight.abs().sum().item()), 0.0)

        with tempfile.TemporaryDirectory() as tmp:
            ckpt = Path(tmp) / 'v2_test.pt'
            trainer.matches = 16
            trainer.save(ckpt)
            loaded = PPOTrainerV2.load(ckpt)
            self.assertEqual(loaded.matches, 16)
            bot1 = FrozenV2Bot(trainer.model, db=self.db, greedy=True)
            bot2 = FrozenV2Bot.from_checkpoint(ckpt, greedy=True)
            game = self.registry.make_match_game(42, 'start01_sora', 'start01_azki')
            game.start()
            game.apply_action(game.current_player_id, {'type': 'choose_first', 'first_player_id': 'A'})
            v = game.observation_for('A')
            leg = game.legal_actions('A')
            self.assertEqual(bot1.choose(v, leg), bot2.choose(v, leg))

    def test_ppo_v2_device_resolution_and_portable_cpu_checkpoints(self):
        from rl_v2.network import resolve_device

        self.assertEqual(resolve_device('cpu'), torch.device('cpu'))
        expected_auto = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.assertEqual(resolve_device('auto'), expected_auto)

        trainer = PPOTrainerV2(lr=3e-4, seed=11, device='auto')
        opp = self.registry.anchor_bot_for('start01_azki')
        trans, _ = play_episode_v2(
            self.registry, trainer.model,
            {'seed': 42, 'deck_a': 'start01_sora', 'deck_b': 'start01_azki', 'seat': 'A', 'first': 'A', 'rng_seed': 101},
            opp, greedy_learner=False, audit=False,
        )
        stats = trainer.update(trans, epochs=1, minibatch_size=32)
        self.assertTrue(np.isfinite(stats['loss']))

        with tempfile.TemporaryDirectory() as tmp:
            ckpt = Path(tmp) / 'portable.pt'
            trainer.matches = 24
            trainer.save(ckpt)
            raw = torch.load(ckpt, map_location='cpu', weights_only=False)
            for tensor in raw['model_state'].values():
                self.assertEqual(tensor.device.type, 'cpu')
            for state_entry in raw['optimizer_state']['state'].values():
                for val in state_entry.values():
                    if isinstance(val, torch.Tensor):
                        self.assertEqual(val.device.type, 'cpu')
            # Must reload cleanly onto CPU and also onto auto/CUDA without device mismatches
            cpu_loaded = PPOTrainerV2.load(ckpt, device='cpu')
            self.assertEqual(cpu_loaded.matches, 24)
            cpu_stats = cpu_loaded.update(trans, epochs=1, minibatch_size=32)
            self.assertTrue(np.isfinite(cpu_stats['loss']))
            auto_loaded = PPOTrainerV2.load(ckpt, device='auto')
            auto_stats = auto_loaded.update(trans, epochs=1, minibatch_size=32)
            self.assertTrue(np.isfinite(auto_stats['loss']))

    def test_league_trainer_smoke_run_with_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / 'smoke_v2'
            t1 = train_league(target_matches=8, run_dir=run_dir, workers=1, batch_matches=4, eval_every=0, league_every=4)
            self.assertEqual(t1.matches, 8)
            self.assertTrue((run_dir / 'league' / 'league_0000004.pt').is_file())
            t2 = train_league(
                target_matches=12, run_dir=run_dir, workers=1, batch_matches=4,
                eval_every=0, league_every=4, lr=1e-4, lr_horizon=8, lr_floor=0.20, ent_coef=0.005, resume=True,
            )
            self.assertEqual(t2.matches, 12)
            self.assertAlmostEqual(t2.ent_coef, 0.005)
            self.assertAlmostEqual(t2.optimizer.param_groups[0]['lr'], 2e-5, places=7)

    def test_stdlib_ppo_v2_policy_matches_pytorch_transformer_across_full_match(self):
        from examples.ppo_v2_policy import DEFAULT_V2_NPZ, PPOV2Policy
        from rl_v2.export_npz import export_v2_to_npz

        with tempfile.TemporaryDirectory() as tmp:
            pt_file = Path(tmp) / 'check.pt'
            npz_file = Path(tmp) / 'check.npz'
            # Use the deployed 58k snapshot weights via FrozenV2Bot vs stdlib PPOV2Policy
            trainer = PPOTrainerV2(seed=123)
            trainer.save(pt_file)
            export_v2_to_npz(pt_file, npz_file)

            pt_bot = FrozenV2Bot.from_checkpoint(pt_file, greedy=True)
            cat_sora, _ = self.registry.decks['start01_sora']
            stdlib_bot = PPOV2Policy(cat_sora, checkpoint=npz_file, force_stdlib=True)

            game = self.registry.make_match_game(42, 'start01_sora', 'start01_azki')
            game.start()
            while not game.game_over:
                pid = game.current_player_id
                legal = game.legal_actions(pid)
                if legal[0]['type'] == 'choose_first':
                    act = next(a for a in legal if a['first_player_id'] == 'A')
                else:
                    view = game.observation_for(pid)
                    sess = DecisionSession(view, legal, db=self.db)
                    if sess.current_encoded is not None:
                        step = sess.current_encoded
                        s_logits = stdlib_bot.greedy_candidate_logits(step)
                        with torch.no_grad():
                            ef = torch.from_numpy(step.entity_feats).unsqueeze(0)
                            eb = torch.from_numpy(step.entity_buckets).unsqueeze(0)
                            epad = torch.zeros((1, step.entity_feats.shape[0]), dtype=torch.bool)
                            ck = torch.from_numpy(step.cand_kinds).unsqueeze(0)
                            cs = torch.from_numpy(step.cand_srcs).unsqueeze(0)
                            cd = torch.from_numpy(step.cand_dsts).unsqueeze(0)
                            cc = torch.from_numpy(step.cand_ctxs).unsqueeze(0)
                            cval = torch.ones((1, step.cand_kinds.shape[0]), dtype=torch.bool)
                            t_logits, _ = pt_bot.model(ef, eb, epad, ck, cs, cd, cc, cval)
                        np.testing.assert_allclose(s_logits, t_logits[0].numpy(), atol=1e-4)
                    act_pt, _ = pt_bot.choose(view, legal)
                    act_std, _ = stdlib_bot.choose(view, legal)
                    if act_std != act_pt and sess.current_encoded is not None:
                        top2 = np.sort(s_logits)[-2:] if len(s_logits) >= 2 else s_logits
                        self.assertLess(abs(float(top2[-1] - top2[0])), 1e-4,
                                        f'Non-tied action mismatch: std={act_std} pt={act_pt}')
                    else:
                        self.assertEqual(act_std, act_pt)
                    act = act_std
                game.apply_action(pid, act)
            self.assertTrue(DEFAULT_V2_NPZ.is_file())

    def test_distill_v1_into_v2_smoke(self):
        from rl_v2.distill_from_v1 import distill_v1_into_v2
        trainer, metrics = distill_v1_into_v2(episodes=8, epochs=2, lr=5e-4)
        self.assertEqual(metrics['episodes'], 8)
        self.assertGreater(metrics['transitions'], 50)
        self.assertTrue(np.isfinite(metrics['ce_loss']))
        self.assertGreater(trainer.updates, 0)

    def test_deck_importer_and_4_gate_promotion_audit(self):
        from engine.catalog import DEFAULT_DATA_DIR
        from rl_v2.deck_importer import audit_deck_promotion, import_deck_into_dataset
        src = DEFAULT_DATA_DIR / 'reference' / 'start01_sora.source.json'
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'expansion_pack'
            rep = import_deck_into_dataset(src, target, deck_slug='imported_sora', dataset_id='test_hbp10')
            self.assertEqual(rep['unbound_effects'], [])
            audit = audit_deck_promotion(target, 'imported_sora', fuzz_seeds=3)
            self.assertTrue(audit['ready_for_training'])
            self.assertEqual(audit['fuzz_matches_passed'], 3)

    def test_draw_before_bloom_and_overkill_collab_pure_observation_cues(self):
        from rl_v2.encoding import KIND_INDEX

        game, _ = make_game(42, rules_mode='start01')
        game.start()
        game.apply_action(game.current_player_id, {'type': 'choose_first', 'first_player_id': 'A'})
        view = game.observation_for('A')
        view['players']['A']['first_turn'] = False
        view['players']['A']['deck_count'] = 25
        view['collab_used'] = False

        # 1) Draw/Search Support (Nodoka hSD01-016) vs pure Bloom (hSD01-005) vs Manechan (hSD01-017)
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 0,
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        view['players']['A']['hand'] = [
            {'card_id': 901, 'card_number': 'hSD01-016'},  # Harusaki Nodoka (draw 3)
            {'card_id': 902, 'card_number': 'hSD01-017'},  # Manechan (hand shuffle - must NOT trigger cue)
            {'card_id': 903, 'card_number': 'hSD01-005'},  # 1st Sora (no bloom draw/search)
        ]
        legal = [
            {'type': 'play_support', 'card_id': 901},
            {'type': 'play_support', 'card_id': 902},
            {'type': 'bloom', 'card_id': 903, 'zone': 'Center'},
            {'type': 'end_main'},
        ]
        step = DecisionSession(view, legal, db=self.db).current_encoded
        self.assertEqual(step.cand_ctxs.shape[1], 16)
        self.assertAlmostEqual(float(step.cand_ctxs[0, 12]), 1.0)   # Nodoka gets +1.0
        self.assertAlmostEqual(float(step.cand_ctxs[1, 12]), 0.0)   # Manechan excluded
        self.assertAlmostEqual(float(step.cand_ctxs[2, 12]), -0.5)  # Pure Bloom gets -0.5

        # When deck <= 10, Draw-before-Bloom cue stays off and deck_risk activates on ctx[15]
        view['players']['A']['deck_count'] = 9
        step_low = DecisionSession(view, legal, db=self.db).current_encoded
        self.assertAlmostEqual(float(step_low.cand_ctxs[0, 12]), 0.0)
        self.assertAlmostEqual(float(step_low.cand_ctxs[2, 12]), 0.0)
        self.assertGreater(float(step_low.cand_ctxs[0, 15]), 0.0)

        # 2) Overkill Collab + Last-Funded-Backup Carry cue
        view['players']['A']['deck_count'] = 25
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-006', 'level': 2, 'hp': 240, 'damage': 0,
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 801, 'card_number': 'hY01-001', 'card_type': 'Cheer'}] * 3,
            'arts': {'0': {'cost': 'WWW', 'damage': 140}},
        }
        view['players']['A']['zones']['Collab'] = None
        view['players']['A']['zones']['Back1'] = {
            'card_number': 'hSD01-006', 'level': 2, 'hp': 240, 'damage': 0,
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 811, 'card_number': 'hY01-001', 'card_type': 'Cheer'}] * 3,
            'arts': {'0': {'cost': 'WWW', 'damage': 140}},
        }
        view['players']['A']['zones']['Back2'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 0,
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        view['players']['B']['zones']['Center'] = {
            'card_number': 'hSD01-008', 'level': 0, 'hp': 120, 'damage': 0,
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'G', 'damage': 20}},
        }
        view['players']['B']['zones']['Collab'] = None

        legal_c = [
            {'type': 'collab', 'zone': 'Back1'},
            {'type': 'collab', 'zone': 'Back2'},
            {'type': 'end_main'},
        ]
        step_c = DecisionSession(view, legal_c, db=self.db).current_encoded
        self.assertEqual(int(step_c.cand_kinds[0]), KIND_INDEX['collab'])
        # Back1 (loaded Lv2, 0 other funded Back) -> overkill=-0.5 AND last_funded_carry=-1.0 (polarity-consistent warning!)
        self.assertAlmostEqual(float(step_c.cand_ctxs[0, 10]), -0.5)
        self.assertAlmostEqual(float(step_c.cand_ctxs[0, 11]), -1.0)
        # Back2 (cheap 0-Cheer Debut) -> overkill=-0.5, last_funded_carry=0.0
        self.assertAlmostEqual(float(step_c.cand_ctxs[1, 10]), -0.5)
        self.assertAlmostEqual(float(step_c.cand_ctxs[1, 11]), 0.0)

        # 3) Option A #1: 2-Hit Combined KO Setup (ctx[13]=+1.0 on attack when partner finishes KO)
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-005', 'level': 1, 'hp': 170, 'damage': 0,
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 821, 'card_number': 'hY01-001', 'card_type': 'Cheer'}] * 2,
            'arts': {'0': {'cost': 'WW', 'damage': 60}},
        }
        view['players']['A']['zones']['Collab'] = {
            'card_number': 'hSD01-005', 'level': 1, 'hp': 170, 'damage': 0,
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 823, 'card_number': 'hY01-001', 'card_type': 'Cheer'}] * 2,
            'arts': {'0': {'cost': 'WW', 'damage': 50}},
        }
        view['players']['B']['zones']['Center'] = {
            'card_number': 'hSD01-008', 'level': 0, 'hp': 100, 'damage': 0,
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'G', 'damage': 20}},
        }
        view['players']['B']['zones']['Collab'] = {
            'card_number': 'hSD01-009', 'level': 2, 'hp': 220, 'damage': 0,
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'GG', 'damage': 80}},
        }
        legal_a = [
            {'type': 'attack', 'source': 'Center', 'target': 'Center', 'art_index': 0},
            {'type': 'attack', 'source': 'Center', 'target': 'Collab', 'art_index': 0},
            {'type': 'attack', 'source': 'Collab', 'target': 'Center', 'art_index': 0},
            {'type': 'attack', 'source': 'Collab', 'target': 'Collab', 'art_index': 0},
        ]
        step_a = DecisionSession(view, legal_a, db=self.db).current_encoded
        # Center (60) + Collab (50) = 110 >= 100 HP on opp Center -> ctx[13]=1.0, ctx[11]=0.0
        self.assertAlmostEqual(float(step_a.cand_ctxs[0, 11]), 0.0)
        self.assertAlmostEqual(float(step_a.cand_ctxs[0, 13]), 1.0)
        # Center (60) + Collab (50) = 110 < 220 HP on opp Collab -> ctx[13]=0.0
        self.assertAlmostEqual(float(step_a.cand_ctxs[1, 13]), 0.0)

        # 3b) Round B #2: KO Target Investment Priority (ctx[14] higher for loaded Lv2 than 0-Cheer Debut)
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-006', 'level': 2, 'hp': 240, 'damage': 0,
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 825, 'card_number': 'hY01-001', 'card_type': 'Cheer'}] * 3,
            'arts': {'0': {'cost': 'WWW', 'damage': 220}},
        }
        view['players']['B']['zones']['Collab']['attached'] = [
            {'card_id': 828, 'card_number': 'hY02-001', 'card_type': 'Cheer'},
            {'card_id': 829, 'card_number': 'hY02-001', 'card_type': 'Cheer'},
            {'card_id': 830, 'card_number': 'hY02-001', 'card_type': 'Cheer'},
        ]
        legal_prio = [
            {'type': 'attack', 'source': 'Center', 'target': 'Center', 'art_index': 0},  # 0-Cheer Lv0
            {'type': 'attack', 'source': 'Center', 'target': 'Collab', 'art_index': 0},  # 3-Cheer Lv2
        ]
        step_p = DecisionSession(view, legal_prio, db=self.db).current_encoded
        self.assertAlmostEqual(float(step_p.cand_ctxs[0, 14]), 0.0)
        self.assertGreater(float(step_p.cand_ctxs[1, 14]), 0.8)  # (2 + 3) / 6 = 0.833

        # 5) Round B #1: Defensive / Tempo Baton Pass (ctx[10] save value, ctx[11] incoming KO readiness)
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-006', 'level': 2, 'hp': 240, 'damage': 200,  # 40 HP left vs 80 threat!
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 851, 'card_number': 'hY01-001', 'card_type': 'Cheer'}] * 3,
            'arts': {'0': {'cost': 'WWW', 'damage': 40}},  # can't KO 100 HP opp Center
        }
        view['players']['A']['zones']['Back1'] = {
            'card_number': 'hSD01-006', 'level': 2, 'hp': 240, 'damage': 0,  # Healthy 240 HP!
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 861, 'card_number': 'hY01-001', 'card_type': 'Cheer'}] * 3,
            'arts': {'0': {'cost': 'WWW', 'damage': 140}},  # KOs 100 HP opp Center!
        }
        view['players']['A']['zones']['Back2'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 0,  # Healthy 120 HP, 0 Cheer
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        legal_bp = [
            {'type': 'baton_pass', 'zone': 'Back1', 'cost': 1, 'candidate_cheer_ids': [851]},
            {'type': 'baton_pass', 'zone': 'Back2', 'cost': 1, 'candidate_cheer_ids': [851]},
            {'type': 'end_main'},
        ]
        step_bp = DecisionSession(view, legal_bp, db=self.db).current_encoded
        # Back1 saves threatened Lv2 carry (ctx[10]=1.0) AND immediately unlocks KO (ctx[11]=1.0)
        self.assertAlmostEqual(float(step_bp.cand_ctxs[0, 10]), 1.0)
        self.assertAlmostEqual(float(step_bp.cand_ctxs[0, 11]), 1.0)
        # Back2 saves threatened Lv2 carry (ctx[10]=1.0), no attack upgrade (ctx[11]=0.0)
        self.assertAlmostEqual(float(step_bp.cand_ctxs[1, 10]), 1.0)
        self.assertAlmostEqual(float(step_bp.cand_ctxs[1, 11]), 0.0)

        # 4) Option A #2: Cheer Immediate-KO Unlock (+1.0) & Doomed Frontliner Warning (-1.0)
        view['pending_cheer'] = {'card_id': 999, 'card_number': 'hY01-001'}
        # Own Center: 100 dmg Art needs 2W (currently 1W -> adding 1W unlocks immediate KO on 100 HP opp Center!)
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-006', 'level': 2, 'hp': 240, 'damage': 0,
            'rested': False, 'face_down': False,
            'attached': [{'card_id': 831, 'card_number': 'hY01-001', 'card_type': 'Cheer'}],
            'arts': {'0': {'cost': 'WW', 'damage': 100}},
        }
        # Own Collab: 30 HP left facing 80 dmg opp Collab, weak 30 dmg Art -> Doomed frontliner!
        view['players']['A']['zones']['Collab'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 90,
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        view['players']['B']['zones']['Collab']['attached'] = [
            {'card_id': 841, 'card_number': 'hY02-001', 'card_type': 'Cheer'},
            {'card_id': 842, 'card_number': 'hY02-001', 'card_type': 'Cheer'},
        ]
        legal_ch = [
            {'type': 'attach_cheer', 'zone': 'Center'},
            {'type': 'attach_cheer', 'zone': 'Collab'},
            {'type': 'attach_cheer', 'zone': 'Back2'},
        ]
        step_ch = DecisionSession(view, legal_ch, db=self.db).current_encoded
        # Center unlocks immediate KO -> ctx[10]=+1.0, ctx[11]=0.0
        self.assertAlmostEqual(float(step_ch.cand_ctxs[0, 10]), 1.0)
        self.assertAlmostEqual(float(step_ch.cand_ctxs[0, 11]), 0.0)
        # Collab is doomed (30 HP vs 80 threat, no KO) -> ctx[10]=0.0, ctx[11]=-1.0
        self.assertAlmostEqual(float(step_ch.cand_ctxs[1, 10]), 0.0)
        self.assertAlmostEqual(float(step_ch.cand_ctxs[1, 11]), -1.0)
        # Back2 is safe -> ctx[10]=0.0, ctx[11]=0.0
        self.assertAlmostEqual(float(step_ch.cand_ctxs[2, 10]), 0.0)
        self.assertAlmostEqual(float(step_ch.cand_ctxs[2, 11]), 0.0)

        # 6) Round C #1: Search/Tutor Playability & Evolution-Pair Cue (prevent orphan/duplicate 1st Kronii x2!)
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 0,  # Debut Sora on Stage
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        view['players']['A']['zones']['Collab'] = None
        view['players']['A']['zones']['Back1'] = None
        view['players']['A']['zones']['Back2'] = None
        # Hold 1st AZKi (hSD01-010) in hand with 0 Debut AZKi on Stage -> searching Debut AZKi completes pair; searching another 1st AZKi is duplicate orphan!
        view['players']['A']['hand'] = [
            {'card_id': 951, 'card_number': 'hSD01-010'},  # 1st AZKi (orphan in hand!)
        ]
        legal_s = [
            {'type': 'effect_choice', 'step': 'search', 'card_id': 961, 'card_number': 'hSD01-005'},  # 1st Sora (can Bloom on Stage!)
            {'type': 'effect_choice', 'step': 'search', 'card_id': 962, 'card_number': 'hSD01-008'},  # Debut AZKi (completes 1st AZKi in hand!)
            {'type': 'effect_choice', 'step': 'search', 'card_id': 963, 'card_number': 'hSD01-010'},  # 1st AZKi duplicate orphan!
            {'type': 'effect_choice', 'step': 'search', 'card_id': None},
        ]
        step_s = DecisionSession(view, legal_s, db=self.db).current_encoded
        # 1st Sora: playable on Stage -> ctx[10]=+1.0, ctx[11]=0.0
        self.assertAlmostEqual(float(step_s.cand_ctxs[0, 10]), 1.0)
        self.assertAlmostEqual(float(step_s.cand_ctxs[0, 11]), 0.0)
        # Debut AZKi: playable (+1.0) AND completes 1st AZKi pair in hand (+0.5)!
        self.assertAlmostEqual(float(step_s.cand_ctxs[1, 10]), 1.0)
        self.assertAlmostEqual(float(step_s.cand_ctxs[1, 11]), 0.5)
        # Duplicate orphan 1st AZKi: orphan (-1.0) AND duplicate in hand (-0.5)!
        self.assertAlmostEqual(float(step_s.cand_ctxs[2, 10]), -1.0)
        self.assertAlmostEqual(float(step_s.cand_ctxs[2, 11]), -0.5)

        # 7) Round C #2: Attach Support (Tool/Mascot/Fan) Survival Cue
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 90,  # 30 HP left vs 80 threat -> doomed!
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        view['players']['A']['zones']['Back1'] = {
            'card_number': 'hSD01-005', 'level': 1, 'hp': 170, 'damage': 0,  # Safe Lv1 Back carry!
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'WW', 'damage': 60}},
        }
        view['players']['A']['hand'] = [
            {'card_id': 971, 'card_number': 'hSD01-019'},  # Support Tool/Mascot
        ]
        legal_sup = [
            {'type': 'attach_support', 'card_id': 971, 'zone': 'Center'},
            {'type': 'attach_support', 'card_id': 971, 'zone': 'Back1'},
            {'type': 'end_main'},
        ]
        step_sup = DecisionSession(view, legal_sup, db=self.db).current_encoded
        # Doomed Center -> ctx[11] = -1.0
        self.assertAlmostEqual(float(step_sup.cand_ctxs[0, 11]), -1.0)
        # Safe Lv1 Back -> ctx[10] = +0.5, ctx[11] = 0.0
        self.assertAlmostEqual(float(step_sup.cand_ctxs[1, 10]), 0.5)
        self.assertAlmostEqual(float(step_sup.cand_ctxs[1, 11]), 0.0)

        # 8) Round D: Bloom Survival & Still-Doomed Warning (ctx[10]=+1.0 saves from lethal, ctx[11]=-1.0 still doomed)
        view['players']['A']['zones']['Center'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 60,  # 60 HP left vs 80 threat!
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        view['players']['A']['zones']['Collab'] = {
            'card_number': 'hSD01-003', 'level': 0, 'hp': 120, 'damage': 110,  # 10 HP left -> even 170 HP Lv1 has 60 HP < 80 threat!
            'rested': False, 'face_down': False, 'attached': [],
            'arts': {'0': {'cost': 'W', 'damage': 30}},
        }
        view['players']['A']['hand'] = [
            {'card_id': 981, 'card_number': 'hSD01-005'},  # 1st Sora (170 HP -> Center goes 60->110 HP > 80 threat; Collab goes 10->60 HP < 80 threat!)
        ]
        legal_bl = [
            {'type': 'bloom', 'card_id': 981, 'zone': 'Center'},
            {'type': 'bloom', 'card_id': 981, 'zone': 'Collab'},
            {'type': 'end_main'},
        ]
        step_bl = DecisionSession(view, legal_bl, db=self.db).current_encoded
        # Center Bloom saves from lethal -> ctx[10]=+1.0, ctx[11]=0.0
        self.assertAlmostEqual(float(step_bl.cand_ctxs[0, 10]), 1.0)
        self.assertAlmostEqual(float(step_bl.cand_ctxs[0, 11]), 0.0)
        # Collab Bloom STILL dies to 80 threat (60 HP left) -> ctx[10]=0.0, ctx[11]=-1.0
        self.assertAlmostEqual(float(step_bl.cand_ctxs[1, 10]), 0.0)
        self.assertAlmostEqual(float(step_bl.cand_ctxs[1, 11]), -1.0)


if __name__ == '__main__':
    unittest.main()
