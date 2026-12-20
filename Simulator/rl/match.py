"""One learning seat against the frozen Start01 policy for the other deck."""
import hashlib
import json
from numbers import Integral

import numpy as np

from engine.validation import check_invariants, inventory
from examples.azki_policy import AzkiPolicy
from examples.demo_start01_setup import make_game
from examples.sora_transfer_policy import SoraTransferPolicy
from rl.choices import TOKENS, choices
from rl.features import encode


class Match:
    def __init__(self, audit=False):
        self.audit = audit
        self.done = True

    def reset(self, *, seed, options):
        seat, first = options["seat"], options["first"]
        if seat not in ('A', 'B') or first not in ('A', 'B'):
            raise ValueError('Choose A (Sora) or B (AZKi) for seat and first.')
        self.seed, self.seat, self.first = int(seed), seat, first
        self.game, catalog = make_game(self.seed, rules_mode='start01')
        self.bot = AzkiPolicy(catalog) if seat == 'A' else SoraTransferPolicy(catalog)
        self.initial = inventory(self.game) if self.audit else None
        self.digest = hashlib.sha256() if self.audit else None
        self.decisions = self.engine_actions = 0
        self.done = False
        self.game.start()
        self._advance()
        return self.obs, {}

    def _apply(self, pid, action):
        self.game.apply_action(pid, action)
        self.engine_actions += 1
        if self.engine_actions > 4000:
            raise RuntimeError(f'Engine action bound exceeded on seed {self.seed}')
        if self.audit:
            data = json.dumps([pid, action], sort_keys=True).encode()
            self.digest.update(data + b'\n')

    def _prompt(self, token=None):
        try:
            prompt = self.menu.send(token)
        except StopIteration as result:
            self._apply(self.seat, result.value)
            return False
        self.obs, self.mask = encode(self.view, self.seat, prompt)
        return True

    def _advance(self):
        while not self.game.game_over:
            pid = self.game.current_player_id
            legal = self.game.legal_actions(pid)
            if legal[0]['type'] == 'choose_first':
                self._apply(pid, next(a for a in legal if a['first_player_id'] == self.first))
                continue
            descriptor = legal[0].get('step', legal[0]['type']) in ('choose_penalty','look_and_order','baton_pass')
            if len(legal) == 1 and not descriptor:
                self._apply(pid, legal[0])
                continue
            view = self.game.observation_for(pid)
            if pid != self.seat:
                action, _ = self.bot.choose(view, legal)
                self._apply(pid, action)
                continue
            self.view = view
            self.menu = choices(view, legal)
            if self._prompt():
                return
        self.done = True
        self.mask = np.zeros_like(self.mask)
        self.obs = np.zeros_like(self.obs)
        if self.audit:
            check_invariants(self.game, self.initial)

    def action_masks(self):
        return self.mask.copy()

    def step(self, index):
        if self.done:
            raise RuntimeError('Reset before the next match.')
        if (isinstance(index, (bool, np.bool_)) or not isinstance(index, Integral)
                or not 0 <= index < len(TOKENS) or not self.mask[index]):
            raise ValueError('Action is unavailable at this decision.')
        self.decisions += 1
        if not self._prompt(TOKENS[index]):
            self._advance()
        reward, info = 0.0, {}
        if self.done:
            winner = self.game.winner
            reward = terminal_reward(winner, self.seat)
            info = dict(seed=self.seed, seat=self.seat, first=self.first, winner=winner,
                        reason=self.game.end_reason, turns=self.game.current_turn,
                        decisions=self.decisions, engine_actions=self.engine_actions, reward=reward)
            if self.audit:
                info['trace_sha256'] = self.digest.hexdigest()
        return self.obs, reward, self.done, False, info


def terminal_reward(winner, seat):
    if winner not in ('A', 'B', 'Draw'):
        raise RuntimeError(f'Unexpected terminal winner {winner!r}')
    return 0.0 if winner == 'Draw' else (1.0 if winner == seat else -1.0)


def schedule(index, seed_base):
    # Identical opening deal across the four deck/starting-order conditions.
    return seed_base + index // 4, ('A','B')[(index // 2) % 2], ('A','B')[index % 2]


def reset_deal(env, deal, seat, first):
    return env.reset(seed=deal, options={'seat': seat, 'first': first})


def training_env(audit=False):
    # Gymnasium is optional on machines running only the built-in NumPy trainer.
    from importlib.util import find_spec
    if find_spec('gymnasium') is None:
        return Match(audit=audit)
    from rl.gym_env import Start01Env
    return Start01Env(audit=audit)
