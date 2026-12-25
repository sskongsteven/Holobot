from copy import deepcopy
import unittest

from examples.azki_policy import AzkiPolicy
from examples.sora_transfer_policy import SoraTransferPolicy
from examples.compare_azki import fork


class AzkiTests(unittest.TestCase):
    def setUp(self):
        from tests.test_start01_effects import EffectsTests
        self.f=EffectsTests()
        self.g=self.f.board('B')
        self.f.power(3)
        self.bot=AzkiPolicy(self.f.catalog)

    def choose(self):
        pid=self.g.current_player_id
        return self.bot.choose(self.g.observation_for(pid),self.g.legal_actions(pid))[0]

    def destiny(self,hp):
        self.f.prepare_art(11,1)
        target=self.f.opp.zones['Center']
        target.damage=target.hp+target.extra_hp-hp

    def test_preserve_power_when_base_art_downs(self):
        self.destiny(100)
        before=len(self.f.s.holopower)
        self.assertEqual(self.choose(),dict(type='effect_choice',step='roll',roll=True))
        self.g.apply_action('B',self.choose())
        self.assertEqual(len(self.f.s.holopower),before)

    def test_declare_to_secure_two_life_buzz(self):
        buzz=self.f.stage(6,'Center',self.f.opp)
        self.f.stage(8,'Back1',self.f.opp)
        self.f.opp.life[:]=self.f.opp.life[:2]
        self.destiny(195)
        action=self.choose()
        self.assertEqual(action['declare'],1)
        self.g.apply_action('B',action)
        self.assertIn(buzz,self.f.opp.archive)
        self.assertEqual(self.g.pending_choice['remaining'],2)
        self.assertEqual(len(self.f.s.holopower),0)

    def test_declines_to_pay_for_extra_damage_without_down(self):
        self.destiny(220)
        self.assertNotIn('declare',self.choose())

    def test_unspent_collab_can_finish_the_down(self):
        f=self.f
        f.stage(10,'Collab')
        for col in ('Green','White'):
            c=next(c for c in f.s.cheer_deck if c.cheer_color==col)
            f.s.send_cheer(f.s.cheer_deck,c,'Collab')
        self.destiny(140)
        self.assertNotIn('declare',self.choose())

    def test_sp_requires_useful_archive_and_targets_attack(self):
        f=self.f
        f.stage(11,'Center')
        f.stage(8,'Back2')
        self.g.collab_used=True
        self.assertNotEqual(self.choose()['type'],'sp_oshi_skill')
        for col in ['Green','Green','White']:
            c=next(c for c in f.s.cheer_deck if c.cheer_color==col)
            f.s.cheer_deck.remove(c)
            f.s.archive_cards([c])
        self.assertEqual(self.choose()['type'],'sp_oshi_skill')
        self.g.apply_action('B',self.choose())
        self.assertEqual(self.choose()['zone'],'Center')
        self.g.apply_action('B',self.choose())
        while self.g.pending_choice:
            self.g.apply_action('B',self.choose())
        self.assertEqual(len(f.s.zones['Center'].attached),3)

    def test_natural_future_and_six_face_replay(self):
        self.f.prepare_art(13,0)
        self.assertNotIn('declare',self.choose())
        view=deepcopy(self.g.observation_for('B'))
        self.assertEqual(view['pending_art'],self.g.observation_for('A')['pending_art'])
        self.assertIsNone(self.g.observation_for('A')['players']['B']['hand'])
        rng=self.g.rng.getstate()
        group=fork(self.g,{'A':SoraTransferPolicy(self.f.catalog),'B':self.bot},self.g.legal_actions('B'),
                   self.choose(),'future')
        self.assertEqual(len(group['branches']['natural']),6)
        self.assertTrue(all(r['varied'] for r in group['branches']['natural']))
        self.assertFalse(group['branches']['skip'][0]['varied'])
        self.assertEqual(view,self.g.observation_for('B'))
        self.assertEqual(rng,self.g.rng.getstate())
