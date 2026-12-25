import unittest
from examples.cheer_policy import CheerPolicy
from examples.collab_policy import CollabPolicy
from examples.demo_start01_setup import make_game


class CollabPolicyTests(unittest.TestCase):
    def test_wrong_colour_and_center_bonus_then_skipped_performance(self):
        _, catalog=make_game(42,rules_mode='start01')
        revised=CollabPolicy(catalog)
        previous=CheerPolicy(catalog)
        def member(n, attached=()):
            raw=catalog.raw_card(n)
            return dict(card_number=n,rested=False,arts=dict(enumerate(raw['arts'])),
                        hp=raw['hp'],damage=0,color=raw['color'],
                        attached=[dict(card_type='Cheer',card_number=c) for c in attached])
        zones={'Center':member('hSD01-003',['hY01-001']), 'Collab':None,
               'Back1':member('hSD01-010',['hY01-001','hY01-001']), 'Back2':member('hSD01-004')}
        target=member('hSD01-003')
        target['damage']=target['hp']-50
        view=dict(current_player_id='A',first_player_id='A',players={
            'A':dict(zones=zones,first_turn=False),
            'B':dict(zones={'Center':target,'Collab':None})})
        options=[dict(type='collab',zone=z) for z in ('Back1','Back2')]
        self.assertEqual(previous.choose(view,options)[0],options[0])
        action, reason=revised.choose(view,options)
        self.assertEqual(action,options[1])
        self.assertIn('20',reason)
        # Paying the green Art now lets Back1 attack for 50 in addition to Center's attack.
        zones['Back1']['attached'][0]['card_number']='hY02-001'
        view['players']['B']['zones']['Collab']=member('hSD01-004')
        self.assertEqual(revised.choose(view,options)[0],options[0])
        view['players']['A']['first_turn']=True
        self.assertEqual(revised.choose(view,options),previous.choose(view,options))
