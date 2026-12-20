import unittest
from collections import Counter

from desktop_bridge import Match
from engine.enums import TurnPhase
from examples.cheer_policy import CheerPolicy, art_options
from examples.demo_start01_match import decide
from examples.demo_start01_setup import make_game


class CheerPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, catalog = make_game(42, rules_mode='start01')
        cls.policy = CheerPolicy(catalog)

    def test_colour_restrictions_and_generic_cost(self):
        member = {'arts': {0: {'cost': 'WGN', 'damage':60}}}
        for colors, gap in [('White White White',1), ('White Green',1), ('Green White White',0), ('Green',2)]:
            with self.subTest(colors=colors):
                self.assertEqual(art_options(member, Counter(colors.split())), [(gap,60,1)])

    def test_ready_and_resting_recipients(self):
        def member(number, cost, damage):
            return dict(card_number=number, attached=[], rested=False, arts={0:dict(cost=cost,damage=damage)})
        zones = {'Center':member('hSD01-004','N',20), 'Back1':member('hSD01-011','G',60), 'Collab':None}
        view = dict(current_player_id='A',first_player_id='B',pending_cheer={'card_number':'hY02-001'},
                    players={'A':{'zones':zones,'first_turn':False}})
        options = [dict(type='attach_cheer',zone=z) for z in ('Center','Back1')]
        original = decide(view, options, self.policy.scores.__getitem__)
        self.assertEqual(original['zone'], 'Center')
        action, reason = self.policy.choose(view, options)
        self.assertEqual(action['zone'],'Back1')
        self.assertIn('if it enters Collab',reason)
        zones['Back1']['rested'] = True
        self.assertEqual(self.policy.choose(view, options)[0]['zone'], 'Center')
        zones['Back1']['rested'] = False
        view['pending_cheer']['card_number']='hY01-001'
        self.assertEqual(self.policy.choose(view, options)[0]['zone'], 'Center')
        view['players']['A']['first_turn']=True
        view['first_player_id']='A'
        self.assertNotIn('this turn',self.policy.choose(view,options)[1])

    def test_bot_explanation_tied_to_one_public_event_for_either_seat(self):
        from tests.test_start01_effects import EffectsTests
        for human,bot in [('A','B'),('B','A')]:
            fixture=EffectsTests()
            match=Match(42, {}, paced=True, human=human)
            match.game=fixture.board(bot)
            match.game.turn_phase=TurnPhase.CHEER
            fixture.do('reveal_cheer')
            pre=match.snapshot()
            self.assertFalse(any('→' in line and 'Cheer →' in line for line in pre['log']))
            post=match.tick(pre['version'])
            reasons=[s for s in post['log'] if 'Cheer →' in s]
            self.assertEqual(len(reasons),1)
            self.assertIn(reasons[0],post['botMessage'])
            self.assertEqual(reasons,[s for s in match.snapshot()['log'] if 'Cheer →' in s])

