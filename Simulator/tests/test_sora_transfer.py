from copy import deepcopy
import unittest

from examples.compare_turn_order import play, summarize
from examples.limited_policy import LimitedPolicy
from examples.sora_transfer_policy import SoraTransferPolicy


class SoraTransferTests(unittest.TestCase):
    def setUp(self):
        from tests.test_start01_effects import EffectsTests
        self.f=EffectsTests()
        self.g=self.f.board()
        self.bot=SoraTransferPolicy(self.f.catalog)

    def energy(self,zone,color):
        deck=self.f.s.cheer_deck
        cheer=next(c for c in deck if c.cheer_color==color)
        self.f.s.send_cheer(deck,cheer,zone)
        return cheer.id

    def choose(self):
        return self.bot.choose(self.g.observation_for('A'),self.g.legal_actions('A'))[0]

    def test_back_cheer_unlocks_collab_for_last_life(self):
        f=self.f
        f.power(1)
        f.stage(10,'Collab')
        f.stage(8,'Back1')
        self.energy('Center','White')
        self.energy('Collab','White')
        green=self.energy('Back1','Green')
        target=f.stage(5,'Center',f.opp)
        target.damage=target.hp-80
        f.stage(8,'Back2',f.opp)
        f.opp.life[:]=f.opp.life[:1]
        view=self.g.observation_for('A')
        saved=deepcopy(view)
        action,_=self.bot.choose(view,self.g.legal_actions('A'))
        self.assertEqual(action,dict(type='oshi_skill'))
        self.assertEqual(saved,view)
        self.g.apply_action('A',action)
        move=self.choose()
        self.assertEqual((move['source'],move['cheer_id'],move['zone']),('Back1',green,'Collab'))
        self.g.apply_action('A',move)
        for _ in range(30):
            if self.g.game_over:
                break
            pid=self.g.current_player_id
            move,_=self.bot.choose(self.g.observation_for(pid),self.g.legal_actions(pid))
            self.g.apply_action(pid,move)
        self.assertEqual(self.g.winner,'A')

    def test_keeps_both_front_arts_and_power(self):
        f=self.f
        f.power(1)
        f.stage(10,'Collab')
        self.energy('Center','White')
        self.energy('Collab','Green')
        self.energy('Collab','White')
        f.opp.zones['Center'].extra_hp=300
        self.assertEqual(self.choose()['type'],'end_main')
        # In an already-paid choice the legal same-host option keeps both Arts available.
        f.do('oshi_skill')
        move=self.choose()
        self.assertEqual(move['source'],move['zone'])
        before=self.g.observation_for('A')['players']['A']['zones']
        self.g.apply_action('A',move)
        self.assertEqual(self.g.observation_for('A')['players']['A']['zones'],before)

    def test_no_attached_cheer_no_activation_and_azki_unchanged(self):
        self.f.power(1)
        self.assertNotEqual(self.choose()['type'],'oshi_skill')
        self.g=self.f.board('B')
        self.f.power(4)
        view=self.g.observation_for('B')
        options=self.g.legal_actions('B')
        self.assertEqual(self.bot.choose(view,options),LimitedPolicy(self.f.catalog).choose(view,options))

    def test_paired_setup_and_first_skipped_performance(self):
        rows=[play((9001,s,False,'limited')) for s in ('A','B')]
        self.assertEqual(rows[0]['setup'],rows[1]['setup'])
        for r in rows:
            first=r['stats'][r['first']]
            self.assertGreaterEqual(first['first_art'],2)
            self.assertGreaterEqual(first['first_art_global'],3)
        self.assertEqual(sum(summarize(rows)['paired_winners'].values()),1)
