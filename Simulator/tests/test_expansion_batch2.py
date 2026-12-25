"""Exhaustive card-by-card unit tests and fuzz audits for Batch-2 decks (Lamy, Raden, Vivi, Mio)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[1]
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))

import engine.expansion_effects  # noqa: F401
from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.deck_validator import validate_and_prepare_deck
from engine.effect_registry import EFFECT_REGISTRY
from engine.game import Game, GamePhase, TurnPhase
from engine.player_side import PlayerSide
from rl_v2.card_encoder import D_CARD_STATIC
from rl_v2.encoding import D_CAND_CTX, D_ENTITY, NUM_ACTION_KINDS
from rl_v2.heuristic_bot import GenericHeuristicPolicy
from rl_v2.network import HolobotNetV2
from engine.validation import check_invariants, inventory

EXP_DIR = SIM_ROOT / 'data' / 'expansion'
UNITY_CARDS_DIR = SIM_ROOT.parent / 'Assets' / 'StreamingAssets' / 'Cards'


def _make_expansion_game(deck_a_slug: str, deck_b_slug: str, seed: int = 100) -> tuple[Game, CardCatalog]:
    cat = CardCatalog.load(EXP_DIR, effects_enabled=False)
    sides = {}
    for pid, slug in (('A', deck_a_slug), ('B', deck_b_slug)):
        doc = cat.load_deck(EXP_DIR / 'decks' / f'{slug}.json')
        oshi, main, cheers, valid, errs = validate_and_prepare_deck(doc, catalog=cat)
        assert valid, f'Invalid deck {slug}: {errs}'
        sides[pid] = PlayerSide(pid, doc['name'], oshi, main, cheers)
    game = Game(sides['A'], sides['B'], seed=seed, rules_mode='full')
    game.start()
    return game, cat


def _advance_to_main(game: Game, first_player: str = 'A', seed: int = 1) -> None:
    """Fast-forward setup through Turn 1 Draw & Cheer straight into MAIN phase."""
    while not game.game_over and not (game.phase == GamePhase.PLAYING and game.turn_phase == TurnPhase.MAIN):
        pid = game.current_player_id
        legal = game.legal_actions(pid)
        if legal[0]['type'] == 'choose_first':
            act = next(a for a in legal if a['first_player_id'] == first_player)
        elif legal[0]['type'] == 'voluntary_mulligan':
            act = next(a for a in legal if not a['redraw'])
        elif legal[0]['type'] == 'choose_penalty':
            act = {'type': 'choose_penalty', 'ordered_card_ids': legal[0]['candidate_card_ids'][:legal[0]['count']]}
        elif legal[0]['type'] == 'finish_back':
            act = legal[0]
        else:
            act = legal[0]
        game.apply_action(pid, act)


def _find_card_anywhere(side: PlayerSide, number: str):
    for container in (side.hand, side.deck, side.archive, side.holopower, side.cheer_deck):
        for c in container:
            if c.number == number:
                return container, c
    for z, m in side.zones.items():
        if m is not None and m.number == number:
            return z, m
    raise AssertionError(f'Card {number} not found on side {side.player_id}')


def _put_on_zone(side: PlayerSide, number: str, zone: str, rested: bool = False):
    """Move a card matching `number` onto `zone` cleanly (archiving any existing card there into deck)."""
    old = side.zones.get(zone)
    if old is not None:
        side.zones[zone] = None
        for a in list(old.attached):
            old.attached.remove(a)
            if a.cardType == 'Cheer':
                side.cheer_deck.append(a)
            else:
                side.deck.append(a)
        for u in list(old.onTopOf):
            old.onTopOf.remove(u)
            side.deck.append(u)
        old.onstage = False
        old.flipDown()
        side.deck.append(old)
    src, card = _find_card_anywhere(side, number)
    if isinstance(src, list):
        src.remove(card)
    else:
        side.zones[src] = None
    card.flipUp()
    card.onstage = True
    card.clear_damage()
    if rested:
        card.rest()
    else:
        card.unrest()
    side.zones[zone] = card
    return card


def _move_to_hand(side: PlayerSide, number: str):
    src, card = _find_card_anywhere(side, number)
    if isinstance(src, list):
        if src is not side.hand:
            src.remove(card)
            card.flipUp()
            side.hand.append(card)
    else:
        side.zones[src] = None
        card.onstage = False
        card.flipUp()
        side.hand.append(card)
    return card


def _move_to_archive(side: PlayerSide, number: str):
    src, card = _find_card_anywhere(side, number)
    if isinstance(src, list):
        if src is not side.archive:
            src.remove(card)
            side.archive_cards([card])
    else:
        side.zones[src] = None
        side.archive_cards([card])
    return card


def _attach_cheers(side: PlayerSide, zone: str, count: int):
    for _ in range(count):
        if side.cheer_deck:
            c = side.cheer_deck.pop(0)
            c.flipUp()
            side.zones[zone].attach(c)


class Batch2ExpansionDeckTests(unittest.TestCase):
    def test_all_six_expansion_decks_valid_and_all_effects_bound(self):
        cat = CardCatalog.load(EXP_DIR, effects_enabled=False)
        for slug in ('fuwamoco', 'irys', 'lamy', 'raden', 'vivi', 'mio'):
            doc = cat.load_deck(EXP_DIR / 'decks' / f'{slug}.json')
            oshi, main, cheers, valid, errs = validate_and_prepare_deck(doc, catalog=cat)
            self.assertTrue(valid, f'{slug} invalid: {errs}')
            self.assertEqual(len(main), 50)
            self.assertEqual(len(cheers), 20)
            for card in [oshi, *main, *cheers]:
                for eid in getattr(card, 'effect_ids', ()):
                    self.assertIn(eid, EFFECT_REGISTRY, f'Unbound effect {eid} on {card.number}')
        # Verify HolobotNet-v2 tensor shapes & param count stayed 100% invariant
        self.assertEqual(D_CARD_STATIC, 86)
        self.assertEqual(D_ENTITY, 128)
        self.assertEqual(D_CAND_CTX, 16)
        self.assertEqual(NUM_ACTION_KINDS, 36)
        self.assertEqual(HolobotNetV2().count_parameters(), 604_801)

    def test_lamy_oshi_stage_skill_dynamic_cost_and_no_life_down(self):
        game, _ = _make_expansion_game('lamy', 'raden', seed=101)
        _advance_to_main(game, first_player='A')
        side_a, side_b = game.player_a, game.player_b
        side_a.first_turn = False

        # 1. hBP09-007 Stage Skill (+20 normally, +50 with >=5 #ラミィのお酒 Supports in Archive)
        _put_on_zone(side_a, 'hBP09-083', 'Center')
        _put_on_zone(side_b, 'hBP10-046', 'Center')
        self.assertEqual(game.effects.compute_attack_modifier(game, side_a, 'Center', side_b, 'Center', 0), 20)
        # hBP09-083 Gift: with 0 #ラミィのお酒 in archive, needs Y + NN (3 cheers), cannot pay with 1 Yellow
        _attach_cheers(side_a, 'Center', 1)
        self.assertFalse(game.effects.can_pay_art(game, side_a, 'Center', 0))
        # Move 5 #ラミィのお酒 Supports (hBP09-095 x4 + hBP09-110 x1) to Archive
        for _ in range(4):
            _move_to_archive(side_a, 'hBP09-095')
        _move_to_archive(side_a, 'hBP09-110')
        self.assertEqual(game.effects.compute_attack_modifier(game, side_a, 'Center', side_b, 'Center', 0), 50)
        self.assertTrue(game.effects.can_pay_art(game, side_a, 'Center', 0))

        # 2. hBP04-043 Lamy Debut Art 1: 10 special damage Downs opp Back WITHOUT reducing opp Life
        _put_on_zone(side_a, 'hBP04-043', 'Center')
        _attach_cheers(side_a, 'Center', 1)
        b_back = _put_on_zone(side_b, 'hBP10-046', 'Back1')
        b_back.damage = b_back.hp - 10  # 10 HP remaining
        life_before = len(side_b.life)
        game.turn_phase = TurnPhase.PERFORMANCE
        game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        # Choose Back1 for the 10 special damage
        game.apply_action('A', {'type': 'effect_choice', 'step': 'swap', 'zone': 'Back1'})
        self.assertIsNone(side_b.zones['Back1'])  # Back1 was Downed
        self.assertEqual(len(side_b.life), life_before)  # Life was NOT reduced!
        self.assertIsNone(game.pending_choice)

    def test_lamy_yukiyozuki_and_totsumachi_q369(self):
        game, _ = _make_expansion_game('lamy', 'mio', seed=102)
        _advance_to_main(game, first_player='A')
        side_a, side_b = game.player_a, game.player_b
        side_a.first_turn = False

        # Totsumachi (Q369): opponent chooses which Back moves to Collab when own Life < opp Life
        side_a.life.pop(0)  # A life=4 < B life=5
        _put_on_zone(side_b, 'hBP02-024', 'Back1')
        _put_on_zone(side_b, 'hBP07-023', 'Back2')
        side_b.zones['Collab'] = None
        totsu = _move_to_hand(side_a, 'hBP03-088')
        game.apply_action('A', {'type': 'play_support', 'card_id': totsu.id})
        self.assertEqual(game.current_player_id, 'B')  # Q369: Opponent chooses!
        game.apply_action('B', {'type': 'effect_choice', 'step': 'green_target', 'zone': 'Back2'})
        self.assertEqual(side_b.zones['Collab'].number, 'hBP07-023')
        self.assertIsNone(side_b.zones['Back2'])

        # Yukiyozuki: attach to Lamy Center, attack, end_performance -> archives Yukiyozuki & draws 1
        lamy = _put_on_zone(side_a, 'hBP09-077', 'Center')
        _attach_cheers(side_a, 'Center', 1)
        yuki = _move_to_hand(side_a, 'hBP09-110')
        game.apply_action('A', {'type': 'attach_support', 'card_id': yuki.id, 'zone': 'Center'})
        game.apply_action('A', {'type': 'end_main'})
        game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        hand_before = len(side_a.hand)
        game.apply_action('A', {'type': 'end_performance'})
        self.assertEqual(len(side_a.hand), hand_before + 1)
        self.assertIn(yuki, side_a.archive)
        self.assertNotIn(yuki, lamy.attached)

    def test_raden_pre_game_oshi_q778_gift_hbp10_052_and_art_q794(self):
        game, _ = _make_expansion_game('raden', 'vivi', seed=103)
        _advance_to_main(game, first_player='A')
        side_a, side_b = game.player_a, game.player_b
        side_a.first_turn = False

        # 1. Pre-game Stage Skill placed 10 cards into Holo Power
        self.assertEqual(len(side_a.holopower), 10)

        # 2. Oshi Skill (Q778) + hBP10-052 Gift interaction:
        # Put a known card + hBP10-052 + another card on top of holopower (popped from end of list)
        _put_on_zone(side_a, 'hBP10-047', 'Collab')
        _, c_raden52 = _find_card_anywhere(side_a, 'hBP10-052')
        if c_raden52 in side_a.holopower:
            side_a.holopower.remove(c_raden52)
        else:
            for box in (side_a.deck, side_a.hand, side_a.archive):
                if c_raden52 in box:
                    box.remove(c_raden52)
                    break
        _, c_cult = _find_card_anywhere(side_a, 'hBP10-094')
        for box in (side_a.deck, side_a.hand, side_a.archive, side_a.holopower):
            if c_cult in box:
                box.remove(c_cult)
                break
        side_a.holopower.extend([c_raden52, c_cult])  # Top 3 popped will include both c_cult and c_raden52
        game.apply_action('A', {'type': 'oshi_skill'})
        legal = game.legal_actions('A')
        # Q778: ONLY the 3 cards archived by this activation are offered
        self.assertEqual(len(legal), 3)
        # Pick c_cult with Oshi Skill; hBP10-052 should ALSO bounce itself to hand via Gift!
        pick = next(a for a in legal if a['card_id'] == c_cult.id)
        game.apply_action('A', pick)
        self.assertIn(c_cult, side_a.hand)
        self.assertIn(c_raden52, side_a.hand)

        # 3. hBP10-052 Art 1 (Q794): 4 #文化 in Archive + 1 #文化 archived as the 3 HP cost -> hits 2 non-Debut for 100!
        _put_on_zone(side_a, 'hBP10-052', 'Center')
        _attach_cheers(side_a, 'Center', 4)
        for _ in range(3):
            _move_to_archive(side_a, 'hBP10-093')
        _move_to_archive(side_a, 'hBP10-094')
        # Put a 5th #文化 card on top of holopower
        c5 = _move_to_hand(side_a, 'hBP10-094')
        side_a.hand_to_power(c5)
        b_c = _put_on_zone(side_b, 'hBP09-070', 'Center')  # 2nd, HP 200
        b_b1 = _put_on_zone(side_b, 'hBP09-067', 'Back1')  # 1st, HP 130
        b_b2 = _put_on_zone(side_b, 'hBP09-064', 'Back2')  # Debut (ineligible!)
        game.turn_phase = TurnPhase.PERFORMANCE
        game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        # Confirm paying 3 HP
        game.apply_action('A', {'type': 'effect_choice', 'step': 'green_target', 'zone': 'Center'})
        # Both Center (100 special + 120 attack = 220 -> Down!) and Back1 (100 special) took damage; Back2 Debut untouched!
        self.assertIsNone(side_b.zones['Center'])
        self.assertEqual(b_b1.damage, 100)
        self.assertEqual(b_b2.damage, 0)

    def test_vivi_sp_oshi_cost_reduction_makeup_and_chicken_venue(self):
        game, _ = _make_expansion_game('vivi', 'lamy', seed=104)
        _advance_to_main(game, first_player='A')
        side_a, side_b = game.player_a, game.player_b
        side_a.first_turn = False

        # 1. hBP09-070 Vivi 2nd Center Gift (-2 Colorless when opp hand >= 7) & +100 Art at opp hand >= 10
        v2 = _put_on_zone(side_a, 'hBP09-070', 'Center')
        _attach_cheers(side_a, 'Center', 1)  # Only 1 Purple Cheer!
        while len(side_b.hand) > 6:
            side_b.deck.append(side_b.hand.pop())
        self.assertFalse(game.effects.can_pay_art(game, side_a, 'Center', 0))
        side_b.draw_card(1)  # Now opp hand == 7
        self.assertTrue(game.effects.can_pay_art(game, side_a, 'Center', 0))

        # 2. hBP09-006 SP Oshi: shuffles hand + Archive Holomem/Supports into deck, keeps Cheer in Archive, draws 7
        arch_cheer = side_a.cheer_deck.pop(0)
        side_a.archive_cards([arch_cheer])
        _move_to_archive(side_a, 'hBP09-064')
        for _ in range(3):
            side_a.holopower.append(side_a.deck.pop(0))
        game.apply_action('A', {'type': 'sp_oshi_skill'})
        self.assertEqual(len(side_a.hand), 7)
        self.assertEqual(len(side_b.hand), 7)
        self.assertEqual(side_a.archive, [arch_cheer])  # Cheer stayed in Archive!

        # 3. hBP09-109 Make-up Tool: +20 Arts + end_performance extra Bloom on #FLOW GLOW bloomed this turn
        makeup = _move_to_hand(side_a, 'hBP09-109')
        game.apply_action('A', {'type': 'attach_support', 'card_id': makeup.id, 'zone': 'Center'})
        self.assertEqual(game.effects.compute_attack_modifier(game, side_a, 'Center', side_b, 'Center', 0), 20)
        b_v1 = _put_on_zone(side_a, 'hBP09-066', 'Back1')
        b_v1.bloomed_this_turn = True
        v2_hand = _move_to_hand(side_a, 'hSD10-009')
        # 4. hBP10-095 Chicken Warming Venue: usable when downed_in_prev_turn
        game.effects.downed_in_prev_turn.add('A')
        _put_on_zone(side_a, 'hBP09-064', 'Collab')
        chicken = _move_to_hand(side_a, 'hBP10-095')
        game.apply_action('A', {'type': 'play_support', 'card_id': chicken.id})
        game.apply_action('A', {'type': 'end_main'})
        game.apply_action('A', {'type': 'end_performance'})
        # Make-up triggers at end_performance!
        legal = game.legal_actions('A')
        bloom_opt = next(a for a in legal if a.get('card_id') == v2_hand.id and a.get('zone') == 'Back1')
        game.apply_action('A', bloom_opt)
        self.assertEqual(side_a.zones['Back1'].number, 'hSD10-009')

        # Now end A's turn -> B's turn -> B enters Performance Step -> Chicken Venue moves A's Center to Back rested!
        game.apply_action('A', {'type': 'end_turn'})
        while game.turn_phase != TurnPhase.MAIN:
            game.apply_action('B', game.legal_actions('B')[0])
        side_b.first_turn = False
        game.apply_action('B', {'type': 'end_main'})
        self.assertIsNone(side_a.zones['Center'])
        moved_zone = next(z for z, m in side_a.zones.items() if m is v2)
        self.assertTrue(moved_zone.startswith('Back'))
        self.assertTrue(v2.rested)
        # End B's turn -> A's Reset Step -> v2 MUST remain rested!
        game.apply_action('B', {'type': 'end_performance'})
        game.apply_action('B', {'type': 'end_turn'})
        game.apply_action('A', {'type': 'reset_step'})
        self.assertTrue(v2.rested)

    def test_mio_sp_q583_hatotaurus_q615_shiori_q561_and_q241(self):
        game, _ = _make_expansion_game('mio', 'lamy', seed=105)
        _advance_to_main(game, first_player='A')
        side_a, side_b = game.player_a, game.player_b
        side_a.first_turn = False

        # 1. hBP07-003 SP Oshi (Q583): mandatory take 3, rest to TOP, heal 50 on all own holomem
        mio_c = _put_on_zone(side_a, 'hBP09-035', 'Center')
        mio_c.damage = 70
        for _ in range(2):
            side_a.holopower.append(side_a.deck.pop(0))
        top6 = list(side_a.deck[:6])
        hand_before = len(side_a.hand)
        game.apply_action('A', {'type': 'sp_oshi_skill'})
        for i in range(3):
            opts = game.legal_actions('A')
            self.assertFalse(any(a.get('card_id') is None for a in opts))  # Q583: cannot skip!
            game.apply_action('A', opts[0])
        # Order remaining 3 cards back to TOP of deck
        order_opt = game.legal_actions('A')[0]
        rev_ids = list(reversed([c['card_id'] for c in order_opt['looked']]))
        game.apply_action('A', {'type': 'effect_choice', 'step': 'look_and_order', 'take': [], 'bottom': rev_ids})
        self.assertEqual(len(side_a.hand), hand_before + 3)
        self.assertEqual([c.id for c in side_a.deck[:3]], rev_ids)
        self.assertEqual(mio_c.damage, 20)  # Healed 50 HP!

        # 2. hBP07-106 Hatotaurus (Q615): Mio with 10 HP left Collabs, bounces Hatotaurus -> recovers Holomem -> THEN Downs!
        mio_b = _put_on_zone(side_a, 'hBP02-024', 'Back1')  # HP 90
        hato = _move_to_hand(side_a, 'hBP07-106')
        game.apply_action('A', {'type': 'attach_support', 'card_id': hato.id, 'zone': 'Back1'})
        self.assertEqual(mio_b.hp + mio_b.extra_hp, 110)
        mio_b.damage = 100  # 10 HP left!
        arch_holo = _move_to_archive(side_a, 'hBP07-023')
        game.apply_action('A', {'type': 'collab', 'zone': 'Back1'})
        # Confirm bouncing Hatotaurus to top of deck
        game.apply_action('A', {'type': 'effect_choice', 'step': 'green_target', 'zone': 'Collab'})
        self.assertIs(side_a.deck[0], hato)
        # Q615: recover Holomem from Archive FIRST
        pick = next(a for a in game.legal_actions('A') if a['card_id'] == arch_holo.id)
        game.apply_action('A', pick)
        self.assertIn(arch_holo, side_a.hand)
        # THEN Check Timing Downed Mio!
        self.assertIsNone(side_a.zones['Collab'])
        self.assertEqual(game.pending_choice['kind'], 'attach_life')
        game.apply_action('A', {'type': 'attach_life', 'zone': 'Center'})

        # 3. hSD12-004 Shiori Art 1 (Q561): can target opposing Back Holomem; Art 2 cannot!
        _put_on_zone(side_a, 'hSD12-004', 'Center')
        _attach_cheers(side_a, 'Center', 1)
        _put_on_zone(side_b, 'hBP09-077', 'Back1')
        game.turn_phase = TurnPhase.PERFORMANCE
        legal_atk = game.legal_actions('A')
        self.assertTrue(any(a.get('art_index') == 0 and a.get('target') == 'Back1' for a in legal_atk))
        self.assertFalse(any(a.get('art_index') == 1 and a.get('target') == 'Back1' for a in legal_atk))

    def test_fuzz_all_four_new_decks_with_strict_invariants(self):
        matchups = [
            ('lamy', 'raden', 701),
            ('raden', 'vivi', 702),
            ('vivi', 'mio', 703),
            ('mio', 'lamy', 704),
            ('lamy', 'fuwamoco', 705),
            ('raden', 'irys', 706),
            ('vivi', 'vivi', 707),
            ('mio', 'mio', 708),
        ]
        cat = CardCatalog.load(EXP_DIR, effects_enabled=False)
        bot = GenericHeuristicPolicy(cat)
        for d_a, d_b, seed in matchups:
            game, _ = _make_expansion_game(d_a, d_b, seed=seed)
            orig = inventory(game)
            steps = 0
            while not game.game_over and steps < 2500:
                pid = game.current_player_id
                legal = game.legal_actions(pid)
                self.assertTrue(legal, f'{d_a} vs {d_b} seed {seed}: empty legal_actions')
                view = game.observation_for(pid)
                act, _ = bot.choose(view, legal)
                game.apply_action(pid, act)
                steps += 1
            self.assertTrue(game.game_over, f'{d_a} vs {d_b} seed {seed}: did not finish within 2500 steps')
            self.assertEqual(inventory(game), orig, f'{d_a} vs {d_b} seed {seed}: card inventory mismatch!')

    def test_desktop_bridge_all_eight_decks_and_ppo_v2(self):
        py = sys.executable
        payload = '\n'.join([
            json.dumps({
                'cmd': 'start',
                'paced': True,
                'human': 'A',
                'humanDeck': 'lamy',
                'botDeck': 'raden',
                'policy': 'ppo_v2',
                'seed': 77,
            }),
            json.dumps({'cmd': 'tick', 'version': 0}),
            json.dumps({
                'cmd': 'start',
                'paced': True,
                'human': 'A',
                'humanDeck': 'vivi',
                'botDeck': 'mio',
                'policy': 'ppo_v2',
                'seed': 88,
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
            timeout=30,
            check=True,
        )
        lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 4)
        snap1 = json.loads(lines[0])
        self.assertNotIn('error', snap1)
        self.assertEqual(
            [d['slug'] for d in snap1['decks']],
            ['fuwamoco', 'irys', 'lamy', 'mio', 'raden', 'vivi'],
        )
        for d in snap1['decks']:
            self.assertEqual(sum(r['quantity'] for r in d['main']), 50)
            self.assertEqual(sum(r['quantity'] for r in d['cheer']), 20)
        self.assertEqual(snap1['human']['oshi'], 'hBP09-007')
        self.assertEqual(snap1['bot']['oshi'], 'hBP10-004')
        snap3 = json.loads(lines[2])
        self.assertEqual(snap3['human']['oshi'], 'hBP09-006')
        self.assertEqual(snap3['bot']['oshi'], 'hBP07-003')

    def test_cross_player_card_id_collision_does_not_inflate_raden_hp(self):
        """Regression test: identical runtime card.id on both sides must never stack _managed_extra_hp."""
        game, _ = _make_expansion_game('raden', 'fuwamoco', seed=909)
        _advance_to_main(game, first_player='A')
        side_a, side_b = game.player_a, game.player_b
        side_a.first_turn = False
        # Place 3 #Culture supports in Player A's archive so hBP10-049 Gift (+30 HP) is active
        for _ in range(3):
            _move_to_archive(side_a, 'hBP10-094')
        raden_1st = _put_on_zone(side_a, 'hBP10-049', 'Back1')  # printed HP 160
        # Force Player B to have a stage member with the EXACT same runtime card.id!
        opp_holo = next(c for c in side_b.deck if c.cardType == 'Holomem')
        opp_member = _put_on_zone(side_b, opp_holo.number, 'Center')
        opp_member.id = raden_1st.id
        # Call sync_stage_hp repeatedly (simulating many actions / turns)
        for _ in range(12):
            game.effects.sync_stage_hp(game)
        self.assertEqual(raden_1st.extra_hp, 30)
        self.assertEqual(raden_1st.hp + raden_1st.extra_hp, 190)
        self.assertEqual(opp_member.extra_hp, 0)
        # Bloom 2nd Raden (hBP10-052, printed HP 220) onto hBP10-049 -> +30 Gift must cleanly vanish!
        raden_2nd = _move_to_hand(side_a, 'hBP10-052')
        raden_1st.bloomed_this_turn = False
        game.apply_action('A', {'type': 'bloom', 'card_id': raden_2nd.id, 'zone': 'Back1'})
        self.assertEqual(raden_2nd.extra_hp, 0)
        self.assertEqual(raden_2nd.hp + raden_2nd.extra_hp, 220)

    def test_public_reveal_events_and_private_holopower_pick(self):
        """Promise & We are ReGLOSS emit public reveal board events; hBP10-018 HoloPower pick stays private."""
        import desktop_bridge as db

        # 1. We are ReGLOSS (hBP08-101) -> public revealed_to_hand + desktop_bridge 'reveal' event
        m = db.Match(77, {}, paced=True, human='A', policy='heuristic', human_deck='raden', bot_deck='vivi')
        g, _ = _make_expansion_game('raden', 'vivi', seed=77)
        _advance_to_main(g, first_player='A')
        g.player_a.first_turn = False
        m.game = g
        for z in list(g.players['A'].zones):
            g.players['A'].zones[z] = None
        _put_on_zone(g.players['A'], 'hBP10-046', 'Center')
        regloss = _move_to_hand(g.players['A'], 'hBP08-101')
        m.board_events = []
        m.apply_table_action('A', {'type': 'play_support', 'card_id': regloss.id})
        pick_opt = next(a for a in g.legal_actions('A') if a.get('card_id') is not None)
        m.board_events = []
        m.apply_table_action('A', pick_opt)
        self.assertTrue(any(ev['kind'] == 'reveal' and ev['number'] == pick_opt['card_number'] for ev in m.board_events))

        # 2. hBP10-018 IRyS 2nd Collab -> text does NOT say 公開, so must NOT emit revealed_to_hand!
        g2, _ = _make_expansion_game('irys', 'fuwamoco', seed=55)
        _advance_to_main(g2, first_player='A')
        sa = g2.player_a
        _put_on_zone(sa, 'hBP10-018', 'Back1')
        start_ev = len(g2.public_events)
        g2.apply_action('A', {'type': 'collab', 'zone': 'Back1'})
        for _ in range(2):
            opts = g2.legal_actions('A')
            g2.apply_action('A', opts[0])
        new_evs = g2.public_events[start_ev:]
        self.assertFalse(any(e['type'] == 'revealed_to_hand' for e in new_evs))
        self.assertEqual(sum(1 for e in new_evs if e['type'] == 'holopower_to_hand'), 2)

    def test_vivi_cheering_hololis_two_moves_and_buzz_skip_preserves_once_per_turn(self):
        """hBP09-093 batch_reattach must allow 2nd Cheer move; skipping hBP10-068 Bloom must not burn its 1/turn limit."""
        import desktop_bridge as db

        # 1. hBP09-093 Cheering Hololis: Move 1 via batch_reattach must keep Move 2 open (not auto-skip!)
        m = db.Match(77, {}, paced=True, human='A', policy='heuristic', human_deck='vivi', bot_deck='lamy')
        g, _ = _make_expansion_game('vivi', 'lamy', seed=77)
        _advance_to_main(g, first_player='A')
        g.player_a.first_turn = False
        m.game = g
        sa = g.player_a
        _put_on_zone(sa, 'hBP09-064', 'Center')
        _put_on_zone(sa, 'hBP09-065', 'Back1')
        _attach_cheers(sa, 'Center', 2)
        hololis = _move_to_hand(sa, 'hBP09-093')
        m.apply_table_action('A', {'type': 'play_support', 'card_id': hololis.id})
        snap1 = m.snapshot()
        self.assertIsNotNone(snap1['cheerTransfer'])
        self.assertFalse(snap1['cheerTransfer']['canSkip'])  # Q737: Move 1 mandatory
        ch_num = snap1['cheerTransfer']['sources'][0]['cheerNumber']
        snap2 = m.batch_reattach(snap1['version'], 'Back1', [{'source': 'Center', 'cheerNumber': ch_num, 'count': 1}])
        # Move 2 MUST still be open (optional) so player can move a 2nd Cheer!
        self.assertIsNotNone(snap2['cheerTransfer'])
        self.assertTrue(snap2['cheerTransfer']['canSkip'])
        snap3 = m.batch_reattach(snap2['version'], 'Back1', [{'source': 'Center', 'cheerNumber': ch_num, 'count': 1}])
        self.assertIsNone(snap3['cheerTransfer'])
        self.assertEqual(sum(1 for c in sa.zones['Back1'].attached if c.cardType == 'Cheer'), 2)

        # 2. hBP10-068 Buzz Vivi Bloom: skipping 1st copy must allow activating 2nd copy in same turn
        g2, _ = _make_expansion_game('vivi', 'lamy', seed=88)
        _advance_to_main(g2, first_player='A')
        sa2 = g2.player_a
        sa2.first_turn = False
        _put_on_zone(sa2, 'hBP09-064', 'Center')
        _put_on_zone(sa2, 'hBP09-065', 'Back1')
        _move_to_archive(sa2, 'hSD10-007')
        buzz1 = _move_to_hand(sa2, 'hBP10-068')
        g2.apply_action('A', {'type': 'bloom', 'card_id': buzz1.id, 'zone': 'Center'})
        skip_opt = next(a for a in g2.legal_actions('A') if a.get('card_id') is None)
        g2.apply_action('A', skip_opt)
        self.assertNotIn('お金取るで？', g2.effects.used_skill_names_this_turn)
        buzz2 = _move_to_hand(sa2, 'hBP10-068')
        g2.apply_action('A', {'type': 'bloom', 'card_id': buzz2.id, 'zone': 'Back1'})
        pick_opt = next(a for a in g2.legal_actions('A') if a.get('card_id') is not None)
        g2.apply_action('A', pick_opt)
        self.assertIn('お金取るで？', g2.effects.used_skill_names_this_turn)

    def test_mio_fortune_telling_reveals_top3_and_enters_top_order_directly(self):
        """hBP07-098 emits public reveal events for top 3 and jumps straight to TOP-of-deck ordering in desktop_bridge."""
        import desktop_bridge as db

        m = db.Match(77, {}, paced=True, human='A', policy='heuristic', human_deck='mio', bot_deck='irys')
        g, _ = _make_expansion_game('mio', 'irys', seed=77)
        _advance_to_main(g, first_player='A')
        g.player_a.first_turn = False
        m.game = g
        sa = g.player_a
        fortune = _move_to_hand(sa, 'hBP07-098')
        top3_nums = [c.number for c in sa.deck[:3]]
        m.board_events = []
        m.apply_table_action('A', {'type': 'play_support', 'card_id': fortune.id})
        rev_nums = [ev['number'] for ev in m.board_events if ev['kind'] == 'reveal']
        self.assertEqual(rev_nums, top3_nums)
        # Opening look_and_order draft must jump straight to TOP ordering (no empty "Finish choosing cards for hand" step!)
        snap = m.snapshot()
        snap2 = m.choose(snap['version'], 0)
        self.assertEqual(snap2['picker'], 'bottom')
        self.assertIn('TOP', snap2['prompt'])
        self.assertTrue(any('Confirm TOP order' in o['label'] or 'Keep remaining order' in o['label'] for o in snap2['options']))

    def test_guyrys_on_down_from_art_special_damage_preserves_main_attack(self):
        """Rules 12.3.4.5 & 10.1.1: Pre-damage special damage triggering GuyRyS must not drop main Art damage."""
        game, _ = _make_expansion_game('raden', 'irys', seed=42)
        _advance_to_main(game, first_player='A')
        sa, sb = game.player_a, game.player_b
        sa.first_turn = False
        # Put 3 #Culture Supports in Archive + hBP10-049 Raden 1st in Center with 2 Green Cheer
        for _ in range(3):
            _move_to_archive(sa, 'hBP10-094')
        raden1 = _move_to_hand(sa, 'hBP10-049')
        sa.bloom_member(raden1, 'Center', allow_instant=True)
        for _ in range(2):
            sa.send_cheer(sa.cheer_deck, sa.cheer_deck[0], 'Center')
        # Put opposing Back1 IRyS equipped with GuyRyS (hBP08-106) and 1 Cheer, at lethal range for 30 special dmg
        irys_back = _move_to_hand(sb, 'hBP01-028')
        sb.deploy_member(irys_back, 'Back1')
        guyrys = _move_to_hand(sb, 'hBP08-106')
        sb.attach_support(guyrys, 'Back1')
        sb.send_cheer(sb.cheer_deck, sb.cheer_deck[0], 'Back1')
        irys_back.damage = irys_back.hp - 20
        opp_center = sb.zones['Center']
        opp_center.damage = 0

        game.apply_action('A', {'type': 'end_main'})
        game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        # Choose Back1 IRyS for Raden 1st's 30 special damage
        ping_back1 = next(a for a in game.legal_actions('A') if a.get('zone') == 'Back1')
        game.apply_action('A', ping_back1)

        # Center MUST have taken the 40 main Art damage AND GuyRyS must now be prompting Player B!
        self.assertEqual(opp_center.damage, 40)
        self.assertEqual(game.current_player_id, 'B')
        self.assertEqual(game.pending_choice.get('effect_id'), 'hBP08-106.ability.1')
        # Player B resolves GuyRyS -> Back1 is Downed -> Life attach prompt
        game.apply_action('B', game.legal_actions('B')[0])
        self.assertIsNone(sb.zones['Back1'])
        self.assertEqual(game.pending_choice.get('kind'), 'attach_life')

    def test_irys_030_bloom_respects_rules_10_10_2_and_10_10_3(self):
        """Rules 10.10.2 & 10.10.3: hBP01-030 buffs already-on-stage #Promise moving into Center/Collab, not newly deployed."""
        game, _ = _make_expansion_game('irys', 'fuwamoco', seed=101)
        _advance_to_main(game, first_player='A')
        sa, sb = game.player_a, game.player_b
        sa.first_turn = False
        # Stage an existing #Promise holomem on Back1 BEFORE hBP01-030 resolves
        existing_back = _move_to_hand(sa, 'hBP01-028')
        sa.deploy_member(existing_back, 'Back1')
        # Bloom Center into hBP01-030 (IRyS 1st: #Promise Center & Collab get +30 Arts this turn)
        irys_030 = _move_to_hand(sa, 'hBP01-030')
        game.apply_action('A', {'type': 'bloom', 'card_id': irys_030.id, 'zone': 'Center'})

        # Center (#Promise, already on stage) gets +30
        self.assertEqual(game.effects.effective_bonus_for(sa, 'Center'), 30)
        # Existing Back1 gets 0 while in Back, then +30 once it moves Stage->Stage to Collab!
        self.assertEqual(game.effects.effective_bonus_for(sa, 'Back1'), 0)
        game.apply_action('A', {'type': 'collab', 'zone': 'Back1'})
        self.assertEqual(game.effects.effective_bonus_for(sa, 'Collab'), 30)

        # Deploy a brand-new #Promise from Hand AFTER hBP01-030 -> Baton Pass into Center -> MUST get +0 (10.10.2)!
        new_debut = _move_to_hand(sa, 'hBP01-028')
        game.apply_action('A', {'type': 'deploy', 'card_id': new_debut.id, 'zone': 'Back2'})
        sa.send_cheer(sa.cheer_deck, sa.cheer_deck[0], 'Center')
        sa.send_cheer(sa.cheer_deck, sa.cheer_deck[0], 'Center')
        bp = next(a for a in game.legal_actions('A') if a['type'] == 'baton_pass' and a['zone'] == 'Back2')
        game.apply_action('A', {'type': 'baton_pass', 'zone': 'Back2', 'cheer_ids': bp['candidate_cheer_ids'][:bp['cost']]})
        self.assertEqual(game.effects.effective_bonus_for(sa, 'Center'), 0)
        # Old Center moved to Back2 no longer sits in Center/Collab -> +0 (10.10.3)
        self.assertEqual(game.effects.effective_bonus_for(sa, 'Back2'), 0)

    def test_mio_035_bloom_emits_hand_to_deck_top_and_bridge_ux_features(self):
        """Verify Mio 035 event, look_power full Holo Power inspection, Art CheerTransfer subtitle, and clean logs."""
        import desktop_bridge as db

        # 1) Mio 2nd Bloom emits hand_to_deck_top with count=2
        g_mio, _ = _make_expansion_game('mio', 'irys', seed=55)
        _advance_to_main(g_mio, first_player='A')
        sa = g_mio.player_a
        sa.first_turn = False
        mio1 = _move_to_hand(sa, 'hBP07-027')
        sa.bloom_member(mio1, 'Center', allow_instant=True)
        mio1.bloomed_this_turn = False
        mio2 = _move_to_hand(sa, 'hBP09-035')
        g_mio.apply_action('A', {'type': 'bloom', 'card_id': mio2.id, 'zone': 'Center'})
        g_mio.apply_action('A', g_mio.legal_actions('A')[0])
        g_mio.apply_action('A', g_mio.legal_actions('A')[0])
        top_ev = next((e for e in reversed(g_mio.public_events) if e['type'] == 'hand_to_deck_top'), None)
        self.assertIsNotNone(top_ev)
        self.assertEqual(top_ev['count'], 2)
        self.assertIn('placed 2 cards from hand on top of Deck', db.event_line(top_ev, {}))

        # 2) Raden hBP10-047.collab look_power prompt & full Holo Power inspected list
        m_rad = db.Match(66, {'hBP10-047': 'Juufuutei Raden'}, paced=True, human='A', policy='heuristic',
                         human_deck='raden', bot_deck='lamy')
        g_rad, _ = _make_expansion_game('raden', 'lamy', seed=66)
        _advance_to_main(g_rad, first_player='A')
        m_rad.game = g_rad
        rad_047 = _move_to_hand(g_rad.player_a, 'hBP10-047')
        g_rad.player_a.deploy_member(rad_047, 'Back1')
        g_rad.apply_action('A', {'type': 'collab', 'zone': 'Back1'})
        snap = m_rad.snapshot()
        self.assertEqual(snap['picker'], 'look_power')
        self.assertNotIn('Resolve Look power', snap['effectBannerText'])
        self.assertIn('#Culture', snap['effectBannerText'])
        self.assertEqual(len(snap['inspected']), len(g_rad.player_a.holopower))

        # 3) Mococo 2nd Art CheerTransfer subtitle shows locked damage context
        m_fw = db.Match(42, {'hBP08-039': 'Mococo Abyssgard', 'hBP08-059': 'Fuwawa Abyssgard'},
                        paced=True, human='A', policy='heuristic', human_deck='fuwamoco', bot_deck='irys')
        g_fw, _ = _make_expansion_game('fuwamoco', 'irys', seed=42)
        _advance_to_main(g_fw, first_player='A')
        m_fw.game = g_fw
        g_fw.player_a.first_turn = False
        moco2 = _move_to_hand(g_fw.player_a, 'hBP08-039')
        g_fw.player_a.bloom_member(moco2, 'Center', allow_instant=True)
        fuwa = _move_to_hand(g_fw.player_a, 'hBP08-055')
        g_fw.player_a.deploy_member(fuwa, 'Back1')
        for _ in range(3):
            g_fw.player_a.send_cheer(g_fw.player_a.cheer_deck, g_fw.player_a.cheer_deck[0], 'Center')
        g_fw.apply_action('A', {'type': 'end_main'})
        g_fw.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        ct_snap = m_fw.snapshot()
        self.assertIsNotNone(ct_snap['cheerTransfer'])
        self.assertIn('Attacking Opponent Center', ct_snap['cheerTransfer']['subtitle'])
        self.assertIn('Cheer bonus already locked in', ct_snap['cheerTransfer']['subtitle'])

        # 4) Mulligan penalty with count=0 is suppressed in public_lines
        lines = m_fw.public_lines([{'type': 'mulligan_penalty', 'player_id': 'A', 'count': 0}])
        self.assertEqual(lines, [])

        # 5) hBP08-012.bloom exposes distinct Cheer card numbers when White & Purple Cheer sit on the same IRyS
        m_ir = db.Match(42, {'hBP08-012': 'IRyS', 'hY01-001': 'White Cheer', 'hY05-001': 'Purple Cheer'},
                        paced=True, human='A', policy='heuristic', human_deck='irys', bot_deck='fuwamoco')
        g_ir, _ = _make_expansion_game('irys', 'fuwamoco', seed=42)
        _advance_to_main(g_ir, first_player='A')
        g_ir.player_a.first_turn = False
        m_ir.game = g_ir
        w_ch = next(c for c in g_ir.player_a.cheer_deck if c.cheer_color == 'White')
        p_ch = next(c for c in g_ir.player_a.cheer_deck if c.cheer_color == 'Purple')
        g_ir.player_a.send_cheer(g_ir.player_a.cheer_deck, w_ch, 'Center')
        g_ir.player_a.send_cheer(g_ir.player_a.cheer_deck, p_ch, 'Center')
        irys_012 = _move_to_hand(g_ir.player_a, 'hBP08-012')
        g_ir.apply_action('A', {'type': 'bloom', 'card_id': irys_012.id, 'zone': 'Center'})
        ir_snap = m_ir.snapshot()
        center_nums = {o['number'] for o in ir_snap['options'] if o.get('cards') == ['own/Center']}
        self.assertEqual(center_nums, {w_ch.number, p_ch.number})

        # 6) hBP09-095 banner counts Cheers to You copies (not #Lamy's Sake)
        m_lm = db.Match(77, {'hBP09-095': 'Cheers to You'}, paced=True, human='A', policy='heuristic',
                        human_deck='lamy', bot_deck='vivi')
        g_lm, _ = _make_expansion_game('lamy', 'vivi', seed=77)
        _advance_to_main(g_lm, first_player='A')
        m_lm.game = g_lm
        _move_to_archive(g_lm.player_a, 'hBP09-095')
        _move_to_archive(g_lm.player_a, 'hBP09-095')
        kanpai = _move_to_hand(g_lm.player_a, 'hBP09-095')
        g_lm.apply_action('A', {'type': 'play_support', 'card_id': kanpai.id})
        lm_snap = m_lm.snapshot()
        self.assertIn('40 special damage', lm_snap['effectBannerText'])
        self.assertIn('2/2 Cheers to You', lm_snap['effectBannerText'])

    def test_irys_oshi_skill_applies_50_not_70_with_purple_cheer_and_logs_breakdown(self):
        """hBP08-001.oshi grants +50 instead of +20 (never +70) when Purple Cheer is attached, and logs exact math."""
        import desktop_bridge as db

        g, _ = _make_expansion_game('irys', 'lamy', seed=42)
        _advance_to_main(g, first_player='A')
        sa = g.player_a
        sa.first_turn = False
        for _ in range(2):
            sa.holopower.append(sa.deck.pop(0))
        irys11 = _move_to_hand(sa, 'hBP08-011')
        sa.bloom_member(irys11, 'Center', allow_instant=True)
        p_ch = next(c for c in sa.cheer_deck if c.cheer_color == 'Purple')
        sa.send_cheer(sa.cheer_deck, p_ch, 'Center')
        g.apply_action('A', {'type': 'oshi_skill'})
        pick_c = next(a for a in g.legal_actions('A') if a.get('zone') == 'Center')
        g.apply_action('A', pick_c)
        self.assertEqual(g.effects.effective_bonus_for(sa, 'Center'), 50)

        g.apply_action('A', {'type': 'end_main'})
        g.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        atk_ev = next(e for e in reversed(g.public_events) if e['type'] == 'attack')
        bonus_ev = next(e for e in reversed(g.public_events) if e['type'] == 'arts_bonus')
        self.assertEqual(atk_ev['damage'], 80)
        self.assertEqual(atk_ev['base_damage'], 30)
        self.assertEqual(atk_ev['bonus'], 50)
        nm = {'hBP08-001': 'IRyS', 'hBP08-011': 'IRyS'}
        dm = {'A': 'IRyS', 'B': 'Lamy'}
        self.assertIn('+50 Arts via IRyS (Oshi Skill)', db.event_line(bonus_ev, nm, dm))
        self.assertIn('80 dmg (30 base +50 mod)', db.event_line(atk_ev, nm, dm))


if __name__ == '__main__':
    unittest.main()
