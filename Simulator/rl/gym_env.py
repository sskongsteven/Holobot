"""Optional Gymnasium entry point for the same headless learning environment."""
import gymnasium as gym
import numpy as np

from rl.choices import TOKENS
from rl.match import Match, reset_deal


class Start01Env(gym.Env):
    metadata = {'render_modes': []}

    def __init__(self, audit=False):
        self.match = Match(audit=audit)
        example, _ = reset_deal(self.match, 0, 'A', 'A')
        self.action_space = gym.spaces.Discrete(len(TOKENS))
        self.observation_space = gym.spaces.Box(0.0, 1.0, shape=example.shape, dtype=np.float32)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        settings = options or {}
        deal = int(self.np_random.integers(1_000_000, 2**31)) if seed is None else int(seed)
        seat = settings.get('seat', self.np_random.choice(('A','B')))
        first = settings.get('first', self.np_random.choice(('A','B')))
        return reset_deal(self.match, deal, seat, first)

    def action_masks(self):
        return self.match.action_masks()

    def step(self, action):
        return self.match.step(action)
