"""Small CPU-only clipped PPO actor-critic, with masking for sampling and updates."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from rl.choices import TOKENS

# Change this when feature meanings, action ordering or the network format changes.
SCHEMA = 'start01-rl-v1'
PARAMETERS = ('w', 'b', 'actor', 'bias', 'critic', 'offset')


def masked_probs(logits, masks):
    if not masks.any(axis=1).all():
        raise ValueError('Cannot sample from an empty action mask.')
    allowed = np.where(masks, logits, -np.inf)
    weights = np.exp(allowed - allowed.max(axis=1, keepdims=True))
    return weights / weights.sum(axis=1, keepdims=True)


class PPO:
    def __init__(self, inputs, seed=42, width=64):
        self.rng = np.random.default_rng(seed)
        self.seed, self.matches, self.updates = seed, 0, 0
        self.params = {}
        for name, shape, scale in (
            ('w', (inputs, width), np.sqrt(2/inputs)), ('b', (width,), 0),
            ('actor', (width, len(TOKENS)), .01/np.sqrt(width)), ('bias', (len(TOKENS),), 0),
            ('critic', (width, 1), 1/np.sqrt(width)), ('offset', (1,), 0)):
            self.params[name] = (self.rng.normal(size=shape)*scale).astype('f')
        self.m = {k: np.zeros_like(v) for k, v in self.params.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.params.items()}

    def forward(self, x, masks):
        p = self.params
        hidden = np.tanh(x @ p['w'] + p['b'])
        probs = masked_probs(hidden @ p['actor'] + p['bias'], masks)
        values = (hidden @ p['critic'] + p['offset'])[:, 0]
        return hidden, probs, values

    def choose(self, obs, mask, greedy=False):
        _, probs, values = self.forward(obs[None], mask[None])
        p = probs[0]
        idx = int(p.argmax()) if greedy else int(self.rng.choice(len(p), p=p))
        return idx, np.log(p[idx]), values[0]

    def _gradient(self, x, masks, actions, oldlog, returns, adv):
        hidden, p, values = self.forward(x, masks)
        i = np.arange(len(x))
        logp = np.log(np.maximum(p, 1e-30))
        ratio = np.exp(logp[i, actions] - oldlog)
        clipped = np.clip(ratio, .8, 1.2)
        active = np.where(adv >= 0, ratio <= 1.2, ratio >= .8)
        scale = -adv * ratio * active / len(x)
        dlogits = -p * scale[:, None]
        dlogits[i, actions] += scale
        entropy = -(p * logp).sum(axis=1, keepdims=True)
        dlogits += .01 / len(x) * p * (logp + entropy)
        dv = ((values - returns)/len(x))[:, None]
        dh = (dlogits @ self.params['actor'].T + dv @ self.params['critic'].T) * (1-hidden**2)
        grads = dict(w=x.T@dh, b=dh.sum(axis=0), actor=hidden.T@dlogits,
                     bias=dlogits.sum(axis=0), critic=hidden.T@dv, offset=dv.sum(axis=0))
        loss = (-np.minimum(ratio*adv, clipped*adv).mean() +
                .5*np.mean((values-returns)**2) - .01*entropy.mean())
        return grads, float(loss)

    def update(self, batch, epochs=4, batch_size=128):
        x, masks, actions, oldlog, returns, adv = map(np.asarray, zip(*batch))
        adv = (adv - adv.mean()) / (adv.std() + 1e-8)
        losses = []
        for _ in range(epochs):
            perm = self.rng.permutation(len(x))
            for start in range(0, len(x), batch_size):
                j = perm[start:start+batch_size]
                grads, loss = self._gradient(x[j], masks[j], actions[j], oldlog[j], returns[j], adv[j])
                norm = np.sqrt(sum(float(np.sum(g*g)) for g in grads.values()))
                if not np.isfinite(norm) or not np.isfinite(loss):
                    raise FloatingPointError('Non-finite PPO update')
                self.updates += 1
                factor = min(1, .5 / max(1e-12, norm))
                for k, grad in grads.items():
                    g = grad * factor
                    self.m[k] = .9*self.m[k] + .1*g
                    self.v[k] = .999*self.v[k] + .001*g*g
                    mhat = self.m[k] / (1 - .9**self.updates)
                    vhat = self.v[k] / (1 - .999**self.updates)
                    self.params[k] -= .0003 * mhat / (np.sqrt(vhat) + 1e-8)
                losses.append(loss)
        return float(np.mean(losses))

    def save(self, path):
        path = Path(path)
        meta = dict(schema=SCHEMA, tokens=TOKENS, seed=self.seed, matches=self.matches,
                    updates=self.updates, rng=self.rng.bit_generator.state)
        arrays = {prefix+k: value for prefix, group in (('p_',self.params),('m_',self.m),('v_',self.v))
                  for k,value in group.items()}
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            with tmp_path.open('wb') as stream:
                np.savez_compressed(stream, meta=json.dumps(meta), **arrays)
            os.replace(tmp_path, path)
        finally:
            tmp_path.unlink(missing_ok=True)

    @classmethod
    def load(cls, path, inputs):
        with np.load(path, allow_pickle=False) as data:
            meta = json.loads(str(data['meta']))
            if (meta['schema'] != SCHEMA or tuple(meta['tokens']) != TOKENS or
                    data['p_w'].shape[0] != inputs):
                raise ValueError('Checkpoint and environment schemas differ.')
            model = cls(inputs, meta['seed'], data['p_w'].shape[1])
            for prefix, group in (('p_',model.params),('m_',model.m),('v_',model.v)):
                for key in PARAMETERS:
                    group[key] = data[prefix+key].copy()
        model.matches, model.updates = meta['matches'], meta['updates']
        model.rng.bit_generator.state = meta['rng']
        return model


def trajectory(rows, gamma=.995, lam=.95):
    """Compute GAE within one completed episode, with zero bootstrap at terminal."""
    out = []
    next_value, advantage = 0.0, 0.0
    for obs, mask, a, logp, value, reward in reversed(rows):
        advantage = reward + gamma*next_value - value + gamma*lam*advantage
        out.append((obs, mask, a, logp, value+advantage, advantage))
        next_value = value
    return out[::-1]


class FrozenBot:
    """Greedy policy wrapper for evaluating or playing against a saved PPO model."""
    def __init__(self, model):
        self.model = model

    def choose(self, view, legal):
        from rl.choices import choices
        from rl.features import encode
        menu = choices(view, legal)
        token = None
        while True:
            try:
                prompt = menu.send(token)
            except StopIteration as action:
                return action.value, ''
            obs, mask = encode(view, view['current_player_id'], prompt)
            index, _, _ = self.model.choose(obs, mask, greedy=True)
            token = TOKENS[index]
