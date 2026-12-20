import tempfile
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path

if find_spec('numpy') is None:
    raise unittest.SkipTest('Install NumPy for the optional reinforcement learning tests.')
import numpy as np

from rl.choices import choices
from rl.features import encode
from rl.match import Match, reset_deal, terminal_reward
from rl.ppo import PPO, masked_probs, trajectory


def resolve(menu, answers):
    prompt = next(menu)
    for field, answer in answers:
        assert prompt.field == field and answer in prompt.options
        try:
            prompt = menu.send(answer)
        except StopIteration as result:
            return result.value
    raise AssertionError('Unfinished menu')


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.match = Match(audit=True)
        self.obs, _ = reset_deal(self.match, 42, 'A', 'A')

    def test_reward_from_either_learning_seat(self):
        self.assertEqual([terminal_reward(w, 'A') for w in ('A','B','Draw')], [1,-1,0])
        self.assertEqual([terminal_reward(w, 'B') for w in ('A','B','Draw')], [-1,1,0])

    def test_mask_rejection_is_atomic(self):
        m = self.match
        before = m.digest.hexdigest(), m.decisions, m.engine_actions
        invalid = int(np.flatnonzero(~m.action_masks())[0])
        for a in (-1, invalid, True, 0.0):
            with self.assertRaises(ValueError):
                m.step(a)
        self.assertEqual(before, (m.digest.hexdigest(), m.decisions, m.engine_actions))
        np.testing.assert_array_equal(self.obs, m.obs)

    def test_hidden_permutations_leave_observation_and_mask_unchanged(self):
        m = self.match
        enemy = m.game.players['B']
        enemy.hand[0], enemy.deck[0] = enemy.deck[0], enemy.hand[0]
        enemy.deck.reverse()
        m.game.players['A'].deck.reverse()
        view = m.game.observation_for('A')
        prompt = next(choices(view, m.game.legal_actions('A')))
        obs, mask = encode(view, 'A', prompt)
        np.testing.assert_array_equal(self.obs, obs)
        np.testing.assert_array_equal(m.action_masks(), mask)

    def test_search_offers_printed_cards_independent_of_hidden_deck_order(self):
        cards = [dict(type='effect_choice',step='search',card_number=n,card_id=i) for i,n in
                 [(100,'hSD01-006'),(101,'hSD01-006'),(90,'hSD01-011')]]
        view = self.match.view
        a, b = (next(choices(view, row)) for row in (cards, cards[::-1]))
        self.assertEqual(a, b)
        self.assertEqual(set(a.options), {'hSD01-006','hSD01-011'})

    def test_private_take_and_bottom_order(self):
        cards = [dict(card_number=f'hSD01-00{i}',card_id=40+i) for i in (3,4,5)]
        descriptor = dict(type='effect_choice', step='look_and_order', looked=cards,
                          eligible=[43,45], max_take=2)
        act = resolve(choices(self.match.view,[descriptor]), [('take','hSD01-005'),
                      ('take','finish_take'), ('bottom','hSD01-004')])
        self.assertEqual(act, dict(type='effect_choice',step='look_and_order',take=[45],bottom=[44,43]))

    def test_baton_and_penalty_preserve_selected_ids(self):
        view = deepcopy(self.match.view)
        own = view['players']['A']
        own['zones']['Center'] = {'attached': [dict(card_id=i, card_number=f'hY0{i}-001') for i in (1,2)]}
        desc = dict(type='baton_pass',zone='Back1',cost=1,candidate_cheer_ids=[1,2])
        act = resolve(choices(view,[desc]), [('cost','hY02-001')])
        self.assertEqual(act, dict(type='baton_pass',zone='Back1',cheer_ids=[2]))
        own['hand'] = [dict(card_id=i,card_number=f'hSD01-00{i}') for i in (3,4,5)]
        desc = dict(type='choose_penalty',count=2,candidate_card_ids=[3,4,5])
        act = resolve(choices(view,[desc]), [('penalty','hSD01-005'),('penalty','hSD01-003')])
        self.assertEqual(act['ordered_card_ids'], [5,3])

    @unittest.skipUnless(find_spec('gymnasium'), 'Gymnasium optional dependency unavailable')
    def test_gymnasium_matches_core_and_spaces(self):
        from rl.gym_env import Start01Env
        env = Start01Env()
        obs,_ = reset_deal(env,42,'A','A')
        np.testing.assert_array_equal(obs,self.obs)
        for _ in range(500):
            self.assertTrue(env.observation_space.contains(obs))
            action = np.flatnonzero(self.match.action_masks())[-1]
            np.testing.assert_array_equal(env.action_masks(), self.match.action_masks())
            expected = self.match.step(action)
            obs, reward, term, trunc, info = env.step(action)
            np.testing.assert_array_equal(obs, expected[0])
            self.assertEqual((reward,term,trunc), expected[1:4])
            if term:
                self.assertEqual(info['winner'], expected[4]['winner'])
                return
        self.fail('Expected a terminal match')


class PolicyTests(unittest.TestCase):
    def test_masked_softmax_and_gae_at_terminal(self):
        probs = masked_probs(np.array([[0.,1000.,0.]]),np.array([[True,False,True]]))
        np.testing.assert_allclose(probs,[[.5,0,.5]])
        rows = [(None,None,0,0.,.2,0.),(None,None,0,0.,.4,1.)]
        output = trajectory(rows,gamma=1,lam=1)
        np.testing.assert_allclose([r[-2] for r in output],[1.,1.])
        np.testing.assert_allclose([r[-1] for r in output],[.8,.6])

    def test_ppo_gradient_with_clipped_ratios(self):
        model = PPO(3, seed=9, width=4)
        x = np.eye(3,dtype='f')
        masks = np.zeros((3,len(model.params['bias'])),dtype=bool)
        masks[:,:3] = True
        _, probs, _ = model.forward(x,masks)
        actions = np.array([0,1,2])
        old = np.log(probs[np.arange(3),actions])-np.log([1.5,.7,1.01])
        params = (x,masks,actions,old,np.array([.6,0.,-.5]),np.array([1.,-1.,.4]))
        gradients, _ = model._gradient(*params)
        for key, index in [('bias',1),('actor',(2,1)),('offset',0),('w',(0,0))]:
            weight = model.params[key]
            orig = weight[index].copy()
            weight[index] = orig + .001
            _, upper = model._gradient(*params)
            weight[index] = orig - .001
            _, lower = model._gradient(*params)
            weight[index] = orig
            self.assertAlmostEqual((upper-lower)/.002, gradients[key][index], delta=2e-4)

    def test_checkpoint_restores_optimizer_rng_and_next_update(self):
        m = PPO(3, seed=18,width=4)
        x = np.eye(3,dtype='f')
        mask = np.ones(len(m.params['bias']),dtype=bool)
        batch = []
        for i, obs in enumerate(x):
            act, logp, value = m.choose(obs,mask)
            batch.append((obs,mask,act,logp,i-1,i-1-value))
        m.update(batch,batch_size=2)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'latest.npz'
            m.save(path)
            restored = PPO.load(path,3)
        self.assertEqual(m.choose(x[0],mask), restored.choose(x[0],mask))
        self.assertEqual(m.update(batch,batch_size=2),restored.update(batch,batch_size=2))
        for k in m.params:
            np.testing.assert_array_equal(m.params[k], restored.params[k])

    def test_stdlib_ppo_policy_matches_numpy_frozen_bot_in_both_seats(self):
        from examples.demo_start01_setup import make_game
        from examples.ppo_policy import DEFAULT_CHECKPOINT, PPOPolicy
        from rl.ppo import FrozenBot
        obs, _ = reset_deal(Match(), 42, 'A', 'A')
        numpy_bot = FrozenBot(PPO.load(DEFAULT_CHECKPOINT, len(obs)))
        for seed, first in ((42, 'A'), (46, 'B')):
            game, catalog = make_game(seed, rules_mode='start01')
            stdlib_bot = PPOPolicy(catalog, DEFAULT_CHECKPOINT)
            game.start()
            while not game.game_over:
                pid = game.current_player_id
                legal = game.legal_actions(pid)
                if legal[0]['type'] == 'choose_first':
                    action = next(a for a in legal if a['first_player_id'] == first)
                else:
                    view = game.observation_for(pid)
                    act_stdlib, _ = stdlib_bot.choose(view, legal)
                    act_numpy, _ = numpy_bot.choose(view, legal)
                    self.assertEqual(act_stdlib, act_numpy)
                    action = act_stdlib
                game.apply_action(pid, action)
