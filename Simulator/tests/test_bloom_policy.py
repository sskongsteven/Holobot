from copy import deepcopy
import unittest

from examples.bloom_policy import BloomPolicy
from examples.compare_bloom import SearchTracker


class BloomTests(unittest.TestCase):
    def setUp(self):
        from tests.test_start01_effects import EffectsTests
        self.f=EffectsTests()
        self.g=self.f.board()
        self.bot=BloomPolicy(self.f.catalog)

    def energy(self, zone, *colors):
        s=self.f.s
        for color in colors:
            c=next(c for c in s.cheer_deck if c.cheer_color==color)
            s.send_cheer(s.cheer_deck,c,zone)

    def choose(self):
        return self.bot.choose(self.g.observation_for('A'),self.g.legal_actions('A'))[0]

    def begin_search(self):
        pc=self.f.hand(19)
        self.f.stage(7,'Back4')
        self.energy('Back4','White')
        self.f.do('play_support',card_id=pc.id,source='Back4')

    def test_search_and_bloom_payable_first_for_last_life(self):
        self.f.stage(8,'Center')
        self.energy('Center','Green')
        self.f.stage(8,'Back2',self.f.opp)
        self.f.opp.zones['Center'].damage=20
        self.f.opp.life[:]=self.f.opp.life[:1]
        self.begin_search()
        before=self.g.observation_for('A')
        saved=deepcopy(before)
        pick,reason=self.bot.choose(before,self.g.legal_actions('A'))
        self.assertEqual(before,saved)
        self.assertIn(pick['card_number'],('hSD01-010','hSD01-013'))
        self.g.apply_action('A',pick)
        bloom=self.choose()
        self.assertEqual(bloom,dict(type='bloom',zone='Center',card_id=pick['card_id']))
        self.g.apply_action('A',bloom)
        for _ in range(30):
            if self.g.game_over:
                break
            pid=self.g.current_player_id
            move,_=self.bot.choose(self.g.observation_for(pid),self.g.legal_actions(pid))
            self.g.apply_action(pid,move)
        self.assertEqual(self.g.winner,'A')

    def test_two_green_seek_second_then_choose_the_powered_host(self):
        self.f.stage(10,'Center')
        self.f.stage(10,'Back2')
        self.energy('Center','Green','Green')
        self.f.opp.zones['Center'].extra_hp=300
        self.begin_search()
        pick=self.choose()
        self.assertEqual(pick['card_number'],'hSD01-011')
        self.g.apply_action('A',pick)
        self.assertEqual(self.choose(),dict(type='bloom',zone='Center',card_id=pick['card_id']))
        self.assertEqual(self.bot.forecast_art(self.bot.bloom(self.g.observation_for('A')['players']['A']['zones']['Center'],pick),
                         self.g.observation_for('A')['players']['A']),100)

    def test_search_first_can_bridge_sora_to_an_already_held_second(self):
        self.f.hand(11)
        self.energy('Center','White','Green','Green')
        self.f.opp.zones['Center'].extra_hp=300
        self.begin_search()
        pick=self.choose()
        self.assertEqual(pick['card_number'],'hSD01-013')
        self.g.apply_action('A',pick)
        self.assertEqual(self.choose()['card_id'],pick['card_id'])

    def test_alias_damage_and_timing(self):
        host=self.f.stage(13,'Center')
        new=self.f.hand(11)
        self.f.s.first_turn=True
        self.assertFalse(self.f.actions('bloom'))
        self.f.s.first_turn=False
        self.g.entered_this_turn.add(host.id)
        self.assertTrue(self.g.observation_for('A')['players']['A']['zones']['Center']['entered_this_turn'])
        self.assertFalse(self.f.actions('bloom'))
        self.g.entered_this_turn.clear()
        self.assertIn(dict(type='bloom',card_id=new.id,zone='Center'),self.f.actions('bloom'))
        host.damage=new.hp
        member=self.g.observation_for('A')['players']['A']['zones']['Center']
        self.assertFalse(self.bot.compatible(dict(card_number=new.number),member))
        self.assertFalse(self.f.actions('bloom'))

    def test_respects_occupied_collab_and_secondary_host(self):
        self.f.stage(10,'Back1')
        self.energy('Back1','Green','Green','Green')
        self.f.stage(3,'Collab')
        self.f.hand(11)
        v=self.g.observation_for('A')
        zones=v['players']['A']['zones']
        self.assertEqual(self.bot.offense(v,zones)[2],0)
        zones['Collab']=None
        self.assertGreater(self.bot.offense(v,zones)[2],0)
        v['collab_used']=True
        self.assertEqual(self.bot.offense(v,zones)[2],0)

    def test_search_payment_preserves_winning_cheer_or_defers_search(self):
        self.energy('Center','White')
        self.f.opp.zones['Center'].damage=40
        self.f.opp.life[:]=self.f.opp.life[:1]
        self.f.hand(19)
        self.assertNotEqual(self.choose()['type'],'play_support')
        self.f.stage(7,'Back3')
        self.energy('Back3','Green')
        self.g.collab_used=True
        self.assertEqual(self.choose()['source'],'Back3')

    def test_optional_empty_and_duplicate_printed_search_answers(self):
        self.begin_search()
        view=self.g.observation_for('A')
        options=self.g.legal_actions('A')
        skip=next(a for a in options if a.get('card_id') is None)
        self.assertEqual(self.bot.choose(view,[skip])[0],skip)
        cards=[a for a in options if a.get('card_number')=='hSD01-005']
        self.assertGreater(len(cards),1)
        self.assertEqual(self.bot.choose(view,[*cards,skip])[0],cards[0])
        public=self.g.observation_for('B')
        self.assertIsNone(public['players']['A']['hand'])
        self.assertEqual(self.g.legal_actions('B'),[])

    def test_search_tracker_credits_exact_copy_and_shared_down(self):
        a=self.f.hand(5)
        b=self.f.hand(5)
        self.f.stage(8,'Back2',self.f.opp)
        target=self.f.opp.zones['Center']
        t=SearchTracker()
        t.observe(self.g,'A',dict(type='effect_choice',step='search',card_id=a.id),3,[],None)
        def hit(cid,events):
            t.observe(self.g,'A',dict(type='attack'),3,[dict(type='attack',damage=20),*events],('A',cid,target.id))
        hit(b.id,[])
        self.assertFalse(t.rows[0]['art'])
        hit(a.id,[])
        hit(b.id,[dict(type='member_down')])
        self.assertFalse(t.rows[0]['life'])
        t.observe(self.g,'B',dict(type='attach_life'),3,[dict(type='life_attached')],None)
        self.assertTrue(t.rows[0]['art'] and t.rows[0]['life'])
        self.g.current_turn=6
        t.observe(self.g,'A',dict(type='end_turn'),5,[dict(type='turn_started')],None)
        self.assertFalse(t.live)
