from collections import Counter
from copy import deepcopy
import unittest

from examples.limited_policy import LimitedPolicy, hit_chance
from examples.compare_limited import branch
from examples.bloom_policy import BloomPolicy


class LimitedTests(unittest.TestCase):
    def setUp(self):
        from tests.test_start01_effects import EffectsTests
        self.f=EffectsTests()
        self.g=self.f.board()
        self.bot=LimitedPolicy(self.f.catalog)

    def energy(self,zone,color):
        f=self.f
        card=next(c for c in f.s.cheer_deck if c.cheer_color==color)
        f.s.send_cheer(f.s.cheer_deck,card,zone)

    def choose(self):
        view=self.g.observation_for('A')
        return self.bot.choose(view,self.g.legal_actions('A'))[0]

    def test_immediate_winning_art_precedes_all_limited_supports(self):
        for n in (16,17,19,21):
            self.f.hand(n)
        self.energy('Center','White')
        self.f.opp.zones['Center'].damage=40
        self.f.opp.life[:]=self.f.opp.life[:1]
        self.assertEqual(self.choose()['type'],'end_main')
        self.g.apply_action('A',self.choose())
        self.assertEqual(self.choose()['type'],'attack')

    def test_great_pc_uses_spare_cheer_for_winning_bloom(self):
        pc=self.f.hand(19)
        self.f.hand(21)
        self.f.stage(8,'Center')
        self.f.stage(7,'Back1')
        self.g.collab_used=True
        self.energy('Center','Green')
        self.energy('Center','White')
        self.energy('Back1','White')
        self.f.opp.zones['Center'].damage=20
        self.f.opp.life[:]=self.f.opp.life[:1]
        move=self.choose()
        self.assertEqual((move['card_id'],move['source']),(pc.id,'Back1'))
        self.g.apply_action('A',move)
        pick=self.choose()
        self.g.apply_action('A',pick)
        self.assertEqual(self.choose(),dict(type='bloom',zone='Center',card_id=pick['card_id']))

    def test_manager_refreshes_unusable_seconds_and_plays_live_bloom_first(self):
        manager=self.f.hand(17)
        self.f.hand(11)
        self.assertEqual(self.choose()['card_id'],manager.id)
        live=self.f.hand(5)
        self.assertEqual(self.choose(),dict(type='bloom',zone='Center',card_id=live.id))

    def test_nodoka_preserves_hand_and_held_near_empty_deck(self):
        nodoka=self.f.hand(16)
        self.f.hand(17)
        self.f.hand(8)
        self.f.hand(3)
        view=self.g.observation_for('A')
        legal=self.g.legal_actions('A')
        offered=self.bot.options(view['players']['A'],legal)
        self.assertEqual(self.bot.decide_support(view,offered)['card_id'],nodoka.id)
        self.f.s.archive.extend(self.f.s.deck[1:])
        del self.f.s.deck[1:]
        nodoka_or_hold=[a for a in legal if a['type']=='end_main' or a.get('card_id')==nodoka.id]
        choice=self.bot.choose(self.g.observation_for('A'),nodoka_or_hold)[0]
        self.assertEqual(choice['type'],'end_main')

    def test_thin_stage_and_public_archive_favour_first_gravity_over_draw_three(self):
        self.f.hand(16)
        gravity=self.f.hand(21)
        for card in self.f.s.deck[:]:
            if card.number not in self.bot.gravity:
                self.f.s.deck.remove(card)
                self.f.s.archive.append(card)
        self.assertEqual(self.choose()['card_id'],gravity.id)

    def test_first_gravity_takes_every_eligible_inspected_copy(self):
        gravity=self.f.hand(21)
        top=[self.f.take(n) for n in (3,13,5,18)]
        self.f.s.deck[:0]=top
        self.assertEqual(self.choose()['card_id'],gravity.id)
        self.g.apply_action('A',self.choose())
        desc=self.g.legal_actions('A')[0]
        choice=self.choose()
        self.assertEqual(set(choice['take']),set(desc['eligible']))
        self.assertEqual(len(choice['take']),3)
        self.g.apply_action('A',choice)
        self.assertTrue(all(c in self.f.s.hand for c in top[:3]))
        self.assertIs(self.f.s.deck[-1],top[-1])

    def test_pair_probability_counts_soraz_once_and_excludes_mismatched_names(self):
        side=self.g.observation_for('A')['players']['A']
        def bonus(numbers):
            return self.bot.pair_bonus(Counter('hSD01-%03d'%n for n in numbers),2,Counter(),side)
        self.assertAlmostEqual(bonus([8,5]),0)
        self.assertAlmostEqual(bonus([3,13,8]),65*2/3)
        self.assertAlmostEqual(hit_chance(10,2,3),1-56/120)

    def test_hidden_permutation_and_option_ownership(self):
        self.f.hand(16)
        self.f.hand(17)
        self.f.hand(11)
        first=self.choose()
        self.f.s.deck.reverse()
        self.f.opp.deck.reverse()
        self.f.opp.hand.extend(self.f.opp.deck[:2])
        del self.f.opp.deck[:2]
        self.assertEqual(self.choose(),first)
        self.f.s.first_turn=True
        self.assertFalse(self.bot.options(self.g.observation_for('A')['players']['A'],self.g.legal_actions('A')))

    def test_replay_forks_are_deterministic_and_isolated(self):
        self.f.hand(16)
        self.f.hand(21)
        agents={'A':self.bot,'B':BloomPolicy(self.f.catalog)}
        saved=deepcopy(self.g.observation_for('A'))
        rng=self.g.rng.getstate()
        for alternative in [self.choose(),None]:
            a=branch(self.g,'A',agents,alternative)
            self.assertEqual(a,branch(self.g,'A',agents,alternative))
            self.assertIn(a['next_art'],[True,False,None])
        self.assertEqual(saved,self.g.observation_for('A'))
        self.assertEqual(rng,self.g.rng.getstate())
