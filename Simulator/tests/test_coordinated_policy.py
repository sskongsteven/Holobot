import copy
import unittest

from examples.coordinated_policy import CoordinatedPolicy

# Load the fixture lazily so unittest does not discover its tests twice in this module.
def board():
    from tests.test_start01_effects import EffectsTests
    fixture=EffectsTests()
    game=fixture.board()
    fixture.stage(4,'Back1')
    fixture.stage(8,'Back2')
    return game, fixture


class CoordinatedTests(unittest.TestCase):
    def test_prediction_uses_actual_collab_ranking_and_keeps_view_intact(self):
        game,f=board()
        view=game.observation_for('A')
        view['pending_cheer']={'card_number':'hY02-001'}
        policy=CoordinatedPolicy(f.catalog)
        legal=[dict(type='attach_cheer',zone=z) for z in ('Center','Back1','Back2')]
        original=copy.deepcopy(view)
        policy.choose(view,legal)
        for a in legal:
            z=a['zone']
            prediction, _ = policy.project(view,z)
            after=copy.deepcopy(view)
            after['players']['A']['zones'][z]['attached'].append(dict(card_type='Cheer',card_number='hY02-001'))
            chosen,_=policy.choose(after,[dict(type='collab',zone=k) for k in ('Back1','Back2')])
            self.assertEqual(prediction,chosen['zone'])
        self.assertEqual(view,original)

    def test_occupied_collab_and_rested_backs(self):
        game,f=board()
        view=game.observation_for('A')
        view['pending_cheer']={'card_number':'hY01-001'}
        zones=view['players']['A']['zones']
        zones['Back1']['rested']=zones['Back2']['rested']=True
        policy=CoordinatedPolicy(f.catalog)
        self.assertEqual(policy.project(view,'Center')[0],None)
        zones['Collab']=zones.pop('Back1')
        zones['Collab']['rested']=False
        predicted,score=policy.project(view,'Center')
        self.assertIsNone(predicted)
        # Already on stage: its +20 entry bonus must not trigger a second time.
        self.assertEqual(score,(0,30))
