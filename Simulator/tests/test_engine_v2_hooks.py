"""Unit tests for v2 modular effect registry and hBP10 lifecycle hooks."""
import unittest

from engine.card import Card
from engine.effect_registry import EFFECT_REGISTRY, effect_signature, register_effect
from engine.enums import TurnPhase
from engine.validation import check_invariants, inventory
from tests.test_start01_effects import EffectsTests


class EngineV2HooksTests(unittest.TestCase):
    def setUp(self):
        self._added_ids = []
        self.fx = EffectsTests()
        self.game = self.fx.board('A')
        self.orig = inventory(self.game)

    def tearDown(self):
        for eid in self._added_ids:
            EFFECT_REGISTRY.pop(eid, None)

    def _reg(self, eid, trigger, tags=(), **kw):
        self._added_ids.append(eid)
        return register_effect(eid, trigger, tags, **kw)

    def test_start01_signatures_and_fallback_registered(self):
        trig, mech = effect_signature(['hSD01-001.sp_oshi'])
        self.assertEqual(sum(trig), 1.0)
        self.assertGreaterEqual(sum(mech), 2.0)
        t2, m2 = effect_signature(['hBP10-099.bloom'])
        self.assertEqual(sum(t2), 1.0)
        self.assertEqual(sum(m2), 0.0)

    def test_debut_on_deploy_trigger_draws_card(self):
        eid = 'hBP10-901.debut'
        self._reg(eid, 'debut', ('draw',), resolve=lambda eff, g: (eff.draw(g, 2), eff.finish(g)))
        debut = self.fx.take(3)
        debut.effect_ids = [eid]
        self.fx.s.hand.append(debut)
        before_hand = len(self.fx.s.hand)
        before_deck = len(self.fx.s.deck)
        self.game.apply_action('A', {'type': 'deploy', 'card_id': debut.id, 'zone': 'Back1'})
        self.assertIs(self.fx.s.zones['Back1'], debut)
        # Deployed 1 card from hand, drew 2 from deck -> net +1 in hand.
        self.assertEqual(len(self.fx.s.hand), before_hand + 1)
        self.assertEqual(len(self.fx.s.deck), before_deck - 2)
        check_invariants(self.game, self.orig)

    def test_bloom_trigger_bench_snipe_downs_target_and_queues_defender_life(self):
        eid = 'hBP10-902.bloom'

        def snipe(eff, g):
            eff.deal_effect_damage(g, g.passive_player, 'Back1', 90)
            eff.finish(g)

        self._reg(eid, 'bloom', ('bench_damage',), resolve=snipe)
        host = self.fx.stage(3, 'Back1')  # Sora Debut on A's Back1
        enemy_back = self.fx.stage(8, 'Back1', self.fx.opp)  # AZKi Debut on B's Back1
        enemy_back.hp = 80
        bloom_card = self.fx.take(5)  # 1st Sora
        bloom_card.effect_ids = [eid]
        self.fx.s.hand.append(bloom_card)
        self.fx.s.first_turn = False
        orig = inventory(self.game)
        before_life = len(self.fx.opp.life)

        self.game.apply_action('A', {'type': 'bloom', 'card_id': bloom_card.id, 'zone': 'Back1'})
        # Enemy Back1 should be Downed and B should now own the pending attach_life choice!
        self.assertIsNone(self.fx.opp.zones['Back1'])
        self.assertIn(enemy_back, self.fx.opp.archive)
        self.assertEqual(self.game.current_player_id, 'B')
        legal_b = self.game.legal_actions('B')
        self.assertEqual(legal_b, [{'type': 'attach_life', 'zone': 'Center'}])
        self.game.apply_action('B', legal_b[0])
        self.assertEqual(len(self.fx.opp.life), before_life - 1)
        self.assertEqual(self.game.current_player_id, 'A')
        check_invariants(self.game, orig)

    def test_attachable_tool_mascot_fan_limits_hp_buff_and_down_cleanup(self):
        tool_eid = 'hBP10-903.attach'
        mascot_eid = 'hBP10-904.attach'
        fan_eid = 'hBP10-905.attach'
        self._reg(
            tool_eid, 'attach_support', ('attach_tool', 'dmg_buff'),
            art_damage_mod=lambda g, a_s, src, d_s, dst, idx, att: 30,
        )
        self._reg(
            mascot_eid, 'attach_support', ('attach_tool', 'hp_buff'),
            hp_mod=lambda g, zone, host, att: 40,
        )
        self._reg(
            fan_eid, 'attach_support', ('attach_tool', 'hp_buff'),
            hp_mod=lambda g, zone, host, att: 10,
        )

        def make_att(rid, subtype, eid):
            raw = {'cardType': 'Support', 'name': [subtype], 'color': [], 'tags': [],
                   'limited': False, 'supportType': subtype, 'effect_ids': [eid]}
            c = Card(f'hBP10-{rid}', rid, raw_data=raw)
            self.fx.s.hand.append(c)
            return c

        t1 = make_att(9001, 'Tool', tool_eid)
        t2 = make_att(9002, 'Tool', tool_eid)
        m1 = make_att(9003, 'Mascot', mascot_eid)
        f1 = make_att(9004, 'Fan', fan_eid)
        f2 = make_att(9005, 'Fan', fan_eid)
        orig = inventory(self.game)

        # Attach Tool #1, Mascot #1, Fan #1, Fan #2 to Center
        self.game.apply_action('A', {'type': 'attach_support', 'card_id': t1.id, 'zone': 'Center'})
        # Tool #2 cannot attach to Center (already has a Tool!)
        legal_types = [(a['type'], a.get('card_id'), a.get('zone')) for a in self.game.legal_actions('A')]
        self.assertNotIn(('attach_support', t2.id, 'Center'), legal_types)

        self.game.apply_action('A', {'type': 'attach_support', 'card_id': m1.id, 'zone': 'Center'})
        self.game.apply_action('A', {'type': 'attach_support', 'card_id': f1.id, 'zone': 'Center'})
        self.game.apply_action('A', {'type': 'attach_support', 'card_id': f2.id, 'zone': 'Center'})

        center = self.fx.s.zones['Center']
        self.assertEqual(center.extra_hp, 60)  # +40 Mascot + 2 * 10 Fan
        # Attached Supports do NOT pay Cheer costs for Arts!
        self.game.turn_phase = TurnPhase.PERFORMANCE
        self.assertEqual(self.game.legal_actions('A'), [{'type': 'end_performance'}])

        # Add 1 Cheer so Center can use Art 0 (30 base + 30 Tool bonus = 60 damage)
        cheer = self.fx.s.cheer_deck.pop(0)
        center.attach(cheer)
        enemy_center = self.fx.opp.zones['Center']
        enemy_center.hp = 100
        self.game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        self.assertEqual(enemy_center.damage, 60)

        # Downing Center archives all attached Tools, Mascots, Fans, and Cheers cleanly
        self.fx.stage(4, 'Back1')
        self.fx.s.down_member('Center')
        for item in (t1, m1, f1, f2, cheer):
            self.assertIn(item, self.fx.s.archive)
        check_invariants(self.game, orig)

    def test_gift_passive_aura_and_shield_damage_reduction(self):
        gift_buff = 'hBP10-906.gift'
        gift_shield = 'hBP10-907.gift'
        self._reg(
            gift_buff, 'gift', ('dmg_buff',),
            art_damage_mod=lambda g, a_s, src, d_s, dst, idx, host: 20 if src == 'Center' else 0,
        )
        self._reg(
            gift_shield, 'gift', ('dmg_shield',),
            damage_taken_mod=lambda g, a_s, src, d_s, dst, idx, host: -15 if dst == 'Center' else 0,
        )
        ally_back = self.fx.stage(3, 'Back1')
        ally_back.effect_ids = [gift_buff]
        enemy_back = self.fx.stage(8, 'Back1', self.fx.opp)
        enemy_back.effect_ids = [gift_shield]
        self.game.effects.add_shield('B', 10)  # temporary turn shield (-10)

        cheer = self.fx.s.cheer_deck.pop(0)
        self.fx.s.zones['Center'].attach(cheer)
        orig = inventory(self.game)

        self.game.turn_phase = TurnPhase.PERFORMANCE
        # Base 30 + 20 [Gift] buff - 15 [Gift] shield - 10 turn shield = 25 damage
        self.game.apply_action('A', {'type': 'attack', 'source': 'Center', 'art_index': 0, 'target': 'Center'})
        self.assertEqual(self.fx.opp.zones['Center'].damage, 25)
        check_invariants(self.game, orig)

    def test_oshi_stage_skill_once_per_turn(self):
        stage_eid = 'hBP10-908.stage_skill'
        self._reg(stage_eid, 'stage_skill', ('draw', 'holopower'),
                  resolve=lambda eff, g: (eff.draw(g, 1), eff.finish(g)))
        self.fx.s.oshi.skills.append({
            'name': 'Stage Skill Demo', 'cost': 1, 'sp': False,
            'stageSkill': True, 'effect_id': stage_eid,
        })
        self.fx.power(2)
        orig = inventory(self.game)
        legal = [a['type'] for a in self.game.legal_actions('A')]
        self.assertIn('stage_skill', legal)
        before_hand = len(self.fx.s.hand)
        self.game.apply_action('A', {'type': 'stage_skill'})
        self.assertEqual(len(self.fx.s.hand), before_hand + 1)
        self.assertEqual(len(self.fx.s.holopower), 1)
        # Cannot activate twice in the same turn
        self.assertNotIn('stage_skill', [a['type'] for a in self.game.legal_actions('A')])
        check_invariants(self.game, orig)


if __name__ == '__main__':
    unittest.main()
