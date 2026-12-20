from copy import deepcopy
import unittest

from examples.defensive_policy import DefensivePolicy


class DefensiveTests(unittest.TestCase):
    def setUp(self):
        from tests.test_start01_effects import EffectsTests
        self.f = EffectsTests()
        self.game = self.f.board()
        self.bot = DefensivePolicy(self.f.catalog)

    def energy(self, side, zone, *colors):
        for color in colors:
            card = next(c for c in side.cheer_deck if c.cheer_color == color)
            side.send_cheer(side.cheer_deck,card,zone)

    def action(self, types=None):
        pid = self.game.current_player_id
        options = self.game.legal_actions(pid)
        if types:
            options = [a for a in options if a['type'] in types]
        return self.bot.choose(self.game.observation_for(pid),options)[0]

    def threatened(self, n, colors, replacement=10):
        f = self.f
        member = f.stage(n,'Center')
        member.damage = member.hp - 20
        f.stage(replacement,'Back1')
        self.energy(f.s,'Center',*colors)
        self.energy(f.s,'Back1','Green','White')
        f.stage(5,'Center',f.opp).extra_hp = 200
        self.energy(f.opp,'Center','White','Green')
        return member

    def test_first_second_and_buzz_can_retreat(self):
        for n,colors in [(5,['White','Green']),(11,['White','Green','Green']),(6,['White','Green','White'])]:
            with self.subTest(card=n):
                self.setUp()
                member = self.threatened(n,colors)
                move = self.action()
                self.assertEqual(move['type'],'baton_pass')
                self.game.apply_action('A',move)
                self.assertIs(self.f.s.zones['Back1'],member)
                self.assertEqual(len(move['cheer_ids']),member.baton_pass_cost)
                self.assertNotEqual(self.action().get('zone'),'Back1')

    def test_payment_keeps_the_coloured_cheer_needed_for_the_next_art(self):
        member = self.threatened(11,['White','Green','White','Green'])
        move = self.action()
        self.game.apply_action('A',move)
        self.assertEqual(move['type'],'baton_pass')
        self.assertEqual([c.cheer_color for c in member.attached],['Green','Green'])

    def test_stays_when_only_its_payable_art_can_win(self):
        self.threatened(11,['Green','Green','White'])
        f = self.f
        target = f.opp.zones['Center']
        target.damage = target.hp+target.extra_hp-90
        f.opp.life[:] = f.opp.life[:1]
        move = self.action()
        self.assertNotEqual(move['type'],'baton_pass')

    def test_frail_unpowered_replacement_does_not_improve_trade(self):
        self.threatened(11,['Green','Green','White'],replacement=3)
        back = self.f.s.zones['Back1']
        back.damage = back.hp-10
        back.attached.clear()
        self.assertNotEqual(self.action()['type'],'baton_pass')

    def test_no_cheer_or_ready_back_means_no_pass(self):
        self.threatened(6,['White'])
        self.assertNotEqual(self.action()['type'],'baton_pass')
        self.energy(self.f.s,'Center','Green')
        self.f.s.zones['Back1'].rest()
        self.assertNotEqual(self.action()['type'],'baton_pass')

    def test_sora_can_reach_retired_buzz_when_collab_pays_for_sp(self):
        f = self.f
        self.game = f.board('B')
        self.bot = DefensivePolicy(f.catalog)
        self.threatened(6,['White','Green','White'])
        f.stage(8,'Back2',f.opp)
        f.opp.holopower.append(f.opp.deck.pop())
        self.assertNotEqual(self.action()['type'],'baton_pass')
        self.game.effects.sp_used.add('A')
        self.assertEqual(self.action()['type'],'baton_pass')

    def test_legal_bloom_replaces_buzz_and_soraz_can_bloom_again_next_turn(self):
        f = self.f
        buzz = f.stage(6,'Center')
        buzz.damage = 120
        support = f.hand(13)
        second = f.hand(11)
        f.stage(11,'Center',f.opp)
        f.stage(10,'Back1',f.opp)
        self.energy(f.opp,'Center','Green','Green','White')
        self.energy(f.opp,'Back1','Green')
        self.energy(f.s,'Center','White')
        actions = self.game.legal_actions('A')
        self.assertFalse(any(a.get('card_id')==second.id and a.get('zone')=='Center' for a in actions))
        view = self.game.observation_for('A')
        saved = deepcopy(view)
        move,_ = self.bot.choose(view,actions)
        self.assertEqual(view,saved)
        self.assertEqual(move,dict(type='bloom',zone='Center',card_id=support.id))
        self.game.apply_action('A',move)
        self.assertEqual(support.damage,120)
        self.assertEqual(len(support.attached),1)
        self.assertFalse(support.buzz)
        self.assertFalse(any(a.get('card_id')==second.id and a.get('zone')=='Center'
                             for a in self.game.legal_actions('A')))
        # Play two peaceful turns through the actual phase machine.
        for _ in range(50):
            pid = self.game.current_player_id
            options = self.game.legal_actions(pid)
            next_bloom = next((a for a in options if a['type']=='bloom' and a['zone']=='Center'
                               and a['card_id']==second.id),None)
            if pid=='A' and next_bloom:
                self.game.apply_action('A',next_bloom)
                break
            action = next((a for a in options if a['type'] in ('end_main','end_performance','end_turn')),options[0])
            self.game.apply_action(pid,action)
        self.assertIs(f.s.zones['Center'],second)
        self.assertFalse(second.buzz)
        self.assertEqual(second.damage,120)
        f.stage(8,'Back2')
        for _ in range(50):
            pid = self.game.current_player_id
            options = self.game.legal_actions(pid)
            attack = next((a for a in options if pid=='B' and a['type']=='attack' and
                           a['source']=='Center' and a['target']=='Center' and a['art_index']==1),None)
            if attack:
                self.game.apply_action(pid,attack)
            else:
                action = next((a for a in options if a['type'] in ('end_main','end_performance','end_turn')),options[0])
                self.game.apply_action(pid,action)
            if (self.game.pending_choice or {}).get('kind')=='attach_life':
                break
        self.assertIn(second,f.s.archive)
        self.assertIn(buzz,f.s.archive)
        self.assertEqual(self.game.pending_choice['remaining'],1)
