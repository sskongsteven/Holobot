"""Zero-dependency stdlib inference for HolobotNet-v2 (Entity-Set Transformer + Pointer Head).

Runs directly inside Unity's bundled Tools/Python/python.exe (standard library only,
no PyTorch or NumPy required) using C-level operator.mul dot products, while matching
PyTorch HolobotNetV2 greedy forward passes to float32 precision.
"""
from __future__ import annotations

from array import array
import ast
from functools import lru_cache
import json
import math
from operator import mul
from pathlib import Path
import struct
import sys
import zipfile

try:
    import numpy as _np
except ImportError:  # pragma: no cover - Unity bundled stdlib Tools/Python
    _np = None

from examples.cheer_policy import CheerPolicy
from rl_v2 import SCHEMA_V2
from rl_v2.card_encoder import get_card_feature_db
from rl_v2.encoding import DecisionSession, OPP_STAGE_BASE, OWN_STAGE_BASE

DEFAULT_V2_NPZ = Path(__file__).resolve().parents[1] / 'data' / 'start01' / 'ppo_v2_latest.npz'
_INV_SQRT2 = 1.0 / math.sqrt(2.0)


def _gelu(x: float) -> float:
    return 0.5 * x * (1.0 + math.erf(x * _INV_SQRT2))


def _read_npy(raw_bytes: bytes):
    major = raw_bytes[6]
    hlen = struct.unpack('<H', raw_bytes[8:10])[0] if major == 1 else struct.unpack('<I', raw_bytes[8:12])[0]
    off = (10 if major == 1 else 12) + hlen
    hdr = ast.literal_eval(raw_bytes[10 if major == 1 else 12:off].decode('latin1').strip())
    descr = hdr.get('descr', '')
    payload = raw_bytes[off:]
    if descr.startswith('<U'):
        return hdr['shape'], json.loads(payload.decode('utf-32-le'))
    if descr != '<f4':
        raise ValueError(f'Unsupported NPY dtype: {descr}')
    arr = array('f')
    arr.frombytes(payload)
    if sys.byteorder != 'little':
        arr.byteswap()
    return hdr['shape'], arr


def _rows_2d(flat: array, rows: int, cols: int) -> tuple[tuple[float, ...], ...]:
    return tuple(tuple(flat[r * cols:(r + 1) * cols]) for r in range(rows))


def _linear_vec(x: tuple[float, ...] | list[float], w_rows: tuple[tuple[float, ...], ...], bias: tuple[float, ...] | None = None) -> list[float]:
    if bias is None:
        return [sum(map(mul, w_r, x)) for w_r in w_rows]
    return [b + sum(map(mul, w_r, x)) for w_r, b in zip(w_rows, bias)]


def _layer_norm(x: list[float], weight: tuple[float, ...], bias: tuple[float, ...], eps: float = 1e-5) -> list[float]:
    n = len(x)
    mean = sum(x) / n
    var = sum((v - mean) * (v - mean) for v in x) / n
    inv = 1.0 / math.sqrt(var + eps)
    return [(v - mean) * inv * w + b for v, w, b in zip(x, weight, bias)]


@lru_cache(maxsize=2)
def _load_v2_npz(npz_path_str: str) -> dict:
    path = Path(npz_path_str)
    if not path.is_file():
        raise FileNotFoundError(f'Missing exported HolobotNet-v2 weights: {path}')
    tensors = {}
    with zipfile.ZipFile(path, 'r') as zf:
        for entry in zf.namelist():
            key = entry[:-4] if entry.endswith('.npy') else entry
            tensors[key] = _read_npy(zf.read(entry))

    _, meta = tensors['meta']
    if meta.get('schema') != SCHEMA_V2:
        raise ValueError(f"Expected {SCHEMA_V2}, got {meta.get('schema')!r}")
    cfg = meta['config']
    d = int(cfg['d_model'])
    n_heads = int(cfg['n_heads'])
    n_layers = int(cfg['n_layers'])
    d_ff = int(cfg['d_ff'])
    d_hash = int(cfg['d_hash'])

    def mat(name: str):
        shape, flat = tensors[name]
        return _rows_2d(flat, shape[0], shape[1])

    def vec(name: str):
        _, flat = tensors[name]
        return tuple(flat)

    layers = []
    for i in range(n_layers):
        p = f'encoder.layers.{i}.'
        layers.append(dict(
            n1_w=vec(p + 'norm1.weight'), n1_b=vec(p + 'norm1.bias'),
            in_w=mat(p + 'self_attn.in_proj_weight'), in_b=vec(p + 'self_attn.in_proj_bias'),
            out_w=mat(p + 'self_attn.out_proj.weight'), out_b=vec(p + 'self_attn.out_proj.bias'),
            n2_w=vec(p + 'norm2.weight'), n2_b=vec(p + 'norm2.bias'),
            l1_w=mat(p + 'linear1.weight'), l1_b=vec(p + 'linear1.bias'),
            l2_w=mat(p + 'linear2.weight'), l2_b=vec(p + 'linear2.bias'),
        ))

    return dict(
        d_model=d, n_heads=n_heads, head_dim=d // n_heads, d_ff=d_ff, d_hash=d_hash,
        matches=meta.get('matches', 0),
        entity_w=mat('entity_proj.weight'), entity_b=vec('entity_proj.bias'),
        hash_emb=mat('hash_emb.weight'),
        hash_proj_w=mat('hash_proj.weight'),
        in_norm_w=vec('in_norm.weight'), in_norm_b=vec('in_norm.bias'),
        layers=tuple(layers),
        out_norm_w=vec('out_norm.weight'), out_norm_b=vec('out_norm.bias'),
        kind_emb=mat('kind_emb.weight'),
        actor_cls_w=mat('actor_cls.weight'), actor_cls_b=vec('actor_cls.bias'),
        actor_src_w=mat('actor_src.weight'),
        actor_dst_w=mat('actor_dst.weight'),
        actor_ctx_w=mat('actor_ctx.weight'),
        actor_mid_w=mat('actor_mid.weight'), actor_mid_b=vec('actor_mid.bias'),
        actor_score_w=mat('actor_score.weight')[0],
        has_critic=('critic_head.0.weight' in tensors),
        critic_ln_w=vec('critic_head.0.weight') if 'critic_head.0.weight' in tensors else None,
        critic_ln_b=vec('critic_head.0.bias') if 'critic_head.0.bias' in tensors else None,
        critic_l1_w=mat('critic_head.1.weight') if 'critic_head.1.weight' in tensors else None,
        critic_l1_b=vec('critic_head.1.bias') if 'critic_head.1.bias' in tensors else None,
        critic_l2_w=mat('critic_head.3.weight')[0] if 'critic_head.3.weight' in tensors else None,
        critic_l2_b=vec('critic_head.3.bias')[0] if 'critic_head.3.bias' in tensors else 0.0,
    )


class PPOV2Policy:
    """Offline Unity policy backed by an exported HolobotNet-v2 Entity-Transformer (.npz)."""

    def __init__(self, catalog, checkpoint=DEFAULT_V2_NPZ, force_stdlib: bool = False, extra_catalogs=()):
        self.scores = CheerPolicy(catalog).scores
        self.db = get_card_feature_db(catalog)
        for extra in extra_catalogs:
            self.db.register_catalog(extra)
        self.checkpoint = Path(checkpoint).resolve()
        self.force_stdlib = force_stdlib
        self.w = _load_v2_npz(str(self.checkpoint))
        self.last_value: float | None = None
        self.last_win_rate: float | None = None

    def _logits_numpy(self, step) -> list[float]:
        w = self.w
        d = w['d_model']
        n_heads = w['n_heads']
        hdim = w['head_dim']
        scale = 1.0 / math.sqrt(hdim)

        def arr(v, dt=_np.float32):
            return _np.asarray(v, dtype=dt)

        def ln(mat, nw, nb):
            mean = mat.mean(axis=-1, keepdims=True)
            var = ((mat - mean) ** 2).mean(axis=-1, keepdims=True)
            return (mat - mean) / _np.sqrt(var + 1e-5) * arr(nw) + arr(nb)

        def gelu_np(z):
            # Exact erf approx matching float32 within 1e-6 without scipy
            return _np.vectorize(_gelu, otypes=[_np.float32])(z)

        ef = arr(step.entity_feats)
        eb = arr(step.entity_buckets, _np.int64)
        x = ef @ arr(w['entity_w']).T + arr(w['entity_b'])
        hemb = arr(w['hash_emb'])[eb] @ arr(w['hash_proj_w']).T
        x = ln(x + hemb, w['in_norm_w'], w['in_norm_b'])

        n_tok = ef.shape[0]
        for lyr in w['layers']:
            yn = ln(x, lyr['n1_w'], lyr['n1_b'])
            qkv = yn @ arr(lyr['in_w']).T + arr(lyr['in_b'])
            q, k, v = _np.split(qkv, 3, axis=-1)
            qh = q.reshape(n_tok, n_heads, hdim).transpose(1, 0, 2)
            kh = k.reshape(n_tok, n_heads, hdim).transpose(1, 2, 0)
            vh = v.reshape(n_tok, n_heads, hdim).transpose(1, 0, 2)
            sc = (qh @ kh) * scale
            sc -= sc.max(axis=-1, keepdims=True)
            pr = _np.exp(sc)
            pr /= pr.sum(axis=-1, keepdims=True)
            cat = (pr @ vh).transpose(1, 0, 2).reshape(n_tok, d)
            x = x + (cat @ arr(lyr['out_w']).T + arr(lyr['out_b']))
            yn2 = ln(x, lyr['n2_w'], lyr['n2_b'])
            ff = gelu_np(yn2 @ arr(lyr['l1_w']).T + arr(lyr['l1_b']))
            x = x + (ff @ arr(lyr['l2_w']).T + arr(lyr['l2_b']))

        h = ln(x, w['out_norm_w'], w['out_norm_b'])
        ck = arr(step.cand_kinds, _np.int64)
        cs = arr(step.cand_srcs, _np.int64)
        cd = arr(step.cand_dsts, _np.int64)
        cc = arr(step.cand_ctxs)

        cls_p = h[0] @ arr(w['actor_cls_w']).T + arr(w['actor_cls_b'])
        fused = (
            cls_p[None, :]
            + (h[cs] @ arr(w['actor_src_w']).T)
            + (h[cd] @ arr(w['actor_dst_w']).T)
            + arr(w['kind_emb'])[ck]
            + (cc @ arr(w['actor_ctx_w']).T)
        )
        u = gelu_np(gelu_np(fused) @ arr(w['actor_mid_w']).T + arr(w['actor_mid_b']))
        logits = u @ arr(w['actor_score_w'])

        val = None
        if w.get('has_critic') and h.shape[0] >= OPP_STAGE_BASE + 8:
            own_stage = h[OWN_STAGE_BASE:OWN_STAGE_BASE + 8].mean(axis=0)
            opp_stage = h[OPP_STAGE_BASE:OPP_STAGE_BASE + 8].mean(axis=0)
            v_in = _np.concatenate([h[0], own_stage, opp_stage], axis=-1)
            v_ln = ln(v_in[None, :], w['critic_ln_w'], w['critic_ln_b'])[0]
            v_h = gelu_np(v_ln @ arr(w['critic_l1_w']).T + arr(w['critic_l1_b']))
            val = float(w['critic_l2_b'] + float(v_h @ arr(w['critic_l2_w'])))
        return logits.tolist(), val

    def greedy_candidate_logits_and_value(self, step) -> tuple[list[float], float | None]:
        if _np is not None and not self.force_stdlib:
            return self._logits_numpy(step)
        w = self.w
        d = w['d_model']
        n_heads = w['n_heads']
        hdim = w['head_dim']
        scale = 1.0 / math.sqrt(hdim)

        ef = step.entity_feats.tolist() if hasattr(step.entity_feats, 'tolist') else step.entity_feats
        eb = step.entity_buckets.tolist() if hasattr(step.entity_buckets, 'tolist') else step.entity_buckets
        ck = step.cand_kinds.tolist() if hasattr(step.cand_kinds, 'tolist') else step.cand_kinds
        cs = step.cand_srcs.tolist() if hasattr(step.cand_srcs, 'tolist') else step.cand_srcs
        cd = step.cand_dsts.tolist() if hasattr(step.cand_dsts, 'tolist') else step.cand_dsts
        cc = step.cand_ctxs.tolist() if hasattr(step.cand_ctxs, 'tolist') else step.cand_ctxs

        n_tok = len(ef)
        x = []
        for row, b_idx in zip(ef, eb):
            p_ent = _linear_vec(row, w['entity_w'], w['entity_b'])
            if b_idx:
                p_hash = _linear_vec(w['hash_emb'][b_idx], w['hash_proj_w'])
                p_ent = [a + b for a, b in zip(p_ent, p_hash)]
            x.append(_layer_norm(p_ent, w['in_norm_w'], w['in_norm_b']))

        for lyr in w['layers']:
            # Pre-LN Multi-Head Self-Attention
            normed = [_layer_norm(tok, lyr['n1_w'], lyr['n1_b']) for tok in x]
            qkv = [_linear_vec(tok, lyr['in_w'], lyr['in_b']) for tok in normed]
            qs = [v[:d] for v in qkv]
            ks = [v[d:2 * d] for v in qkv]
            vs = [v[2 * d:] for v in qkv]

            cat_heads = [[0.0] * d for _ in range(n_tok)]
            for h_i in range(n_heads):
                s0, s1 = h_i * hdim, (h_i + 1) * hdim
                qh = [q[s0:s1] for q in qs]
                kh = [k[s0:s1] for k in ks]
                vh = [v[s0:s1] for v in vs]
                for i in range(n_tok):
                    qi = qh[i]
                    scores = [sum(map(mul, qi, kh[j])) * scale for j in range(n_tok)]
                    m_sc = max(scores)
                    exps = [math.exp(sc - m_sc) for sc in scores]
                    inv_s = 1.0 / sum(exps)
                    probs = [e * inv_s for e in exps]
                    out_row = cat_heads[i]
                    for col in range(hdim):
                        out_row[s0 + col] = sum(probs[j] * vh[j][col] for j in range(n_tok))

            for i in range(n_tok):
                ao = _linear_vec(cat_heads[i], lyr['out_w'], lyr['out_b'])
                x[i] = [a + b for a, b in zip(x[i], ao)]

            # Pre-LN Feed-Forward
            for i in range(n_tok):
                yn = _layer_norm(x[i], lyr['n2_w'], lyr['n2_b'])
                ff = [_gelu(v) for v in _linear_vec(yn, lyr['l1_w'], lyr['l1_b'])]
                ff2 = _linear_vec(ff, lyr['l2_w'], lyr['l2_b'])
                x[i] = [a + b for a, b in zip(x[i], ff2)]

        h = [_layer_norm(tok, w['out_norm_w'], w['out_norm_b']) for tok in x]
        cls_proj = _linear_vec(h[0], w['actor_cls_w'], w['actor_cls_b'])
        src_cache: dict[int, list[float]] = {}
        dst_cache: dict[int, list[float]] = {}

        logits = []
        for k_id, s_i, d_i, c_vec in zip(ck, cs, cd, cc):
            if s_i not in src_cache:
                src_cache[s_i] = _linear_vec(h[s_i], w['actor_src_w'])
            if d_i not in dst_cache:
                dst_cache[d_i] = _linear_vec(h[d_i], w['actor_dst_w'])
            ps = src_cache[s_i]
            pd = dst_cache[d_i]
            pk = w['kind_emb'][k_id]
            pc = _linear_vec(c_vec, w['actor_ctx_w'])
            fused = [_gelu(cls_proj[j] + ps[j] + pd[j] + pk[j] + pc[j]) for j in range(d)]
            u = [_gelu(v) for v in _linear_vec(fused, w['actor_mid_w'], w['actor_mid_b'])]
            logits.append(sum(map(mul, w['actor_score_w'], u)))

        val = None
        if w.get('has_critic') and n_tok >= OPP_STAGE_BASE + 8:
            own_stage = [sum(h[OWN_STAGE_BASE + k][j] for k in range(8)) * 0.125 for j in range(d)]
            opp_stage = [sum(h[OPP_STAGE_BASE + k][j] for k in range(8)) * 0.125 for j in range(d)]
            v_in = h[0] + own_stage + opp_stage
            v_ln = _layer_norm(v_in, w['critic_ln_w'], w['critic_ln_b'])
            v_h = [_gelu(v) for v in _linear_vec(v_ln, w['critic_l1_w'], w['critic_l1_b'])]
            val = float(w['critic_l2_b'] + sum(map(mul, w['critic_l2_w'], v_h)))
        return logits, val

    def greedy_candidate_logits(self, step) -> list[float]:
        logits, _ = self.greedy_candidate_logits_and_value(step)
        return logits

    def choose(self, view, actions):
        first = actions[0]
        pid = view['current_player_id']
        if first['type'] == 'choose_first':
            return next((a for a in actions if a['first_player_id'] == pid), first), ''
        if len(actions) == 1 and first.get('step', first['type']) not in ('choose_penalty', 'look_and_order', 'baton_pass'):
            return first, ''
        session = DecisionSession(view, actions, db=self.db)
        while session.final_action is None:
            logits, val = self.greedy_candidate_logits_and_value(session.current_encoded)
            if val is not None:
                self.last_value = val
                self.last_win_rate = max(0.0, min(100.0, (val + 1.0) * 50.0))
            best_idx = max(range(len(logits)), key=logits.__getitem__)
            session.choose_candidate(best_idx)
        return session.final_action, ''
