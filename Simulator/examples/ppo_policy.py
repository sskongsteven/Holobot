"""Stdlib-compatible greedy inference for the frozen Start01 PPO checkpoint.

Runs directly inside Unity's bundled Tools/Python embeddable runtime without
requiring NumPy, while producing identical greedy decisions to rl.ppo.PPO.
"""
from array import array
import ast
from functools import lru_cache
import json
import math
from pathlib import Path
import struct
import sys
import zipfile

from examples.cheer_policy import CheerPolicy
from rl.choices import TOKENS, choices
from rl.features import encode_raw

DEFAULT_CHECKPOINT = Path(__file__).resolve().parents[1] / 'data' / 'start01' / 'ppo_v1_5480k.npz'
EXPECTED_SCHEMA = 'start01-rl-v1'


def _read_npy_f32(raw_bytes):
    if raw_bytes[:6] != b'\x93NUMPY':
        raise ValueError('Invalid NPY header in PPO checkpoint.')
    major = raw_bytes[6]
    if major == 1:
        header_len = struct.unpack('<H', raw_bytes[8:10])[0]
        offset = 10 + header_len
        header_text = raw_bytes[10:offset].decode('latin1').strip()
    else:
        header_len = struct.unpack('<I', raw_bytes[8:12])[0]
        offset = 12 + header_len
        header_text = raw_bytes[12:offset].decode('latin1').strip()
    header = ast.literal_eval(header_text)
    if header.get('descr') != '<f4' or header.get('fortran_order'):
        raise ValueError(f"Unsupported weight tensor format: {header.get('descr')}")
    values = array('f')
    values.frombytes(raw_bytes[offset:])
    if sys.byteorder != 'little':
        values.byteswap()
    return header['shape'], values


def _read_meta(raw_bytes):
    major = raw_bytes[6]
    header_len = struct.unpack('<H', raw_bytes[8:10])[0] if major == 1 else struct.unpack('<I', raw_bytes[8:12])[0]
    offset = (10 if major == 1 else 12) + header_len
    header = ast.literal_eval(raw_bytes[10 if major == 1 else 12:offset].decode('latin1').strip())
    descr = header.get('descr', '')
    payload = raw_bytes[offset:]
    if descr.startswith('<U'):
        return json.loads(payload.decode('utf-32-le'))
    return json.loads(payload.decode('utf-8'))


@lru_cache(maxsize=4)
def _load_weights(checkpoint_path):
    path = Path(checkpoint_path)
    if not path.is_file():
        raise FileNotFoundError(f'Missing PPO checkpoint: {path}')
    with zipfile.ZipFile(path, 'r') as archive:
        meta = _read_meta(archive.read('meta.npy'))
        if meta.get('schema') != EXPECTED_SCHEMA:
            raise ValueError(f"Checkpoint schema {meta.get('schema')!r} != {EXPECTED_SCHEMA!r}")
        w_shape, w_flat = _read_npy_f32(archive.read('p_w.npy'))
        b_shape, b_vec = _read_npy_f32(archive.read('p_b.npy'))
        a_shape, a_flat = _read_npy_f32(archive.read('p_actor.npy'))
        bias_shape, bias_vec = _read_npy_f32(archive.read('p_bias.npy'))
    inputs, width = w_shape
    if b_shape != (width,) or a_shape != (width, len(TOKENS)) or bias_shape != (len(TOKENS),):
        raise ValueError('PPO checkpoint dimensions do not match Start01 action space.')
    # Pre-slice rows/columns once for sub-millisecond sparse forward passes.
    w_rows = [tuple(w_flat[i * width:(i + 1) * width]) for i in range(inputs)]
    actor_cols = [tuple(a_flat[h * len(TOKENS) + k] for h in range(width)) for k in range(len(TOKENS))]
    return dict(
        inputs=inputs,
        width=width,
        matches=int(meta.get('matches', 0)),
        w_rows=tuple(w_rows),
        b=tuple(b_vec),
        actor_cols=tuple(actor_cols),
        bias=tuple(bias_vec),
    )


class PPOPolicy:
    """Greedy desktop policy backed by the selected Start01 PPO checkpoint."""

    def __init__(self, catalog, checkpoint=DEFAULT_CHECKPOINT):
        self.scores = CheerPolicy(catalog).scores
        self.checkpoint = Path(checkpoint).resolve()
        self.weights = _load_weights(str(self.checkpoint))

    def _greedy_token(self, obs, allowed):
        w_rows = self.weights['w_rows']
        if len(obs) != self.weights['inputs']:
            raise ValueError(f"Observation length {len(obs)} != expected {self.weights['inputs']}")
        acc = list(self.weights['b'])
        width = self.weights['width']
        for idx, val in enumerate(obs):
            if val != 0.0:
                # Match float32 input cast used during training.
                v32 = struct.unpack('<f', struct.pack('<f', val))[0]
                row = w_rows[idx]
                for j in range(width):
                    acc[j] += v32 * row[j]
        hidden = [math.tanh(x) for x in acc]
        actor_cols = self.weights['actor_cols']
        bias = self.weights['bias']
        best_index = allowed[0]
        best_logit = -math.inf
        for k in allowed:
            col = actor_cols[k]
            logit = bias[k] + sum(hidden[j] * col[j] for j in range(width))
            if logit > best_logit:
                best_logit = logit
                best_index = k
        return TOKENS[best_index]

    def choose(self, view, actions):
        first = actions[0]
        pid = view['current_player_id']
        if first['type'] == 'choose_first':
            preferred = next((a for a in actions if a['first_player_id'] == pid), first)
            return preferred, ''
        descriptor = first.get('step', first['type']) in ('choose_penalty', 'look_and_order', 'baton_pass')
        if len(actions) == 1 and not descriptor:
            return first, ''
        menu = choices(view, actions)
        token = None
        while True:
            try:
                prompt = menu.send(token)
            except StopIteration as resolved:
                return resolved.value, ''
            obs, allowed = encode_raw(view, pid, prompt)
            token = self._greedy_token(obs, allowed)
