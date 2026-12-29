"""HolobotNet-v2: Card-Pool-Agnostic Entity-Set Transformer + Pointer PPO Actor-Critic.

Fixed parameter shapes regardless of how many cards or decks exist in the hOCG pool:
- Input entities: variable-length set of 128-dim board/card tokens + 4096-bucket zero-init residual
- Trunk: 3-layer Pre-LN Transformer Encoder (d_model=128, nhead=4, d_ff=256, GELU)
- Policy Head (Actor): Pointer Action-Candidate Scorer over (kind, src_entity, dst_entity, tactical_ctx)
- Value Head (Critic): Separate 2-layer MLP over [CLS || Own_Stage_Pool || Opp_Stage_Pool]
"""
from __future__ import annotations

import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from rl_v2 import SCHEMA_V2
from rl_v2.card_encoder import CardFeatureDB, HASH_BUCKETS, get_card_feature_db
from rl_v2.encoding import (
    D_CAND_CTX,
    D_ENTITY,
    DecisionSession,
    EncodedStep,
    NUM_ACTION_KINDS,
    OPP_STAGE_BASE,
    OWN_STAGE_BASE,
)


class HolobotNetV2(nn.Module):
    def __init__(
        self,
        d_model: int = 128,
        n_heads: int = 4,
        n_layers: int = 3,
        d_ff: int = 256,
        d_hash: int = 16,
    ):
        super().__init__()
        self.config = dict(
            d_model=d_model, n_heads=n_heads, n_layers=n_layers, d_ff=d_ff, d_hash=d_hash
        )
        self.d_model = d_model

        # Stage A: Universal Card & Slot Projector + Zero-Initialized Hash Residual
        self.entity_proj = nn.Linear(D_ENTITY, d_model)
        self.hash_emb = nn.Embedding(HASH_BUCKETS, d_hash, padding_idx=0)
        self.hash_proj = nn.Linear(d_hash, d_model, bias=False)
        self.in_norm = nn.LayerNorm(d_model)

        # Stage B: Pre-LN Entity-Set Transformer Encoder (dropout=0.0 for exact on-policy PPO ratios)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=n_heads,
            dim_feedforward=d_ff,
            dropout=0.0,
            activation='gelu',
            batch_first=True,
            norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(
            enc_layer, num_layers=n_layers, enable_nested_tensor=False
        )
        self.out_norm = nn.LayerNorm(d_model)

        # Stage C1: Pointer Action-Scoring Policy Head
        self.kind_emb = nn.Embedding(NUM_ACTION_KINDS, d_model)
        self.actor_cls = nn.Linear(d_model, d_model)
        self.actor_src = nn.Linear(d_model, d_model, bias=False)
        self.actor_dst = nn.Linear(d_model, d_model, bias=False)
        self.actor_ctx = nn.Linear(D_CAND_CTX, d_model, bias=False)
        self.actor_mid = nn.Linear(d_model, d_model)
        self.actor_score = nn.Linear(d_model, 1, bias=False)

        # Stage C2: Separate Board-Pooled Value Critic Head
        self.critic_head = nn.Sequential(
            nn.LayerNorm(d_model * 3),
            nn.Linear(d_model * 3, d_model),
            nn.GELU(),
            nn.Linear(d_model, 1),
        )

        self._init_weights()

    def _init_weights(self) -> None:
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.orthogonal_(m.weight, gain=math.sqrt(2.0))
                if m.bias is not None:
                    nn.init.zeros_(m.bias)
        nn.init.normal_(self.kind_emb.weight, std=0.02)
        # Critical for zero-shot new-card generalization: unseen card buckets start at exact 0 residual!
        nn.init.zeros_(self.hash_emb.weight)
        nn.init.orthogonal_(self.actor_score.weight, gain=0.01)
        nn.init.orthogonal_(self.critic_head[-1].weight, gain=1.0)

    def count_parameters(self) -> int:
        return sum(p.numel() for p in self.parameters() if p.requires_grad)

    def forward(
        self,
        entity_feats: torch.Tensor,      # (B, N, D_ENTITY)
        entity_buckets: torch.Tensor,    # (B, N) long
        entity_pad_mask: torch.Tensor,   # (B, N) bool, True = padded
        cand_kinds: torch.Tensor,        # (B, M) long
        cand_srcs: torch.Tensor,         # (B, M) long
        cand_dsts: torch.Tensor,         # (B, M) long
        cand_ctxs: torch.Tensor,         # (B, M, D_CAND_CTX)
        cand_valid_mask: torch.Tensor,   # (B, M) bool, True = valid legal candidate
    ) -> tuple[torch.Tensor, torch.Tensor]:
        x = self.entity_proj(entity_feats) + self.hash_proj(self.hash_emb(entity_buckets))
        x = self.in_norm(x)
        h = self.out_norm(self.encoder(x, src_key_padding_mask=entity_pad_mask))

        # Pointer Policy Scoring over M candidates
        bsz, _, d = h.shape
        h_cls = h[:, 0, :]  # (B, D)
        src_idx = cand_srcs.unsqueeze(-1).expand(-1, -1, d)
        dst_idx = cand_dsts.unsqueeze(-1).expand(-1, -1, d)
        h_src = torch.gather(h, 1, src_idx)
        h_dst = torch.gather(h, 1, dst_idx)

        fused = (
            self.actor_cls(h_cls).unsqueeze(1)
            + self.actor_src(h_src)
            + self.actor_dst(h_dst)
            + self.kind_emb(cand_kinds)
            + self.actor_ctx(cand_ctxs)
        )
        u = F.gelu(self.actor_mid(F.gelu(fused)))
        logits = self.actor_score(u).squeeze(-1)
        masked_logits = logits.masked_fill(~cand_valid_mask, -1e9)

        # Critic Value from [CLS || Own Stage Mean || Opp Stage Mean]
        own_stage = h[:, OWN_STAGE_BASE:OWN_STAGE_BASE + 8, :].mean(dim=1)
        opp_stage = h[:, OPP_STAGE_BASE:OPP_STAGE_BASE + 8, :].mean(dim=1)
        v_in = torch.cat([h_cls, own_stage, opp_stage], dim=-1)
        values = self.critic_head(v_in).squeeze(-1)
        return masked_logits, values

    @torch.no_grad()
    def act_single(
        self,
        step: EncodedStep,
        rng: np.random.Generator | None = None,
        greedy: bool = False,
        device: torch.device | str | None = None,
    ) -> tuple[int, float, float]:
        if device is None:
            device = next(self.parameters()).device
        ef = torch.from_numpy(step.entity_feats).unsqueeze(0).to(device)
        eb = torch.from_numpy(step.entity_buckets).unsqueeze(0).to(device)
        epad = torch.zeros((1, step.entity_feats.shape[0]), dtype=torch.bool, device=device)
        ck = torch.from_numpy(step.cand_kinds).unsqueeze(0).to(device)
        cs = torch.from_numpy(step.cand_srcs).unsqueeze(0).to(device)
        cd = torch.from_numpy(step.cand_dsts).unsqueeze(0).to(device)
        cc = torch.from_numpy(step.cand_ctxs).unsqueeze(0).to(device)
        cval = torch.ones((1, step.cand_kinds.shape[0]), dtype=torch.bool, device=device)

        logits, values = self.forward(ef, eb, epad, ck, cs, cd, cc, cval)
        log_probs = F.log_softmax(logits[0], dim=-1)
        probs = log_probs.exp().cpu().numpy()
        if greedy:
            idx = int(probs.argmax())
        else:
            p = probs / probs.sum()
            idx = int(rng.choice(len(p), p=p)) if rng is not None else int(np.random.choice(len(p), p=p))
        return idx, float(log_probs[idx].item()), float(values[0].item())


def collate_transitions(
    batch: list[tuple],
    device: torch.device | str = 'cpu',
) -> dict[str, torch.Tensor]:
    """Pad variable-entity and variable-candidate steps into dense tensors for minibatch PPO."""
    bsz = len(batch)
    max_n = max(item[0].entity_feats.shape[0] for item in batch)
    max_m = max(item[0].cand_kinds.shape[0] for item in batch)

    ef = np.zeros((bsz, max_n, D_ENTITY), dtype=np.float32)
    eb = np.zeros((bsz, max_n), dtype=np.int64)
    epad = np.ones((bsz, max_n), dtype=np.bool_)

    ck = np.zeros((bsz, max_m), dtype=np.int64)
    cs = np.zeros((bsz, max_m), dtype=np.int64)
    cd = np.zeros((bsz, max_m), dtype=np.int64)
    cc = np.zeros((bsz, max_m, D_CAND_CTX), dtype=np.float32)
    cval = np.zeros((bsz, max_m), dtype=np.bool_)

    actions = np.zeros((bsz,), dtype=np.int64)
    old_logps = np.zeros((bsz,), dtype=np.float32)
    returns = np.zeros((bsz,), dtype=np.float32)
    advs = np.zeros((bsz,), dtype=np.float32)
    ent_scales = np.ones((bsz,), dtype=np.float32)

    for i, item in enumerate(batch):
        st, act, old_lp, ret, adv = item[0], item[1], item[2], item[3], item[4]
        n = st.entity_feats.shape[0]
        m = st.cand_kinds.shape[0]
        ef[i, :n] = st.entity_feats
        eb[i, :n] = st.entity_buckets
        epad[i, :n] = False

        ck[i, :m] = st.cand_kinds
        cs[i, :m] = st.cand_srcs
        cd[i, :m] = st.cand_dsts
        cc[i, :m] = st.cand_ctxs
        cval[i, :m] = True

        actions[i] = act
        old_logps[i] = old_lp
        returns[i] = ret
        advs[i] = adv
        if len(item) >= 6:
            ent_scales[i] = float(item[5])

    return dict(
        entity_feats=torch.from_numpy(ef).to(device),
        entity_buckets=torch.from_numpy(eb).to(device),
        entity_pad_mask=torch.from_numpy(epad).to(device),
        cand_kinds=torch.from_numpy(ck).to(device),
        cand_srcs=torch.from_numpy(cs).to(device),
        cand_dsts=torch.from_numpy(cd).to(device),
        cand_ctxs=torch.from_numpy(cc).to(device),
        cand_valid_mask=torch.from_numpy(cval).to(device),
        actions=torch.from_numpy(actions).to(device),
        old_logps=torch.from_numpy(old_logps).to(device),
        returns=torch.from_numpy(returns).to(device),
        advs=torch.from_numpy(advs).to(device),
        ent_scales=torch.from_numpy(ent_scales).to(device),
    )


def compute_gae(
    episode: list[tuple[EncodedStep, int, float, float, float]],
    gamma: float = 0.995,
    lam: float = 0.95,
) -> list[tuple[EncodedStep, int, float, float, float]]:
    """Compute GAE returns and advantages for one completed match trajectory."""
    out = []
    next_val = 0.0
    adv = 0.0
    for step, act, logp, val, rew in reversed(episode):
        delta = rew + gamma * next_val - val
        adv = delta + gamma * lam * adv
        out.append((step, act, logp, val + adv, adv))
        next_val = val
    out.reverse()
    return out


def resolve_device(device: torch.device | str | None = 'auto') -> torch.device:
    """Resolve 'auto' to CUDA when available, otherwise CPU."""
    if isinstance(device, torch.device):
        return device
    req = (device or 'auto').strip().lower()
    if req == 'auto':
        return torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    return torch.device(req)


def _state_to_cpu(obj: Any) -> Any:
    """Recursively move tensors in optimizer/checkpoint state dicts to CPU for portable saves."""
    if isinstance(obj, torch.Tensor):
        return obj.detach().cpu()
    if isinstance(obj, dict):
        return {k: _state_to_cpu(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_state_to_cpu(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_state_to_cpu(v) for v in obj)
    return obj


class PPOTrainerV2:
    """Clipped PPO optimizer + atomic checkpoint manager for HolobotNetV2."""

    def __init__(
        self,
        model: HolobotNetV2 | None = None,
        lr: float = 3e-4,
        clip_eps: float = 0.2,
        vf_coef: float = 0.5,
        ent_coef: float = 0.01,
        max_grad_norm: float = 0.5,
        target_kl: float = 0.03,
        ema_decay: float = 0.0,
        seed: int = 42,
        device: torch.device | str = 'cpu',
    ):
        torch.manual_seed(seed)
        self.device = resolve_device(device)
        self.seed = seed
        self.model = (model or HolobotNetV2()).to(self.device)
        self.model.eval()
        self.base_lr = lr
        self.clip_eps = clip_eps
        self.vf_coef = vf_coef
        self.ent_coef = ent_coef
        self.max_grad_norm = max_grad_norm
        self.target_kl = target_kl
        self.ema_decay = 0.0
        self.ema_model: HolobotNetV2 | None = None
        if ema_decay and float(ema_decay) > 0.0:
            self.enable_ema(float(ema_decay))
        self.optimizer = torch.optim.AdamW(self.model.parameters(), lr=lr, weight_decay=1e-4)
        self.rng = np.random.default_rng(seed)
        self.matches = 0
        self.updates = 0
        self.active_decks: list[str] = []
        self.scheduler_state: dict[str, Any] = {}

    def enable_ema(self, decay: float) -> None:
        """Enable or update Polyak EMA shadow weights (initialized from model if not yet present)."""
        d = max(0.0, min(0.9999, float(decay)))
        self.ema_decay = d
        if d > 0.0 and self.ema_model is None:
            ema = HolobotNetV2(**self.model.config).to(self.device)
            ema.load_state_dict(self.model.state_dict())
            ema.eval()
            for p in ema.parameters():
                p.requires_grad_(False)
            self.ema_model = ema

    @property
    def eval_model(self) -> HolobotNetV2:
        if self.ema_model is not None and self.ema_decay > 0.0:
            return self.ema_model
        return self.model

    def update_ema(self) -> None:
        if self.ema_model is None or self.ema_decay <= 0.0:
            return
        d = self.ema_decay
        with torch.no_grad():
            for p_ema, p in zip(self.ema_model.parameters(), self.model.parameters()):
                p_ema.mul_(d).add_(p.detach(), alpha=1.0 - d)
            for b_ema, b in zip(self.ema_model.buffers(), self.model.buffers()):
                b_ema.copy_(b.detach())

    def set_lr(self, lr: float) -> None:
        for pg in self.optimizer.param_groups:
            pg['lr'] = lr

    def update(
        self,
        transitions: list[tuple[EncodedStep, int, float, float, float]],
        epochs: int = 4,
        minibatch_size: int = 256,
    ) -> dict[str, float]:
        if not transitions:
            return {'loss': 0.0, 'policy_loss': 0.0, 'value_loss': 0.0, 'entropy': 0.0, 'kl': 0.0}
        # Normalize advantages across the rollout batch (preserving optional per-step ent_scale)
        raw_advs = np.asarray([t[4] for t in transitions], dtype=np.float32)
        mean_a, std_a = float(raw_advs.mean()), float(raw_advs.std()) + 1e-8
        normed = [
            (t[0], t[1], t[2], t[3], (t[4] - mean_a) / std_a, float(t[5]) if len(t) >= 6 else 1.0)
            for t in transitions
        ]

        n = len(normed)
        p_losses, v_losses, ents, kls, tot_losses = [], [], [], [], []

        for _ in range(epochs):
            perm = self.rng.permutation(n)
            epoch_kls = []
            for start in range(0, n, minibatch_size):
                idx = perm[start:start + minibatch_size]
                mb = collate_transitions([normed[int(i)] for i in idx], device=self.device)

                logits, values = self.model(
                    mb['entity_feats'], mb['entity_buckets'], mb['entity_pad_mask'],
                    mb['cand_kinds'], mb['cand_srcs'], mb['cand_dsts'],
                    mb['cand_ctxs'], mb['cand_valid_mask'],
                )
                log_probs = F.log_softmax(logits, dim=-1)
                probs = log_probs.exp()
                # Zero out masked candidate entropy terms cleanly; apply optional per-deck ent_scales for lagging decks
                safe_lp = torch.where(mb['cand_valid_mask'], log_probs, torch.zeros_like(log_probs))
                safe_p = torch.where(mb['cand_valid_mask'], probs, torch.zeros_like(probs))
                step_ent = -(safe_p * safe_lp).sum(dim=-1)
                entropy = step_ent.mean()
                weighted_entropy = (step_ent * mb['ent_scales']).mean()

                chosen_lp = log_probs.gather(1, mb['actions'].unsqueeze(1)).squeeze(1)
                log_ratio = chosen_lp - mb['old_logps']
                ratio = log_ratio.exp()
                approx_kl = ((ratio - 1.0) - log_ratio).mean()

                adv = mb['advs']
                surr1 = ratio * adv
                surr2 = torch.clamp(ratio, 1.0 - self.clip_eps, 1.0 + self.clip_eps) * adv
                policy_loss = -torch.min(surr1, surr2).mean()
                value_loss = 0.5 * F.mse_loss(values, mb['returns'])
                loss = policy_loss + self.vf_coef * value_loss - self.ent_coef * weighted_entropy

                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(self.model.parameters(), self.max_grad_norm)
                self.optimizer.step()
                self.updates += 1

                p_losses.append(float(policy_loss.item()))
                v_losses.append(float(value_loss.item()))
                ents.append(float(entropy.item()))
                kls.append(float(approx_kl.item()))
                epoch_kls.append(float(approx_kl.item()))
                tot_losses.append(float(loss.item()))

            if self.target_kl and np.mean(epoch_kls) > 1.5 * self.target_kl:
                break

        self.update_ema()

        return dict(
            loss=round(float(np.mean(tot_losses)), 5),
            policy_loss=round(float(np.mean(p_losses)), 5),
            value_loss=round(float(np.mean(v_losses)), 5),
            entropy=round(float(np.mean(ents)), 5),
            kl=round(float(np.mean(kls)), 5),
        )

    def save(
        self,
        path: Path | str,
        extra_meta: dict[str, Any] | None = None,
        use_ema_weights: bool = False,
    ) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        src_model = self.eval_model if use_ema_weights else self.model
        payload = dict(
            schema=SCHEMA_V2,
            config=self.model.config,
            model_state={k: v.detach().cpu() for k, v in src_model.state_dict().items()},
            optimizer_state=_state_to_cpu(self.optimizer.state_dict()),
            seed=self.seed,
            base_lr=self.base_lr,
            matches=self.matches,
            updates=self.updates,
            rng_state=self.rng.bit_generator.state,
            active_decks=list(self.active_decks),
            scheduler_state=dict(self.scheduler_state),
            extra_meta=extra_meta or {},
        )
        if not use_ema_weights and self.ema_model is not None and self.ema_decay > 0.0:
            payload['ema_decay'] = self.ema_decay
            payload['ema_model_state'] = {k: v.detach().cpu() for k, v in self.ema_model.state_dict().items()}
        with NamedTemporaryFile(dir=path.parent, delete=False, suffix='.tmp') as tmp:
            tmp_path = Path(tmp.name)
        try:
            torch.save(payload, tmp_path)
            os.replace(tmp_path, path)
        finally:
            tmp_path.unlink(missing_ok=True)

    @classmethod
    def load(cls, path: Path | str, device: torch.device | str = 'cpu') -> 'PPOTrainerV2':
        resolved = resolve_device(device)
        ckpt = torch.load(Path(path), map_location='cpu', weights_only=False)
        if ckpt.get('schema') != SCHEMA_V2:
            raise ValueError(f"Unsupported checkpoint schema: {ckpt.get('schema')!r}")
        net = HolobotNetV2(**ckpt['config'])
        net.load_state_dict(ckpt['model_state'])
        trainer = cls(model=net, lr=ckpt.get('base_lr', 3e-4), seed=ckpt.get('seed', 42), device=resolved)
        if 'optimizer_state' in ckpt:
            trainer.optimizer.load_state_dict(ckpt['optimizer_state'])
        trainer.matches = int(ckpt.get('matches', 0))
        trainer.updates = int(ckpt.get('updates', 0))
        if 'rng_state' in ckpt:
            trainer.rng.bit_generator.state = ckpt['rng_state']
        trainer.active_decks = list(ckpt.get('active_decks', []))
        trainer.scheduler_state = dict(ckpt.get('scheduler_state') or {})
        if 'ema_model_state' in ckpt:
            ema = HolobotNetV2(**ckpt['config']).to(resolved)
            ema.load_state_dict(ckpt['ema_model_state'])
            ema.eval()
            for p in ema.parameters():
                p.requires_grad_(False)
            trainer.ema_model = ema
            trainer.ema_decay = float(ckpt.get('ema_decay', 0.0))
        return trainer


class FrozenV2Bot:
    """Greedy or stochastic policy adapter playing any hOCG deck using HolobotNetV2."""

    def __init__(self, model: HolobotNetV2, db: CardFeatureDB | None = None, greedy: bool = True):
        self.model = model
        self.model.eval()
        self.db = db or get_card_feature_db()
        self.greedy = greedy

    @classmethod
    def from_checkpoint(
        cls,
        path: Path | str,
        catalog=None,
        greedy: bool = True,
        db: CardFeatureDB | None = None,
    ) -> 'FrozenV2Bot':
        ckpt = torch.load(Path(path), map_location='cpu', weights_only=False)
        if ckpt.get('schema') != SCHEMA_V2:
            raise ValueError(f"Expected {SCHEMA_V2}, got {ckpt.get('schema')!r}")
        net = HolobotNetV2(**ckpt['config'])
        net.load_state_dict(ckpt['model_state'])
        net.eval()
        return cls(net, db=(db if db is not None else get_card_feature_db(catalog)), greedy=greedy)

    def choose(self, view: dict[str, Any], actions: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
        first = actions[0]
        pid = view['current_player_id']
        if first['type'] == 'choose_first':
            return next((a for a in actions if a['first_player_id'] == pid), first), ''
        if len(actions) == 1 and first.get('step', first['type']) not in ('choose_penalty', 'look_and_order', 'baton_pass'):
            return first, ''
        session = DecisionSession(view, actions, db=self.db)
        while session.final_action is None:
            step = session.current_encoded
            idx, _, _ = self.model.act_single(step, greedy=self.greedy)
            session.choose_candidate(idx)
        return session.final_action, ''
