from copy import deepcopy
import unittest

from examples.compare_sp import audit, replay
from examples.limited_policy import LimitedPolicy
from examples.sp_policy import SPPolicy


class SPTimingTests(unittest.TestCase):
    def setUp(self):
        from tests.test_start01_effects import EffectsTests
        self.f=EffectsTests()
        self.g=self.f.board()
        self.policy=SPPolicy(self.f.catalog)
        self.f.power(2)
        self.f.s.send_cheer(self.f.s.cheer_deck,self.f.s.cheer_deck[0],'Center')

    def decide(self):
        pid=self.g.current_player_id
        return self.policy.choose(self.g.observation_for(pid),self.g.legal_actions(pid))[0]

    def test_two_life_buzz_and_actual_match_win(self):
        f=self.f
        f.stage(8,'Back1',f.opp)
        buzz=f.stage(6,'Back2',f.opp)
        buzz.damage=buzz.hp-80
        f.opp.life[:]=f.opp.life[:2]
        self.assertEqual(self.decide()['type'],'sp_oshi_skill')
        self.g.apply_action('A',self.decide())
        self.assertEqual(self.decide()['zone'],'Back2')
        for _ in range(30):
            if self.g.game_over:
                break
            self.g.apply_action(self.g.current_player_id,self.decide())
        self.assertEqual(self.g.winner,'A')

    def test_preserves_sp_if_unboosted_win_and_sp_legal(self):
        f=self.f
        f.stage(8,'Back1',f.opp)
        f.opp.zones['Center'].damage=f.opp.zones['Center'].hp-20
        f.opp.life[:]=f.opp.life[:1]
        self.assertIn({'type':'sp_oshi_skill'},self.g.legal_actions('A'))
        self.assertNotEqual(self.decide()['type'],'sp_oshi_skill')

    def test_no_back_buff_can_take_last_life(self):
        self.f.opp.life[:]=self.f.opp.life[:1]
        self.assertEqual(self.decide()['type'],'sp_oshi_skill')
        self.g.apply_action('A',self.decide())
        self.assertIsNone(self.g.pending_choice)

    def test_reserve_depends_on_reachable_buzz_and_remaining_life(self):
        f=self.f
        buzz=f.stage(6,'Back1',f.opp)
        def reserve():
            v=self.g.observation_for('A')
            return self.policy.buzz_reserve(v,v['players']['A']['zones'],v['players']['B']['zones'])
        self.assertEqual(reserve(),0)
        buzz.damage=buzz.hp-80
        self.assertGreater(reserve(),0)
        f.opp.life[:]=f.opp.life[:1]
        self.assertEqual(reserve(),0)

    def test_hold_one_life_for_reachable_two_life_buzz(self):
        from examples.sora_transfer_policy import SoraTransferPolicy
        f=self.f
        self.g.collab_used=True
        f.stage(3,'Back1')
        f.s.send_cheer(f.s.cheer_deck,f.s.cheer_deck[0],'Back1')
        f.stage(10,'Center',f.opp)
        f.stage(4,'Back1',f.opp)
        buzz=f.stage(6,'Back2',f.opp)
        buzz.damage=buzz.hp-90
        f.opp.archive.extend(f.opp.cheer_deck)
        f.opp.cheer_deck.clear()
        v=self.g.observation_for('A')
        legal=self.g.legal_actions('A')
        self.assertEqual(SoraTransferPolicy(f.catalog).choose(v,legal)[0]['type'],'sp_oshi_skill')
        self.assertEqual(self.policy.sp_line(v,'Back1',True)[1],1)
        self.assertEqual(self.decide()['type'],'end_main')

    def test_fork_all_pulls_and_hold_without_mutating_live_game(self):
        f=self.f
        f.stage(3,'Back1',f.opp)
        f.stage(8,'Back2',f.opp)
        view=self.g.observation_for('A')
        before=deepcopy(view)
        rng=self.g.rng.getstate()
        policies={'A':self.policy,'B':LimitedPolicy(f.catalog)}
        result=audit(self.g,policies,view)
        self.assertEqual({b['zone'] for b in result['pulls']},{'Back1','Back2'})
        self.assertNotIn(result['turn'],result['hold']['sp_turns'])
        self.assertEqual(result['normal'],replay(self.g,policies,'normal'))
        self.assertEqual(view,before)
        self.assertEqual(self.g.observation_for('A'),before)
        self.assertEqual(self.g.rng.getstate(),rng)
