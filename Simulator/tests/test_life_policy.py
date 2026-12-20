import copy
import unittest

from engine.enums import TurnPhase
from examples.life_policy import LifePolicy


class LifePolicyTests(unittest.TestCase):
    def setUp(self):
        from tests.test_start01_effects import EffectsTests
        self.f=EffectsTests()
        self.game=self.f.board()
        self.policy=LifePolicy(self.f.catalog)
        self.f.s.send_cheer(self.f.s.cheer_deck,self.f.s.cheer_deck[0],'Center')

    def choose(self, types=None):
        seat=self.game.current_player_id
        options=self.game.legal_actions(seat)
        if types:
            options=[a for a in options if a['type'] in types]
        return self.policy.choose(self.game.observation_for(seat),options)[0]

    def step(self, types=None):
        action=self.choose(types)
        self.game.apply_action(self.game.current_player_id,action)
        return action

    def test_sp_fetches_the_knockable_buzz_for_last_two_life(self):
        f=self.f
        f.power(2)
        f.stage(8,'Back1',f.opp)
        buzz=f.stage(6,'Back2',f.opp)
        buzz.damage=buzz.hp-80
        f.opp.life[:]=f.opp.life[:2]
        self.assertEqual(self.step()['type'],'sp_oshi_skill')
        self.assertEqual(self.step()['zone'],'Back2')
        self.step({'end_main'})
        self.assertEqual(self.step()['target'],'Center')
        while not self.game.game_over:
            self.step()
        self.assertEqual(self.game.winner,'A')
        self.assertEqual(len(f.opp.life),0)

    def test_saves_sp_when_already_winning_or_only_damage_improves(self):
        self.f.power(3)
        self.f.stage(8,'Back1',self.f.opp)
        self.f.opp.zones['Center'].damage=self.f.opp.zones['Center'].hp-30
        self.f.opp.life[:]=self.f.opp.life[:1]
        self.assertNotEqual(self.choose()['type'],'sp_oshi_skill')
        for member in self.f.opp.zones.values():
            if member: member.damage=0; member.extra_hp=200
        self.assertNotEqual(self.choose()['type'],'sp_oshi_skill')
        self.f.s.first_turn=True
        self.assertNotEqual(self.choose()['type'],'sp_oshi_skill')

    def test_attacks_value_buzz_and_never_reuse_spent_source(self):
        self.f.stage(3,'Collab')
        self.f.s.send_cheer(self.f.s.cheer_deck,self.f.s.cheer_deck[0],'Collab')
        prize=self.f.stage(6,'Collab',self.f.opp)
        self.f.stage(8,'Back1',self.f.opp)
        self.f.opp.zones['Center'].damage=self.f.opp.zones['Center'].hp-20
        prize.damage=prize.hp-60
        self.game.turn_phase=TurnPhase.PERFORMANCE
        self.assertEqual(self.step()['target'],'Collab')
        self.assertEqual(self.step()['target'],'Collab')
        self.assertEqual(self.game.pending_choice['remaining'],2)

    def test_uses_public_information_and_counts_stage_collapse(self):
        self.f.opp.zones['Center'].damage=self.f.opp.zones['Center'].hp-20
        self.game.turn_phase=TurnPhase.PERFORMANCE
        view=self.game.observation_for('A')
        before=copy.deepcopy(view)
        score,action=self.policy.plan(view,legal=self.game.legal_actions('A'))
        self.assertEqual(view,before)
        self.assertTrue(score[0])
        self.assertEqual(action['target'],'Center')
        self.step()
        self.assertEqual(self.game.winner,'A')
