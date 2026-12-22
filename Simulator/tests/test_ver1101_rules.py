"""Regression tests for hOCG Comprehensive Rules ver. 1.10.1 & Official Rule Book ver. 1.04 fixes,
plus PC2 HolobotNet-v2 tensor-shape and feature invariance verification.
"""
from __future__ import annotations

from copy import deepcopy
import unittest

from engine.card import Card
from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.deck_validator import validate_and_prepare_deck
from engine.effect_registry import (
    EFFECT_REGISTRY,
    MECHANIC_TAGS,
    TRIGGER_KINDS,
    register_effect,
)
from engine.enums import BloomCode, TurnPhase
from engine.game import Game
from engine.player_side import PlayerSide
from engine.validation import check_invariants, inventory
from rl_v2.card_encoder import D_CARD_STATIC, get_card_feature_db
from rl_v2.deck_importer import synthesize_catalog_entry
from rl_v2.encoding import D_CAND_CTX, D_ENTITY, D_SLOT_CTX, NUM_ACTION_KINDS
from rl_v2.network import HolobotNetV2
from tests.test_start01_effects import EffectsTests


class Ver1101RuleFixesTests(unittest.TestCase):
    def setUp(self):
        self._added_ids: list[str] = []
        self.fx = EffectsTests()
        self.game = self.fx.board('A')
        self.orig = inventory(self.game)

    def tearDown(self):
        for eid in self._added_ids:
            EFFECT_REGISTRY.pop(eid, None)

    def _reg(self, eid: str, trigger: str, tags=(), **kw):
        self._added_ids.append(eid)
        return register_effect(eid, trigger, tags, **kw)

    def test_hp_buff_loss_triggers_check_timing_down(self):
        """Rules 4.4.5.3 / 11.1.2 / 11.3.1: Losing an HP buff when damage >= new HP must Down the Holomem."""
        aura_eid = 'hBP10-801.gift'
        self._reg(
            aura_eid, 'gift', ('hp_buff',),
            active_zones=('Back',),
            hp_mod=lambda g, zone, host, src: 40 if zone == 'Center' else 0,
        )
        aura_back = self.fx.stage(3, 'Back1')
        aura_back.effect_ids = [aura_eid]
        center = self.fx.s.zones['Center']
        center.hp = 100
        self.game.effects.sync_stage_hp(self.game)
        self.assertEqual(center.extra_hp, 40)

        # Put 110 damage on Center (alive at 110 / 140 while aura_back is on Back1)
        center.add_damage(110)
        self.game.effects.sync_stage_hp(self.game)
        self.assertIs(self.fx.s.zones['Center'], center)

        # Enemy snipes aura_back -> aura is lost -> Center drops to 100 HP with 110 dmg -> cascade Down!
        aura_back.hp = 50
        self.fx.stage(4, 'Back2')  # Keep 1 Holomem so Stage doesn't collapse
        orig = inventory(self.game)
        self.game.effects.deal_effect_damage(self.game, self.fx.s, 'Back1', 50)

        self.assertIsNone(self.fx.s.zones['Back1'])
        self.assertIsNone(self.fx.s.zones['Center'])
        self.assertIn(aura_back, self.fx.s.archive)
        self.assertIn(center, self.fx.s.archive)
        # Both Downs queue Life damage (2 total) for A
        self.assertIsNotNone(self.game.pending_choice)
        self.assertEqual(self.game.pending_choice['kind'], 'attach_life')
        self.assertEqual(self.game.pending_choice['player_id'], 'A')
        self.assertEqual(self.game.pending_choice['remaining'], 2)
        check_invariants(self.game, orig)

    def test_simultaneous_self_recoil_downs_resolve_turn_player_first_and_both_take_life(self):
        """Rules 11.1.2 / 11.3.2 / 11.5.1.1: Both players take Life damage, Turn Player ('A') first."""
        recoil_eid = 'hBP10-802.bloom'

        def mutual_blast(eff, g):
            # Opponent damaged first in code, self-recoil second; Rule 11.5.1.1 still resolves Turn Player ('A') FIRST!
            eff.deal_effect_damage(g, g.passive_player, 'Back1', 100)
            eff.deal_effect_damage(g, g.active_player, 'Back2', 100)
            eff.finish(g)

        self._reg(recoil_eid, 'bloom', ('bench_damage',), resolve=mutual_blast)
        self.fx.stage(3, 'Back1')
        self.fx.stage(4, 'Back2').hp = 80
        self.fx.stage(8, 'Back1', self.fx.opp).hp = 80
        bloom_card = self.fx.take(5)
        bloom_card.effect_ids = [recoil_eid]
        self.fx.s.hand.append(bloom_card)
        self.fx.s.first_turn = False
        orig = inventory(self.game)
        life_a_before = len(self.fx.s.life)
        life_b_before = len(self.fx.opp.life)

        self.game.apply_action('A', {'type': 'bloom', 'card_id': bloom_card.id, 'zone': 'Back1'})

        # Turn player 'A' must resolve attach_life FIRST (Rule 11.5.1.1)
        self.assertEqual(self.game.current_player_id, 'A')
        self.assertEqual(self.game.pending_choice['kind'], 'attach_life')
        self.assertEqual(self.game.pending_choice['player_id'], 'A')
        self.game.apply_action('A', {'type': 'attach_life', 'zone': 'Center'})
        self.assertEqual(len(self.fx.s.life), life_a_before - 1)

        # Immediately after 'A' finishes, 'B' MUST receive their deferred attach_life (not stranded!)
        self.assertEqual(self.game.current_player_id, 'B')
        self.assertEqual(self.game.pending_choice['kind'], 'attach_life')
        self.assertEqual(self.game.pending_choice['player_id'], 'B')
        self.game.apply_action('B', {'type': 'attach_life', 'zone': 'Center'})
        self.assertEqual(len(self.fx.opp.life), life_b_before - 1)

        self.assertIsNone(self.game.pending_choice)
        self.assertEqual(self.game.current_player_id, 'A')
        check_invariants(self.game, orig)

    def test_effect_damage_respects_damage_taken_mod_and_shields(self):
        """Official Rule Book ver. 1.04 p.36: Special/effect damage is reduced by damage reduction effects."""
        shield_eid = 'hBP10-803.gift'
        self._reg(
            shield_eid, 'gift', ('dmg_shield',),
            damage_taken_mod=lambda g, a_s, src, d_s, dst, idx, host: -20 if dst == 'Center' else 0,
        )
        enemy_back = self.fx.stage(8, 'Back1', self.fx.opp)
        enemy_back.effect_ids = [shield_eid]
        self.game.effects.add_shield('B', 10)
        enemy_center = self.fx.opp.zones['Center']
        enemy_center.hp = 150

        self.game.effects.deal_effect_damage(self.game, self.fx.opp, 'Center', 50)
        self.assertEqual(enemy_center.damage, 20)  # 50 - 10 shield - 20 Gift reduction

    def test_deck_validator_respects_unlimited_copy_limit_and_10_life_oshi(self):
        """Rules 2.11.2.1 / 6.1.5 + hBP10 10-Life Oshi: copy_limit=50 passes validation & 10 Life sets up cleanly."""
        s01_cat = CardCatalog.load(DEFAULT_DATA_DIR, effects_enabled=False)
        cards_doc = {
            'schema_version': '1.0.0', 'dataset_id': 'test_hbp10',
            'cards': {
                'hSD01-001': deepcopy(s01_cat.definition('hSD01-001')),
                'hSD01-003': deepcopy(s01_cat.definition('hSD01-003')),
                'hY01-001': deepcopy(s01_cat.definition('hY01-001')),
            },
        }
        cards_doc['cards']['hSD01-001']['life'] = 10  # hBP10 10-Life Oshi
        cards_doc['cards']['hSD01-003']['copy_limit'] = 50  # Unlimited Debut
        effects_doc = {
            'schema_version': '1.0.0', 'dataset_id': 'test_hbp10', 'execution_ready': False,
            'effects': {
                eid: deepcopy(s01_cat.effect(eid))
                for cid in cards_doc['cards']
                for eid in cards_doc['cards'][cid]['effect_ids']
            },
        }
        cat = CardCatalog(cards_doc, effects_doc)
        deck_doc = {
            'schema_version': '1.0.0', 'dataset_id': 'test_hbp10',
            'oshi': {'card_id': 'hSD01-001', 'source_selector': 0},
            'main_deck': [{'card_id': 'hSD01-003', 'quantity': 50, 'source_selector': 0}],
            'cheer_deck': [{'card_id': 'hY01-001', 'quantity': 20, 'source_selector': 0}],
        }
        oshi, main, cheer, ok, msg = validate_and_prepare_deck(deck_doc, catalog=cat)
        self.assertTrue(ok, msg)
        self.assertEqual(oshi.life, 10)
        self.assertEqual(len(main), 50)

        side = PlayerSide('A', 'TenLife', oshi, main, cheer)
        self.assertTrue(side.setup_life_cards())
        self.assertEqual(len(side.life), 10)
        self.assertEqual(len(side.cheer_deck), 10)

        # Also check deck_importer translates cardLimit == -1 to copy_limit == 50
        entry, _ = synthesize_catalog_entry('hBP10-050', {
            'cardType': 'Holomem', 'name': ['ExtraDebut'], 'color': ['White'],
            'hp': 60, 'level': 0, 'batonPassCost': 1, 'cardLimit': -1, 'arts': [],
        })
        self.assertEqual(entry['copy_limit'], 50)

    def test_colorless_is_not_a_color_and_shares_color_false(self):
        """Rules 2.4.2.1-2.4.2.3 / 2.4.4: Colorless cards have color == [], is_colorless() == True, shares_color == False."""
        cat = CardCatalog.load(DEFAULT_DATA_DIR, effects_enabled=True)
        koyori = Card('hSD01-015', 1, raw_data=cat.raw_card('hSD01-015'))
        kanata = Card('hSD01-014', 2, raw_data=cat.raw_card('hSD01-014'))
        sora = Card('hSD01-003', 3, raw_data=cat.raw_card('hSD01-003'))
        self.assertEqual(koyori.color, [])
        self.assertTrue(koyori.is_colorless())
        self.assertTrue(kanata.is_colorless())
        self.assertFalse(koyori.shares_color(kanata))
        self.assertFalse(koyori.shares_color(sora))
        self.assertTrue(sora.shares_color(Card('hSD01-004', 4, raw_data=cat.raw_card('hSD01-004'))))

    def test_passive_oshi_stage_skill_applies_modifiers_without_main_action(self):
        """Rule 12.2: Passive Oshi Stage Skill boosts HP and Art damage without exposing an activated Main action."""
        stage_eid = 'hBP10-804.stage_skill'
        self._reg(
            stage_eid, 'stage_skill', ('hp_buff', 'dmg_buff'),
            hp_mod=lambda g, zone, host, oshi: 20 if zone == 'Center' else 0,
            art_damage_mod=lambda g, a_s, src, d_s, dst, idx, oshi: 25 if src == 'Center' else 0,
        )
        self.fx.s.oshi.effect_ids.append(stage_eid)
        self.fx.s.oshi.skills.append({
            'name': 'ETERNITY FRONTIER', 'cost': 0, 'sp': False,
            'stageSkill': True, 'effect_id': stage_eid,
        })
        self.game.effects.sync_stage_hp(self.game)
        self.assertEqual(self.fx.s.zones['Center'].extra_hp, 20)
        # Passive stage skill (no resolve) is NOT an activated Main action
        self.assertNotIn('stage_skill', [a['type'] for a in self.game.legal_actions('A')])

        cheer = self.fx.s.cheer_deck.pop(0)
        self.fx.s.zones['Center'].attach(cheer)
        self.fx.opp.zones['Center'].hp = 100
        self.game.turn_phase = TurnPhase.PERFORMANCE
        self.game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        self.assertEqual(self.fx.opp.zones['Center'].damage, 55)  # 30 base + 25 passive stage skill

    def test_cannot_bloom_flag_and_5_28_1_first_turn_ban(self):
        """Rules 2.11.2.4 / 5.14.1 / 5.28.1: Non-Spot cannot_bloom blocks Bloom; allow_instant still blocked on first_turn."""
        debut = self.fx.s.zones['Center']
        bloom_1st = self.fx.take(5)  # 1st Sora
        self.assertEqual(bloom_1st.can_bloom(debut), BloomCode.OK)

        # Rule 2.11.2.4: cannot_bloom prevents Blooming onto non-Spot Holomem
        debut.cannot_bloom = True
        self.assertEqual(bloom_1st.can_bloom(debut), BloomCode.No)
        debut.cannot_bloom = False

        # Rule 5.28.1 + 5.14.1.1: Even allow_instant ('Bloom one more time') cannot bypass first_turn!
        self.fx.s.first_turn = True
        self.assertFalse(self.fx.s.can_bloom_on_stage(bloom_1st, 'Center', allow_instant=True))
        with self.assertRaises(ValueError):
            self.fx.s.bloom_member(bloom_1st, 'Center', allow_instant=True, validate=True)

        # On turn 2+, allow_instant permits Blooming onto a member that already bloomed_this_turn
        self.fx.s.first_turn = False
        debut.bloomed_this_turn = True
        self.assertFalse(self.fx.s.can_bloom_on_stage(bloom_1st, 'Center', allow_instant=False))
        self.assertTrue(self.fx.s.can_bloom_on_stage(bloom_1st, 'Center', allow_instant=True))

    def test_art_locks_target_id_through_mid_art_swap(self):
        """Rules 9.2.1.3-9.2.1.5 / 12.3.4.5: Swapping opponent zones mid-Art hits the locked target_id, not the new Center."""
        swap_art_eid = 'hBP10-805.art.1'

        def swap_before_damage(eff, g):
            g.passive_player.move_member('Center', 'Back1')
            eff.finish(g)

        self._reg(swap_art_eid, 'art', ('force_swap',), resolve=swap_before_damage)
        attacker = self.fx.s.zones['Center']
        attacker.arts[0]['effect_ids'] = [swap_art_eid]
        attacker.effect_ids.append(swap_art_eid)
        attacker.attach(self.fx.s.cheer_deck.pop(0))

        orig_target = self.fx.opp.zones['Center']
        orig_target.hp = 100
        bystander = self.fx.stage(8, 'Back1', self.fx.opp)
        bystander.hp = 100

        self.game.turn_phase = TurnPhase.PERFORMANCE
        self.game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})

        # orig_target moved to Back1 and took the 30 damage; bystander (now in Center) took 0!
        self.assertIs(self.fx.opp.zones['Back1'], orig_target)
        self.assertIs(self.fx.opp.zones['Center'], bystander)
        self.assertEqual(orig_target.damage, 30)
        self.assertEqual(bystander.damage, 0)
        self.assertIn('Center', self.game.attacked_zones)
        self.assertIn(attacker.id, self.game.attacked_members)

    def test_zone_limited_gift_and_colored_baton_cost_with_modifier(self):
        """Rules 13.5 ([領域限定]), 2.10.1 / 8.7.2 / 10.5.2 (colored Baton Pass cost + baton_cost_mod)."""
        center_only_eid = 'hBP10-806.gift'
        baton_mod_eid = 'hBP10-807.gift'
        self._reg(
            center_only_eid, 'gift', ('dmg_buff',),
            active_zones=('Center',),
            art_damage_mod=lambda g, a_s, src, d_s, dst, idx, host: 20,
        )
        self._reg(
            baton_mod_eid, 'gift', ('baton_mod',),
            active_zones=('Back',),
            baton_cost_mod=lambda g, side, zone, host, src: -1,
        )
        back_member = self.fx.stage(3, 'Back1')
        back_member.effect_ids = [center_only_eid, baton_mod_eid]
        center = self.fx.s.zones['Center']
        center.baton_pass_cost = 'WN'  # Requires 1 White + 1 Colorless -> reduced by -1 to 1 White!

        # Center-only Gift on Back1 does NOT apply +20 damage
        self.assertEqual(
            self.game.effects.compute_attack_modifier(self.game, self.fx.s, 'Center', self.fx.opp, 'Center', 0),
            0,
        )

        # Attach a Green Cheer only -> cannot pay 'W' required color
        green = next(c for c in self.fx.opp.cheer_deck if c.cheer_color == 'Green')
        white = next(c for c in self.fx.s.cheer_deck if c.cheer_color == 'White')
        self.fx.opp.cheer_deck.remove(green)
        self.fx.s.cheer_deck.remove(white)
        center.attach(green)
        self.assertEqual([a for a in self.game.legal_actions('A') if a['type'] == 'baton_pass'], [])

        # Attach a White Cheer -> now can pay 'WN' reduced to 1 White; Green alone is rejected, White accepted!
        center.attach(white)
        bp_actions = [a for a in self.game.legal_actions('A') if a['type'] == 'baton_pass']
        self.assertEqual(len(bp_actions), 1)
        self.assertEqual(bp_actions[0]['cost'], 1)
        self.assertEqual(bp_actions[0]['color_cost'], {'White': 1})
        with self.assertRaises(ValueError):
            self.game.apply_action('A', {'type': 'baton_pass', 'zone': 'Back1', 'cheer_ids': [green.id]})
        self.game.apply_action('A', {'type': 'baton_pass', 'zone': 'Back1', 'cheer_ids': [white.id]})
        self.assertIs(self.fx.s.zones['Center'], back_member)
        # Now back_member (with center_only_eid) IS in Center -> +20 damage applies!
        self.assertEqual(
            self.game.effects.compute_attack_modifier(self.game, self.fx.s, 'Center', self.fx.opp, 'Center', 0),
            20,
        )

    def test_on_down_pre_archive_hook_and_can_stay_attached(self):
        """Rules 11.3.1.1 (pre-archive on_down) & 11.4.2 (illegal attachment cleanup at Check Timing)."""
        seen = []
        down_eid = 'hBP10-808.gift'
        stay_eid = 'hBP10-809.attach'
        self._reg(
            down_eid, 'gift', (),
            on_down=lambda eff, g, side, zone, host: seen.append((zone, host.id, len(host.attached))),
        )
        self._reg(
            stay_eid, 'attach_support', ('attach_tool',),
            can_stay_attached=lambda g, side, zone, host, att: zone == 'Center',
        )
        center = self.fx.s.zones['Center']
        center.effect_ids.append(down_eid)
        tool = Card('hBP10-809', 9809, raw_data={
            'cardType': 'Support', 'name': ['CenterTool'], 'color': [], 'tags': [],
            'limited': False, 'supportType': 'Tool', 'effect_ids': [stay_eid],
        })
        self.fx.s.hand.append(tool)
        self.fx.stage(4, 'Back1')
        self.game.apply_action('A', {'type': 'attach_support', 'card_id': tool.id, 'zone': 'Center'})
        self.assertIn(tool, center.attached)

        # Move Center to Back1 -> Check Timing detaches Center-only Tool per Rule 11.4.2
        self.fx.s.move_member('Center', 'Back1')
        self.game.effects.check_timing(self.game)
        self.assertNotIn(tool, center.attached)
        self.assertIn(tool, self.fx.s.archive)

        # Re-attach a Cheer and Down the member -> on_down must observe Cheer still attached BEFORE archiving!
        cheer = self.fx.s.cheer_deck.pop(0)
        center.attach(cheer)
        center.hp = 50
        self.game.effects.deal_effect_damage(self.game, self.fx.s, 'Back1', 50)
        self.assertEqual(seen, [('Back1', center.id, 1)])
        self.assertIn(cheer, self.fx.s.archive)

    def test_leave_stage_to_and_return_to_debut_helpers(self):
        """Rules 4.4.7 (bounce archives stack & attachments) and 5.15 (Debutに戻す)."""
        debut = self.fx.s.zones['Center']
        bloom1 = self.fx.take(5)
        self.fx.s.hand.append(bloom1)
        self.fx.s.first_turn = False
        self.fx.s.bloom_member(bloom1, 'Center')
        cheer = self.fx.s.cheer_deck.pop(0)
        bloom1.attach(cheer)
        bloom1.add_damage(30)
        bloom1.rest()

        # Rule 5.15: return_to_debut puts 1st into hand, keeps Debut on Center with Cheer, damage, rested
        removed = self.fx.s.return_to_debut('Center', destination='hand')
        self.assertEqual(removed, [bloom1])
        self.assertIn(bloom1, self.fx.s.hand)
        self.assertIs(self.fx.s.zones['Center'], debut)
        self.assertIn(cheer, debut.attached)
        self.assertEqual(debut.damage, 30)
        self.assertTrue(debut.rested)

        # Rule 4.4.7: leave_stage_to bounces top card to hand and archives attachments & stack
        archived = self.fx.s.leave_stage_to('Center', destination='hand')
        self.assertEqual(archived, [cheer])
        self.assertIsNone(self.fx.s.zones['Center'])
        self.assertIn(debut, self.fx.s.hand)
        self.assertEqual(debut.damage, 0)
        self.assertFalse(debut.rested)
        self.assertIn(cheer, self.fx.s.archive)

    def test_holobot_net_v2_tensor_dimensions_and_pc2_checkpoint_invariance(self):
        """Guardrail: PC2 HolobotNet-v2 checkpoint shapes and colorless card encodings remain bit-for-bit invariant."""
        self.assertEqual(len(TRIGGER_KINDS), 11)
        self.assertEqual(len(MECHANIC_TAGS), 16)
        self.assertEqual(D_CARD_STATIC, 86)
        self.assertEqual(D_SLOT_CTX, 42)
        self.assertEqual(D_ENTITY, 128)
        self.assertEqual(D_CAND_CTX, 16)
        self.assertEqual(NUM_ACTION_KINDS, 36)

        cat = CardCatalog.load(DEFAULT_DATA_DIR, effects_enabled=True)
        db = get_card_feature_db(cat)
        koyori_vec = db.static_features('hSD01-015')
        self.assertEqual(len(koyori_vec), 86)
        # 4 (type) + 7 (support) + 5 (level+buzz) + 3 (hp,life,baton) = 19; colors are 19..24, colorless is 25
        self.assertEqual(sum(koyori_vec[19:25]), 0.0)
        self.assertEqual(koyori_vec[25], 1.0)

        net = HolobotNetV2()
        self.assertGreater(net.count_parameters(), 0)


if __name__ == '__main__':
    unittest.main()
