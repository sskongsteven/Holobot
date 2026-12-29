"""Comprehensive tests for FUWAMOCO & IRyS expansion decks, effects, RL v2, and Unity desktop bridge."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

SIM_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = SIM_ROOT.parent
EXP_DIR = SIM_ROOT / 'data' / 'expansion'
UNITY_CARDS_DIR = REPO_ROOT / 'Assets' / 'StreamingAssets' / 'Cards'

from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.deck_validator import validate_and_prepare_deck
import engine.expansion_effects  # noqa: F401
from engine.game import Game
from engine.player_side import PlayerSide
from engine.validation import check_invariants, inventory
from rl_v2.heuristic_bot import GenericHeuristicPolicy


class ExpansionDeckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exp_cat = CardCatalog.load(EXP_DIR, effects_enabled=False)
        cls.s01_cat = CardCatalog.load(DEFAULT_DATA_DIR, effects_enabled=True)
        cls.fwmc_doc = cls.exp_cat.load_deck(EXP_DIR / 'decks' / 'fuwamoco.json')
        cls.irys_doc = cls.exp_cat.load_deck(EXP_DIR / 'decks' / 'irys.json')

    def _make_full_game(self, seed=42, deck_a=None, deck_b=None):
        doc_a = deck_a or self.fwmc_doc
        doc_b = deck_b or self.irys_doc
        oa, ma, ca, oka, erra = validate_and_prepare_deck(doc_a, catalog=self.exp_cat)
        ob, mb, cb, okb, errb = validate_and_prepare_deck(doc_b, catalog=self.exp_cat)
        self.assertTrue(oka, erra)
        self.assertTrue(okb, errb)
        sa = PlayerSide('A', doc_a['name'], oa, ma, ca)
        sb = PlayerSide('B', doc_b['name'], ob, mb, cb)
        return Game(sa, sb, seed=seed, rules_mode='full')

    def test_unity_assets_cover_all_four_decks(self):
        unity_doc = json.loads((UNITY_CARDS_DIR / 'cards.json').read_text(encoding='utf-8'))
        by_id = {c['card_id']: c for c in unity_doc['cards']}
        for cat, dpath in (
            (self.s01_cat, DEFAULT_DATA_DIR / 'decks' / 'start01_sora.json'),
            (self.s01_cat, DEFAULT_DATA_DIR / 'decks' / 'start01_azki.json'),
            (self.exp_cat, EXP_DIR / 'decks' / 'fuwamoco.json'),
            (self.exp_cat, EXP_DIR / 'decks' / 'irys.json'),
        ):
            exp = cat.expand_deck(cat.load_deck(dpath))
            for cid in {exp['oshi'], *exp['deck'], *exp['cheer']}:
                self.assertIn(cid, by_id, f'Missing {cid} in Unity cards.json')
                img_path = UNITY_CARDS_DIR / by_id[cid]['image']
                self.assertTrue(img_path.is_file(), f'Missing Unity card image: {img_path}')

    def test_fuwamoco_stage_skill_red_as_blue_only_on_twins(self):
        game = self._make_full_game(seed=7)
        game.start()
        side = game.player_a  # FUWAMOCO Oshi hBP08-003
        fuwawa = next(c for c in side.deck if c.number == 'hBP08-059')
        non_twin = next(c for c in game.player_b.deck if c.number == 'hBP01-092')
        red_cheers = side.cheer_deck[:3]
        for ch in red_cheers:
            fuwawa.attach(ch)
        side.zones['Center'] = fuwawa
        # hBP08-059 Art 1 requires BBB; 3 Red Cheers on Fuwawa satisfy BBB via hBP08-003 Stage Skill!
        self.assertTrue(game.effects.can_pay_art(game, side, 'Center', 0))
        # On a non-Fuwawa/Mococo holomem, Red Cheer does NOT count as Blue (Q640)
        self.assertEqual(game.effects.effective_cheer_colors(side, non_twin, red_cheers[0]), {'Red'})
        self.assertEqual(game.effects.effective_cheer_colors(side, fuwawa, red_cheers[0]), {'Red', 'Blue'})

    def test_fuwamoco_uses_hsd14_010_holoan_not_hsd04_010(self):
        main_ids = {r['card_id']: r['quantity'] for r in self.fwmc_doc['main_deck']}
        self.assertNotIn('hSD04-010', main_ids)
        self.assertEqual(main_ids.get('hSD14-010'), 2)
        game = self._make_full_game(seed=13)
        game.start()
        side = game.player_a
        holoan = next(c for c in side.deck if c.number == 'hSD14-010')
        self.assertTrue(holoan.limited)
        self.assertEqual(holoan.supportType, 'Staff')
        # Put holoAN into hand and verify resolving it draws 3 cards
        side.deck.remove(holoan)
        side.hand.append(holoan)
        game.active_player = side
        game.passive_player = game.player_b
        before_hand = len(side.hand)
        side.begin_support(holoan)
        game.effects.begin(game, holoan.effect_ids[0], support=holoan.id)
        self.assertEqual(len(side.hand), before_hand - 1 + 3)

    def test_fuwamoco_hbp03_050_dual_aliases_and_free_mococo_art(self):
        game = self._make_full_game(seed=9)
        game.start()
        side = game.player_a
        fwmc_1st = next(c for c in side.deck if c.number == 'hBP03-050')
        self.assertTrue(fwmc_1st.has_name('フワワ・アビスガード'))
        self.assertTrue(fwmc_1st.has_name('モココ・アビスガード'))
        self.assertTrue(fwmc_1st.has_name('FUWAMOCO'))
        mococo_free = next(c for c in side.deck if c.number == 'hBP03-037')
        side.zones['Center'] = fwmc_1st  # counts as Fuwawa!
        side.zones['Collab'] = mococo_free
        # 0 Cheer attached, yet hBP03-037 Art 1 is playable because Center is Fuwawa
        self.assertTrue(game.effects.can_pay_art(game, side, 'Collab', 0))

    def test_bloom_gloom_and_guyrys_attachment_rules(self):
        game = self._make_full_game(seed=11)
        game.start()
        side = game.player_b  # IRyS
        irys = next(c for c in side.deck if c.number == 'hBP08-014')
        kronii = next(c for c in side.deck if c.number == 'hBP01-092')
        mascot = next(c for c in side.deck if c.number == 'hBP08-105')
        fan = next(c for c in side.deck if c.number == 'hBP08-106')
        side.zones['Center'] = irys
        side.zones['Back1'] = kronii
        # Bloom&Gloom gives +20 HP and +20 Arts when on IRyS with White + Purple Cheer
        irys.attach(mascot)
        game.effects.sync_stage_hp(game, check_downs=False)
        self.assertEqual(irys.hp + irys.extra_hp, 220)
        white = next(c for c in side.cheer_deck if c.cheer_color == 'White')
        purple = next(c for c in side.cheer_deck if c.cheer_color == 'Purple')
        irys.attach(white)
        irys.attach(purple)
        game.player_a.zones['Center'] = next(c for c in game.player_a.deck if c.number == 'hBP08-034')
        mod = game.effects.compute_attack_modifier(game, side, 'Center', game.player_a, 'Center', 0)
        self.assertEqual(mod, 20)
        # GuyRyS can attach to IRyS, NOT Kronii
        from engine.effect_registry import EFFECT_REGISTRY
        spec = EFFECT_REGISTRY['hBP08-106.ability.1']
        self.assertTrue(spec.can_stay_attached(game, side, 'Center', irys, fan))
        self.assertFalse(spec.can_stay_attached(game, side, 'Back1', kronii, fan))

    def test_fuwamoco_vs_irys_full_matches_invariants(self):
        bot = GenericHeuristicPolicy(self.s01_cat, extra_catalogs=(self.exp_cat,))
        for seed in range(5):
            game = self._make_full_game(seed=500 + seed)
            orig = inventory(game)
            game.start()
            steps = 0
            while not game.game_over:
                pid = game.current_player_id
                act, _ = bot.choose(game.observation_for(pid), game.legal_actions(pid))
                game.apply_action(pid, act)
                steps += 1
                self.assertLess(steps, 4000)
            check_invariants(game, orig)

    def test_desktop_bridge_stdlib_multi_deck_and_decklist_payload(self):
        # Test with Unity's bundled stdlib Python if available, else current sys.executable
        bundled = REPO_ROOT / 'Tools' / 'Python' / 'python.exe'
        py = str(bundled) if bundled.is_file() else sys.executable
        payload = '\n'.join([
            json.dumps({
                'cmd': 'start',
                'paced': True,
                'human': 'A',
                'humanDeck': 'fuwamoco',
                'botDeck': 'irys',
                'policy': 'ppo_v2',
                'seed': 42,
            }),
            json.dumps({'cmd': 'tick', 'version': 0}),
        ]) + '\n'
        res = subprocess.run(
            [py, '-B', '-u', str(SIM_ROOT / 'desktop_bridge.py'), str(UNITY_CARDS_DIR / 'cards.json')],
            cwd=str(SIM_ROOT),
            input=payload,
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=20,
            check=True,
        )
        lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2, f'Unexpected output: {res.stdout}\nStderr: {res.stderr}')
        snap = json.loads(lines[0])
        self.assertNotIn('error', snap)
        self.assertEqual(snap['humanDeck'], 'fuwamoco')
        self.assertEqual(snap['botDeck'], 'irys')
        self.assertEqual(snap['human']['oshi'], 'hBP08-003')
        self.assertEqual(snap['bot']['oshi'], 'hBP08-001')
        slugs = [d['slug'] for d in snap['decks']]
        self.assertEqual(slugs, ['fuwamoco', 'irys', 'lamy', 'mio', 'raden', 'vivi'])
        for d in snap['decks']:
            self.assertEqual(sum(r['quantity'] for r in d['main']), 50)
            self.assertEqual(sum(r['quantity'] for r in d['cheer']), 20)
        snap2 = json.loads(lines[1])
        self.assertNotIn('error', snap2)
        self.assertEqual(snap2['version'], 1)

    def test_phase1_scheduler_tier_matching_mirrors_and_annealing(self):
        import numpy as np
        from rl_v2.league_train import PFSPLeagueScheduler

        rng = np.random.default_rng(123)
        decks = ('start01_sora', 'start01_azki', 'fuwamoco', 'irys')
        sched = PFSPLeagueScheduler(decks, rng, start01_ratio=0.20, mirror_prob=0.25)
        sched.load_state_dict({}, legacy_matches=991_072, legacy_decks=('start01_sora', 'start01_azki'))
        self.assertEqual(sched.deck_play_counts['start01_sora'], 495_536)
        self.assertEqual(sched.deck_play_counts['fuwamoco'], 0)
        self.assertEqual(sched.deck_play_counts['irys'], 0)

        # Sample 200 deals (800 matches): verify zero cross-tier matches and presence of mirrors & both tiers
        specs = sched.sample_rollout_specs(991_072, 800)
        start01_deals = 0
        mirror_deals = 0
        cross_c_deals = 0
        for sp in specs[::4]:
            a_s01 = sp['deck_a'].startswith('start01_')
            b_s01 = sp['deck_b'].startswith('start01_')
            self.assertEqual(a_s01, b_s01, f'Cross-tier pairing disallowed: {sp["deck_a"]} vs {sp["deck_b"]}')
            if a_s01:
                start01_deals += 1
            elif sp['deck_a'] == sp['deck_b']:
                mirror_deals += 1
            else:
                cross_c_deals += 1
        self.assertGreater(start01_deals, 15)
        self.assertGreater(mirror_deals, 15)
        self.assertGreater(cross_c_deals, 80)

        # Anchor ratio annealing: 0.50 early -> 0.15 when well-trained and beating anchor >= 80%
        self.assertAlmostEqual(sched.constructed_anchor_prob('fuwamoco', 'irys'), 0.50)
        sched.deck_play_counts['fuwamoco'] = 25_000
        sched.deck_play_counts['irys'] = 25_000
        sched.ema_winrate['fuwamoco|anchor'] = 0.82
        sched.ema_winrate['irys|anchor'] = 0.80
        self.assertAlmostEqual(sched.constructed_anchor_prob('fuwamoco', 'irys'), 0.15)

        # State round-trip
        saved = sched.state_dict()
        sched2 = PFSPLeagueScheduler(decks, np.random.default_rng(7))
        sched2.load_state_dict(saved)
        self.assertEqual(sched2.deck_play_counts['fuwamoco'], 25_000)
        self.assertAlmostEqual(sched2.ema_winrate['irys|anchor'], 0.80)

    def test_weak_deck_focus_upweights_lagging_decks_without_starving_leaders(self):
        import numpy as np
        from rl_v2.league_train import PFSPLeagueScheduler

        decks = ('fuwamoco', 'irys', 'lamy', 'mio', 'raden', 'vivi')
        sched_uniform = PFSPLeagueScheduler(decks, np.random.default_rng(1), weak_deck_focus=0.0)
        sched_focus = PFSPLeagueScheduler(decks, np.random.default_rng(1), weak_deck_focus=1.0)
        for s in (sched_uniform, sched_focus):
            for d in decks:
                s.deck_play_counts[d] = 200_000
            s.ema_winrate.update({
                'raden|anchor': 0.58, 'raden|self': 0.35,
                'mio|anchor': 0.81, 'mio|self': 0.35,
                'lamy|anchor': 0.99, 'lamy|self': 0.80,
                'vivi|anchor': 0.99, 'vivi|self': 0.46,
                'irys|anchor': 0.91, 'irys|self': 0.53,
                'fuwamoco|anchor': 0.96, 'fuwamoco|self': 0.40,
            })

        w_uni = dict(zip(decks, sched_uniform.constructed_deck_weights()))
        w_foc = dict(zip(decks, sched_focus.constructed_deck_weights()))
        self.assertAlmostEqual(w_uni['raden'], 1.0 / 6.0, places=5)
        self.assertGreater(w_foc['raden'], w_foc['mio'])
        self.assertGreater(w_foc['mio'], w_foc['lamy'])
        self.assertGreater(w_foc['raden'], 0.22)
        self.assertGreater(w_foc['lamy'], 0.11)  # strong decks still well-represented

        # Lagging decks get boosted mirror sparring and per-deck entropy scaling; leaders stay untouched
        self.assertGreater(sched_focus.constructed_mirror_prob('raden'), sched_focus.mirror_prob)
        self.assertGreater(sched_focus.constructed_mirror_prob('mio'), sched_focus.mirror_prob)
        self.assertAlmostEqual(sched_focus.constructed_mirror_prob('lamy'), sched_focus.mirror_prob)
        self.assertGreater(sched_focus.deck_ent_scale('mio'), 1.0)
        self.assertAlmostEqual(sched_focus.deck_ent_scale('lamy'), 1.0)
        self.assertAlmostEqual(sched_uniform.deck_ent_scale('mio'), 1.0)

        # Phase-3 mature anchor tail (0.95+ WR -> 0.08) and self_greedy sparring/deficit awareness
        sched_focus.ema_winrate['lamy|anchor'] = 0.96
        sched_focus.ema_winrate['vivi|anchor'] = 0.96
        self.assertAlmostEqual(sched_focus.constructed_anchor_prob('lamy', 'vivi'), 0.08)
        sched_focus.ema_winrate['vivi|mirror_self_greedy'] = 0.30
        self.assertGreater(sched_focus.deck_deficit('vivi'), 0.0)
        sched_focus.register_history(Path('league_5520000.pt'), is_constructed=True)
        specs = sched_focus.sample_rollout_specs(5_520_000, 160)
        self.assertTrue(any(sp['opp_kind'] == 'self_greedy' for sp in specs))

    def test_heuristic_bot_saves_hp_for_sp_and_prefers_safe_bloom_cheer(self):
        from rl_v2.heuristic_bot import GenericHeuristicPolicy
        from tests.test_expansion_batch2 import _make_expansion_game, _advance_to_main, _move_to_hand

        game, cat = _make_expansion_game('mio', 'vivi', seed=42)
        _advance_to_main(game, first_player='A')
        sa = game.player_a
        bot = GenericHeuristicPolicy(cat)

        # 1) Mio Oshi (1 HP normal skill vs 2 HP SP skill): at 1 HP with SP unused, hold HP instead of burning oshi_skill!
        sa.holopower = [sa.deck.pop()]
        view = game.observation_for('A')
        legal_oshi = [{'type': 'oshi_skill'}, {'type': 'end_main'}]
        act, _ = bot.choose(view, legal_oshi)
        self.assertEqual(act['type'], 'end_main')

        # Once SP is already used, Mio freely uses her 1-HP oshi_skill
        game.effects.sp_used.add('A')
        view2 = game.observation_for('A')
        act2, _ = bot.choose(view2, legal_oshi)
        self.assertEqual(act2['type'], 'oshi_skill')

        # 2) Survival-aware + Bloom-aware Cheer: doomed Center (10 HP left vs Vivi ready 20+ dmg) vs healthy Back Mio with 2nd Mio in hand
        sb = game.player_b
        opp_c = sb.zones['Center']
        opp_c.attached.append(sb.cheer_deck.pop())
        opp_c.attached.append(sb.cheer_deck.pop())
        sa.zones['Center'].damage = sa.zones['Center'].hp - 10
        back_mio = next(c for c in sa.deck if c.cardType == 'Holomem' and c.level == 0 and c.has_name('大神ミオ'))
        sa.deck.remove(back_mio)
        back_mio.flipUp()
        sa.zones['Back1'] = back_mio
        _move_to_hand(sa, 'hBP09-035')  # 2nd Mio (needs 3 Cheer)
        v_cheer = game.observation_for('A')
        v_cheer['pending_cheer'] = {'card_number': sa.cheer_deck[0].number}
        attach_acts = [{'type': 'attach_cheer', 'zone': 'Center'}, {'type': 'attach_cheer', 'zone': 'Back1'}]
        chosen, _ = bot.choose(v_cheer, attach_acts)
        self.assertEqual(chosen['zone'], 'Back1')

    def test_ppo_v2_update_supports_per_step_ent_scale(self):
        import numpy as np
        from rl_v2.network import PPOTrainerV2
        from rl_v2.league_train import DeckRegistry, play_episode_v2

        exp_dir = Path(__file__).resolve().parent.parent / 'data' / 'expansion'
        reg = DeckRegistry([exp_dir])
        trainer = PPOTrainerV2(seed=7, device='cpu')
        spec = dict(
            seed=42, deck_a='mio', deck_b='vivi', seat='A', first='A',
            opp_kind='anchor', opp_ckpt='', opp_tag='anchor', ent_scale=1.8, rng_seed=123,
        )
        tr, _ = play_episode_v2(reg, trainer.model, spec, reg.anchor_bot_for('vivi'), greedy_learner=False)
        self.assertTrue(len(tr) > 0 and len(tr[0]) == 6)
        self.assertAlmostEqual(tr[0][5], 1.8)
        stats = trainer.update(tr, epochs=1, minibatch_size=64)
        self.assertIn('entropy', stats)
        self.assertGreaterEqual(stats['entropy'], 0.0)

    def test_encoding_v2_exact_ko_damage_and_bloom_cheer_lookahead(self):
        from rl_v2.encoding import DecisionSession
        from tests.test_expansion_batch2 import _make_expansion_game, _advance_to_main, _move_to_hand

        # 1) Vivi Center with Make-up (+20) vs Lamy Collab (140 HP) with 7 cards in opp hand -> hBP10-068 Buzz 70 + 50 + 20 = 140 (exact KO!)
        game, cat = _make_expansion_game('vivi', 'lamy', seed=42)
        _advance_to_main(game, first_player='A')
        sa, sb = game.player_a, game.player_b
        sa.first_turn = False
        vivi_buzz = next(c for c in sa.deck + sa.hand if c.number == 'hBP10-068')
        if vivi_buzz in sa.deck:
            sa.deck.remove(vivi_buzz)
        elif vivi_buzz in sa.hand:
            sa.hand.remove(vivi_buzz)
        vivi_buzz.flipUp()
        sa.zones['Center'] = vivi_buzz
        makeup = _move_to_hand(sa, 'hBP09-109')
        sa.hand.remove(makeup)
        makeup.flipUp()
        vivi_buzz.attach(makeup)
        for _ in range(2):
            vivi_buzz.attach(sa.cheer_deck.pop())
        while len(sb.hand) < 7:
            sb.hand.append(sb.deck.pop())
        sb.zones['Center'].hp = 200
        sb.zones['Center'].damage = 0
        opp_collab = next(c for c in sb.deck if c.cardType == 'Holomem' and c.hp == 130)
        sb.deck.remove(opp_collab)
        opp_collab.flipUp()
        opp_collab.hp = 140
        sb.zones['Collab'] = opp_collab
        view = game.observation_for('A')
        legal_atks = [
            {'type': 'attack', 'source': 'Center', 'target': 'Center', 'art_index': 0},
            {'type': 'attack', 'source': 'Center', 'target': 'Collab', 'art_index': 0},
        ]
        sess = DecisionSession(view, legal_atks, db=None)
        enc = sess.current_encoded
        # Center (200 HP) is NOT KO (ctx[11]==0.0); Collab (140 HP) IS exact KO (ctx[11]==1.0, dmg=140 -> ctx[10]=140/300)
        self.assertAlmostEqual(float(enc.cand_ctxs[0][11]), 0.0)
        self.assertAlmostEqual(float(enc.cand_ctxs[1][11]), 1.0)
        self.assertAlmostEqual(float(enc.cand_ctxs[1][10]), 140.0 / 300.0, places=4)

        # 2) Bloom-in-hand Cheer lookahead: 1st Mio (GN, already has 3 Cheer incl. Green) + 2nd Mio (GNNN, 4-Cheer Art) in hand
        g2, _ = _make_expansion_game('mio', 'vivi', seed=42)
        _advance_to_main(g2, first_player='A')
        m_a = g2.player_a
        mio1 = next(c for c in m_a.deck + m_a.hand if c.number == 'hBP09-033')
        if mio1 in m_a.deck:
            m_a.deck.remove(mio1)
        elif mio1 in m_a.hand:
            m_a.hand.remove(mio1)
        mio1.flipUp()
        m_a.zones['Center'] = mio1
        green_ch = next(c for c in m_a.cheer_deck if 'Green' in (c.color or ()))
        m_a.cheer_deck.remove(green_ch)
        mio1.attach(green_ch)
        for _ in range(2):
            mio1.attach(m_a.cheer_deck.pop())
        _move_to_hand(m_a, 'hBP09-035')  # 2nd Mio needs GNNN (4 Cheer)
        shiori = next(c for c in m_a.deck + m_a.hand if c.cardType == 'Holomem' and not c.has_name('大神ミオ'))
        if shiori in m_a.deck:
            m_a.deck.remove(shiori)
        elif shiori in m_a.hand:
            m_a.hand.remove(shiori)
        shiori.flipUp()
        shiori.attach(m_a.cheer_deck.pop())
        m_a.zones['Back1'] = shiori
        v2 = g2.observation_for('A')
        v2['pending_cheer'] = {'card_number': m_a.cheer_deck[0].number}
        s2 = DecisionSession(v2, [{'type': 'attach_cheer', 'zone': 'Center'}, {'type': 'attach_cheer', 'zone': 'Back1'}])
        e2 = s2.current_encoded
        # Center unlocks 2nd Mio's 4-Cheer Art in hand (ctx[14]==0.75, ctx[13]==0.5); Back1 Shiori already satisfies its 1-Cheer art
        self.assertAlmostEqual(float(e2.cand_ctxs[0][14]), 0.75)
        self.assertAlmostEqual(float(e2.cand_ctxs[0][13]), 0.5)
        self.assertAlmostEqual(float(e2.cand_ctxs[1][14]), 0.0)

    def test_constructed_pfsp_pool_includes_stratified_historical_anchors(self):
        import numpy as np
        from rl_v2.league_train import PFSPLeagueScheduler

        sched = PFSPLeagueScheduler(('fuwamoco', 'irys', 'lamy', 'mio', 'raden', 'vivi'), np.random.default_rng(7))
        for i in range(1, 101):
            sched.register_history(Path(f'league_{i * 8000:07d}.pt'), is_constructed=True)
        pool = sched._active_pfsp_pool(is_constructed=True)
        self.assertEqual(len(pool), 24)
        # Last 18 are the newest snapshots (83..100); first 6 are stratified older anchors from mature history
        names = [Path(p).name for p in pool]
        self.assertEqual(names[-1], 'league_0800000.pt')
        self.assertEqual(names[-18], 'league_0664000.pt')
        self.assertTrue(all(int(n.split('_')[1].split('.')[0]) < 664000 for n in names[:6]))
        self.assertTrue(all(int(n.split('_')[1].split('.')[0]) >= 328000 for n in names[:6]))

        # Champion-pinned PFSP keeps top older champions permanently inside the 24-slot active pool
        sched.register_champion(Path('league_0480000.pt'))
        sched.register_champion(Path('league_0560000.pt'))
        pool_pinned = sched._active_pfsp_pool(is_constructed=True)
        names_p = [Path(p).name for p in pool_pinned]
        self.assertEqual(len(pool_pinned), 24)
        self.assertIn('league_0480000.pt', names_p)
        self.assertIn('league_0560000.pt', names_p)
        self.assertEqual(names_p[-1], 'league_0800000.pt')

    def test_phase4_ema_weights_and_unbiased_weak_deck_focus(self):
        import tempfile
        import numpy as np
        import torch
        from rl_v2.network import PPOTrainerV2, FrozenV2Bot
        from rl_v2.league_train import PFSPLeagueScheduler

        # 1) Polyak EMA updates smoothly, persists in latest.pt, and exports cleanly with use_ema_weights=True
        trainer = PPOTrainerV2(lr=1e-4, ema_decay=0.9, seed=7, device='cpu')
        self.assertIsNotNone(trainer.ema_model)
        with torch.no_grad():
            for p in trainer.model.parameters():
                p.add_(1.0)
        trainer.update_ema()
        p_raw = next(trainer.model.parameters()).detach().clone()
        p_ema = next(trainer.ema_model.parameters()).detach().clone()
        # EMA should have moved exactly 10% toward raw (0.9 * old + 0.1 * (old + 1.0) = old + 0.1)
        self.assertAlmostEqual(float((p_raw - p_ema).abs().mean()), 0.9, places=4)

        with tempfile.TemporaryDirectory() as td:
            latest_p = Path(td) / 'latest.pt'
            snap_p = Path(td) / 'snap_ema.pt'
            trainer.save(latest_p)
            trainer.save(snap_p, use_ema_weights=True)

            loaded = PPOTrainerV2.load(latest_p, device='cpu')
            self.assertAlmostEqual(loaded.ema_decay, 0.9)
            self.assertIsNotNone(loaded.ema_model)
            self.assertAlmostEqual(
                float((next(loaded.ema_model.parameters()) - p_ema).abs().max()), 0.0, places=6
            )
            bot = FrozenV2Bot.from_checkpoint(snap_p)
            self.assertAlmostEqual(
                float((next(bot.model.parameters()).detach() - p_ema).abs().max()), 0.0, places=6
            )

        # 2) Unbiased weak_deck_focus ignores cross-deck matchup asymmetry and uses eval vs-Heuristic + mirrors
        sched = PFSPLeagueScheduler(
            ('fuwamoco', 'irys', 'lamy', 'mio', 'raden', 'vivi'),
            np.random.default_rng(11),
            mirror_prob=0.32,
            weak_deck_focus=1.0,
        )
        for d in sched.constructed_decks:
            sched.deck_play_counts[d] = 500_000
        # Simulate cross-deck losses for fuwamoco vs lamy (should NOT contaminate deficit)
        for _ in range(40):
            sched.record_outcomes([dict(deck_a='fuwamoco', deck_b='lamy', seat='A', opponent='self', reward=-1.0)])
        sched.update_eval_anchor_wr({
            'fuwamoco': {'wins': 37, 'games': 40},  # 92.5% -> 0 deficit
            'raden': {'wins': 32, 'games': 40},     # 80.0% -> 0.12 deficit
            'lamy': {'wins': 38, 'games': 40},      # 95.0% -> 0 deficit
            'irys': {'wins': 37, 'games': 40},
            'mio': {'wins': 37, 'games': 40},
            'vivi': {'wins': 39, 'games': 40},
        })
        self.assertAlmostEqual(sched.deck_deficit('fuwamoco'), 0.0, places=4)
        self.assertGreater(sched.deck_deficit('raden'), 0.10)
        self.assertLessEqual(sched.deck_ent_scale('raden'), 1.5)
        self.assertGreater(sched.constructed_mirror_prob('raden'), 0.32)
        w = sched.constructed_deck_weights()
        idx_r = list(sched.constructed_decks).index('raden')
        idx_l = list(sched.constructed_decks).index('lamy')
        self.assertGreater(w[idx_r], w[idx_l])

    def test_encoding_low_deck_risk_fwmc_sequencing_and_opponent_passive_atk_badge(self):
        from rl_v2.encoding import DecisionSession, OWN_OSHI_TOKEN, D_CARD_STATIC
        from tests.test_expansion_batch2 import _make_expansion_game, _advance_to_main, _move_to_hand
        from desktop_bridge import side_view

        # 1) Raden low-deck danger cue: deck <= 4 flags OWN_OSHI off+25 and collab/draw play_support ctx[15]
        g, _ = _make_expansion_game('raden', 'lamy', seed=42)
        _advance_to_main(g, first_player='A')
        sa = g.player_a
        while len(sa.deck) > 4:
            sa.archive.append(sa.deck.pop())
        nodoka = _move_to_hand(sa, 'hSD01-016') if any(c.number == 'hSD01-016' for c in sa.deck + sa.hand + sa.archive) else next(
            (c for c in sa.hand if c.cardType == 'Support' and getattr(c, 'supportType', '') in ('Staff', 'Event', 'Item')), None
        )
        # Ensure we have a Back1 member to test collab action
        b1 = next(c for c in sa.hand + sa.archive if c.cardType == 'Holomem' and c.level == 0)
        if b1 in sa.hand:
            sa.hand.remove(b1)
        elif b1 in sa.archive:
            sa.archive.remove(b1)
        b1.flipUp()
        sa.zones['Back1'] = b1
        view = g.observation_for('A')
        acts = [{'type': 'collab', 'zone': 'Back1'}, {'type': 'end_main'}]
        if nodoka is not None and nodoka in sa.hand:
            acts.append({'type': 'play_support', 'card_id': nodoka.id})
        enc = DecisionSession(view, acts).current_encoded
        self.assertAlmostEqual(float(enc.entity_feats[OWN_OSHI_TOKEN, D_CARD_STATIC + 25]), (10.0 - 4.0) / 8.0, places=4)
        self.assertAlmostEqual(float(enc.cand_ctxs[0][15]), (8.0 - 4.0) / 6.0, places=4)
        self.assertAlmostEqual(float(enc.cand_ctxs[1][15]), 0.0, places=4)

        # 2) Opponent Lamy passive Stage Skill (+20 ATK) is visible in bridge side_view even during Player A's turn!
        sb_view = side_view(view['players']['B'], g.player_b, {}, g)
        center_slot = next(s for s in sb_view['slots'] if s['zone'] == 'Center')
        self.assertGreaterEqual(center_slot['attackBonus'], 20)

        # 3) FUWAMOCO attack sequencing cue: Mococo (+1.0) vs Fuwawa 2nd (-0.5) when both ready before Mococo attacks
        g2, _ = _make_expansion_game('fuwamoco', 'vivi', seed=42)
        _advance_to_main(g2, first_player='A')
        fa = g2.player_a
        fa.first_turn = False
        fw2 = next(c for c in fa.deck + fa.hand if c.number == 'hBP08-059')
        if fw2 in fa.deck:
            fa.deck.remove(fw2)
        elif fw2 in fa.hand:
            fa.hand.remove(fw2)
        fw2.flipUp()
        fa.zones['Center'] = fw2
        mc = next(c for c in fa.deck + fa.hand if c.has_name('モココ・アビスガード'))
        if mc in fa.deck:
            fa.deck.remove(mc)
        elif mc in fa.hand:
            fa.hand.remove(mc)
        mc.flipUp()
        fa.zones['Collab'] = mc
        v2 = g2.observation_for('A')
        atks = [
            {'type': 'attack', 'source': 'Center', 'target': 'Center', 'art_index': 0},
            {'type': 'attack', 'source': 'Collab', 'target': 'Center', 'art_index': 0},
        ]
        e2 = DecisionSession(v2, atks).current_encoded
        self.assertAlmostEqual(float(e2.cand_ctxs[0][15]), -0.5, places=4)
        self.assertAlmostEqual(float(e2.cand_ctxs[1][15]), 1.0, places=4)

        # 4) Universal Collab-before-Bloom cue: 1st Lamy (hBP09-080, Collab Effect) on Back1 + 2nd Lamy (hBP09-083, no Collab) in hand
        g3, _ = _make_expansion_game('lamy', 'vivi', seed=42)
        _advance_to_main(g3, first_player='A')
        la = g3.player_a
        lamy1 = next(c for c in la.deck + la.hand if c.number == 'hBP09-080')
        if lamy1 in la.deck:
            la.deck.remove(lamy1)
        elif lamy1 in la.hand:
            la.hand.remove(lamy1)
        lamy1.flipUp()
        la.zones['Back1'] = lamy1
        lamy2 = _move_to_hand(la, 'hBP09-083')
        v3 = g3.observation_for('A')
        c_acts = [
            {'type': 'collab', 'zone': 'Back1'},
            {'type': 'bloom', 'card_id': lamy2.id, 'zone': 'Back1'},
            {'type': 'end_main'},
        ]
        e3 = DecisionSession(v3, c_acts).current_encoded
        # Collab Back1 gets ctx[13]=1.0 (preserves Collab Effect); Bloom Back1 gets ctx[14]=1.0 (discards Collab Effect)
        self.assertAlmostEqual(float(e3.cand_ctxs[0][13]), 1.0, places=4)
        self.assertAlmostEqual(float(e3.cand_ctxs[0][14]), 0.0, places=4)
        self.assertAlmostEqual(float(e3.cand_ctxs[1][13]), 0.0, places=4)
        self.assertAlmostEqual(float(e3.cand_ctxs[1][14]), 1.0, places=4)
        self.assertAlmostEqual(float(e3.cand_ctxs[2][13]), 0.0, places=4)
        self.assertAlmostEqual(float(e3.cand_ctxs[2][14]), 0.0, places=4)




if __name__ == '__main__':
    unittest.main()
