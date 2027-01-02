"""Multi-worker PFSP League PPO Trainer and Evaluator for HolobotNet-v2.

Supports continuous training while adding new hOCG decks (Start01 -> hBP10+):
- Zero tensor-shape changes when new decks or cards are added to the pool
- Persistent parallel CPU rollout workers (1 BLAS/Torch thread per worker)
- Prioritized Fictitious Self-Play (PFSP) historical league + Anchor bots + 2x warmup
  sampling for newly added decks to prevent catastrophic forgetting
- Direct head-to-head evaluation against frozen Start01 Rule Bots AND PPO-v1 (5.48M)
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import time
from typing import Any

for _var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_var, '1')

import numpy as np
import torch

from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.deck_validator import validate_and_prepare_deck
import engine.expansion_effects  # noqa: F401
from engine.game import Game
from engine.player_side import PlayerSide
from engine.validation import check_invariants, inventory
from examples.azki_policy import AzkiPolicy
from examples.ppo_policy import PPOPolicy
from examples.sora_transfer_policy import SoraTransferPolicy
from rl.pilot import summarize
from rl.train import TRAIN_BASE, training_lock
from rl_v2.card_encoder import CardFeatureDB, get_card_feature_db
from rl_v2.encoding import DecisionSession
from rl_v2.heuristic_bot import GenericHeuristicPolicy
from rl_v2.network import FrozenV2Bot, HolobotNetV2, PPOTrainerV2, compute_gae, resolve_device


def _apply_process_priority(priority: str = 'below_normal') -> None:
    """Lower Windows/POSIX process scheduling priority so desktop apps (Chrome/YouTube) stay snappy."""
    mode = (priority or 'below_normal').strip().lower()
    if mode == 'normal':
        return
    try:
        if os.name == 'nt':
            import ctypes
            BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            IDLE_PRIORITY_CLASS = 0x00000040
            cls_flag = IDLE_PRIORITY_CLASS if mode == 'idle' else BELOW_NORMAL_PRIORITY_CLASS
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(handle, cls_flag)
        else:
            os.nice(10 if mode == 'idle' else 5)
    except Exception:
        pass


class DeckRegistry:
    """Loads and instantiates arbitrary pairs of validated hOCG decks."""

    def __init__(self, data_dirs: list[Path] | tuple[Path, ...] = (DEFAULT_DATA_DIR,)):
        self.catalogs: dict[str, CardCatalog] = {}
        self.decks: dict[str, tuple[CardCatalog, dict[str, Any]]] = {}
        self.db = CardFeatureDB()
        for ddir in data_dirs:
            ddir = Path(ddir)
            effects_ok = (ddir == DEFAULT_DATA_DIR) or (ddir / 'bindings.json').is_file()
            cat = CardCatalog.load(ddir, effects_enabled=(ddir == DEFAULT_DATA_DIR and effects_ok))
            self.catalogs[cat.dataset_id] = cat
            self.db.register_catalog(cat)
            decks_folder = ddir / 'decks'
            if decks_folder.is_dir():
                for dpath in sorted(decks_folder.glob('*.json')):
                    doc = cat.load_deck(dpath)
                    name = dpath.stem
                    self.decks[name] = (cat, doc)

    @property
    def deck_names(self) -> tuple[str, ...]:
        # Canonical order: Sora ('A') first, AZKi ('B') second when Start01 is present, then alphabetical.
        names = list(self.decks)
        order = []
        for pref in ('start01_sora', 'start01_azki'):
            if pref in names:
                order.append(pref)
                names.remove(pref)
        order.extend(sorted(names))
        return tuple(order)

    def make_side(self, player_id: str, deck_name: str) -> tuple[PlayerSide, CardCatalog]:
        cat, doc = self.decks[deck_name]
        oshi, main, cheers, valid, errors = validate_and_prepare_deck(doc, catalog=cat)
        if not valid:
            raise ValueError(f'Invalid deck {deck_name}: {errors}')
        side = PlayerSide(player_id, doc.get('name', deck_name), oshi, main, cheers)
        return side, cat

    def make_match_game(self, seed: int, deck_a: str, deck_b: str) -> Game:
        side_a, _ = self.make_side('A', deck_a)
        side_b, _ = self.make_side('B', deck_b)
        mode = 'start01' if (deck_a.startswith('start01_') and deck_b.startswith('start01_')) else 'full'
        return Game(side_a, side_b, seed=seed, rules_mode=mode)

    def anchor_bot_for(self, deck_name: str):
        cat, doc = self.decks[deck_name]
        oshi_id = doc['oshi']['card_id']
        if oshi_id == 'hSD01-001':
            return SoraTransferPolicy(cat)
        if oshi_id == 'hSD01-002':
            return AzkiPolicy(cat)
        return GenericHeuristicPolicy(cat)


def play_episode_v2(
    registry: DeckRegistry,
    learner_net: HolobotNetV2,
    spec: dict[str, Any],
    opponent_bot: Any,
    greedy_learner: bool = False,
    audit: bool = False,
) -> tuple[list[Any], dict[str, Any]]:
    """Simulate one full match and return (gae_transitions, match_info)."""
    seed = int(spec['seed'])
    deck_a = spec['deck_a']
    deck_b = spec['deck_b']
    seat = spec['seat']
    first = spec['first']
    rng = np.random.default_rng(int(spec.get('rng_seed', seed)))

    game = registry.make_match_game(seed, deck_a, deck_b)
    orig = inventory(game) if audit else None
    game.start()

    raw_steps = []
    engine_actions = 0
    decisions = 0

    while not game.game_over:
        pid = game.current_player_id
        legal = game.legal_actions(pid)
        if legal[0]['type'] == 'choose_first':
            chosen = next(a for a in legal if a['first_player_id'] == first)
            game.apply_action(pid, chosen)
            engine_actions += 1
            continue

        descriptor = legal[0].get('step', legal[0]['type']) in ('choose_penalty', 'look_and_order', 'baton_pass')
        if len(legal) == 1 and not descriptor:
            game.apply_action(pid, legal[0])
            engine_actions += 1
            continue

        view = game.observation_for(pid)
        if pid != seat:
            act, _ = opponent_bot.choose(view, legal)
            game.apply_action(pid, act)
            engine_actions += 1
        else:
            session = DecisionSession(view, legal, db=registry.db)
            while session.final_action is None:
                enc = session.current_encoded
                idx, logp, val = learner_net.act_single(enc, rng=rng, greedy=greedy_learner)
                raw_steps.append([enc, idx, logp, val, 0.0])
                decisions += 1
                session.choose_candidate(idx)
            game.apply_action(pid, session.final_action)
            engine_actions += 1

        if engine_actions > 4000:
            raise RuntimeError(f'Engine action bound exceeded on seed {seed} ({deck_a} vs {deck_b})')

    if audit:
        check_invariants(game, orig)

    winner = game.winner
    reward = 0.0 if winner == 'Draw' else (1.0 if winner == seat else -1.0)
    if raw_steps:
        raw_steps[-1][4] = reward
    ent_scale = float(spec.get('ent_scale', 1.0))
    if raw_steps and not greedy_learner:
        gae = compute_gae([tuple(r) for r in raw_steps])
        transitions = [(*tr, ent_scale) for tr in gae] if ent_scale != 1.0 else gae
    else:
        transitions = []

    info = dict(
        seed=seed,
        deck_a=deck_a,
        deck_b=deck_b,
        seat=seat,
        first=first,
        opponent=spec.get('opp_tag', 'anchor'),
        winner=winner,
        reason=game.end_reason,
        turns=game.current_turn,
        decisions=decisions,
        engine_actions=engine_actions,
        reward=reward,
    )
    return transitions, info


# --- Persistent Multiprocessing Worker Globals ---
_W_REG: DeckRegistry | None = None
_W_NET: HolobotNetV2 | None = None
_W_EMA_NET: HolobotNetV2 | None = None
_W_HIST_CACHE: dict[str, FrozenV2Bot] = {}
_W_PPO_V1: PPOPolicy | None = None


def _worker_init(data_dirs_str: list[str], net_config: dict[str, Any], priority: str = 'below_normal') -> None:
    global _W_REG, _W_NET, _W_EMA_NET, _W_HIST_CACHE
    _apply_process_priority(priority)
    torch.set_num_threads(1)
    _W_REG = DeckRegistry([Path(p) for p in data_dirs_str])
    _W_NET = HolobotNetV2(**net_config)
    _W_NET.eval()
    _W_EMA_NET = HolobotNetV2(**net_config)
    _W_EMA_NET.eval()
    _W_HIST_CACHE = {}


def _worker_run_chunk(payload: tuple):
    global _W_PPO_V1
    if len(payload) == 5:
        state_dict, specs, greedy, audit, ema_state_dict = payload
    else:
        state_dict, specs, greedy, audit = payload
        ema_state_dict = None
    _W_NET.load_state_dict(state_dict)
    _W_NET.eval()
    greedy_opp_net = _W_NET
    if ema_state_dict is not None and _W_EMA_NET is not None:
        _W_EMA_NET.load_state_dict(ema_state_dict)
        _W_EMA_NET.eval()
        greedy_opp_net = _W_EMA_NET

    all_trans = []
    infos = []
    for sp in specs:
        opp_kind = sp['opp_kind']
        opp_deck = sp['deck_b'] if sp['seat'] == 'A' else sp['deck_a']
        if opp_kind == 'anchor':
            opp_bot = _W_REG.anchor_bot_for(opp_deck)
        elif opp_kind == 'self':
            opp_bot = FrozenV2Bot(_W_NET, db=_W_REG.db, greedy=False)
        elif opp_kind == 'self_greedy':
            opp_bot = FrozenV2Bot(greedy_opp_net, db=_W_REG.db, greedy=True)
        elif opp_kind == 'ppo_v1':
            if _W_PPO_V1 is None:
                cat, _ = _W_REG.decks['start01_sora']
                _W_PPO_V1 = PPOPolicy(cat)
            opp_bot = _W_PPO_V1
        elif opp_kind == 'history':
            cpath = sp['opp_ckpt']
            if cpath not in _W_HIST_CACHE:
                if len(_W_HIST_CACHE) >= 12:
                    _W_HIST_CACHE.pop(next(iter(_W_HIST_CACHE)))
                _W_HIST_CACHE[cpath] = FrozenV2Bot.from_checkpoint(cpath, greedy=True, db=_W_REG.db)
            opp_bot = _W_HIST_CACHE[cpath]
        else:
            raise ValueError(f'Unknown opponent kind: {opp_kind}')

        tr, inf = play_episode_v2(_W_REG, _W_NET, sp, opp_bot, greedy_learner=greedy, audit=audit)
        all_trans.extend(tr)
        infos.append(inf)
    return all_trans, infos


class PFSPLeagueScheduler:
    """Samples tier-matched multi-deck deals (including mirrors) and PFSP opponents."""

    def __init__(
        self,
        deck_names: tuple[str, ...],
        rng: np.random.Generator,
        start01_ratio: float | None = None,
        mirror_prob: float = 0.25,
        weak_deck_focus: float = 0.0,
    ):
        self.deck_names = deck_names
        self.rng = rng
        self.start01_decks: tuple[str, ...] = tuple(d for d in deck_names if d.startswith('start01_'))
        self.constructed_decks: tuple[str, ...] = tuple(d for d in deck_names if not d.startswith('start01_'))

        if self.start01_decks and self.constructed_decks:
            self.start01_ratio = 0.20 if start01_ratio is None else max(0.0, min(1.0, float(start01_ratio)))
        elif self.start01_decks:
            self.start01_ratio = 1.0
        else:
            self.start01_ratio = 0.0
        self.mirror_prob = max(0.0, min(1.0, float(mirror_prob)))
        self.weak_deck_focus = max(0.0, float(weak_deck_focus))

        self.deck_play_counts: dict[str, int] = {d: 0 for d in deck_names}
        self.history_ckpts: list[str] = []
        self.constructed_history_ckpts: list[str] = []
        self.champion_ckpts: list[str] = []
        self.pinned_baseline_ckpt: str | None = None
        self.ema_winrate: dict[str, float] = {}
        self.eval_anchor_wr: dict[str, float] = {}
        self.eval_base_wr: dict[str, float] = {}
        self.phase1_start_matches: int | None = None

    def state_dict(self) -> dict[str, Any]:
        return dict(
            deck_play_counts=dict(self.deck_play_counts),
            ema_winrate=dict(self.ema_winrate),
            eval_anchor_wr=dict(self.eval_anchor_wr),
            eval_base_wr=dict(self.eval_base_wr),
            phase1_start_matches=self.phase1_start_matches,
        )

    def load_state_dict(
        self,
        state: dict[str, Any] | None,
        legacy_matches: int = 0,
        legacy_decks: tuple[str, ...] = (),
    ) -> None:
        if state:
            for d, cnt in (state.get('deck_play_counts') or {}).items():
                self.deck_play_counts[d] = int(cnt)
            for k, wr in (state.get('ema_winrate') or {}).items():
                self.ema_winrate[k] = float(wr)
            for d, wr in (state.get('eval_anchor_wr') or {}).items():
                self.eval_anchor_wr[d] = float(wr)
            for d, wr in (state.get('eval_base_wr') or {}).items():
                self.eval_base_wr[d] = float(wr)
            if state.get('phase1_start_matches') is not None:
                self.phase1_start_matches = int(state['phase1_start_matches'])
        elif legacy_matches > 0 and legacy_decks:
            per_deck = int(legacy_matches) // max(1, len(legacy_decks))
            for d in legacy_decks:
                self.deck_play_counts[d] = per_deck
        for d in self.deck_names:
            self.deck_play_counts.setdefault(d, 0)

    def register_history(self, ckpt_path: Path, is_constructed: bool = False) -> None:
        p = str(ckpt_path.resolve())
        if p not in self.history_ckpts:
            self.history_ckpts.append(p)
        if is_constructed and p not in self.constructed_history_ckpts:
            self.constructed_history_ckpts.append(p)

    def register_champion(self, ckpt_path: Path, max_champions: int = 3) -> None:
        """Pin an all-time top-performing checkpoint into the active PFSP pool so no deck can regress below it."""
        p = str(ckpt_path.resolve())
        if p in self.champion_ckpts:
            self.champion_ckpts.remove(p)
        self.champion_ckpts.append(p)
        if len(self.champion_ckpts) > max_champions:
            self.champion_ckpts = self.champion_ckpts[-max_champions:]

    def record_outcomes(self, infos: list[dict[str, Any]]) -> None:
        for inf in infos:
            learner_deck = inf['deck_a'] if inf['seat'] == 'A' else inf['deck_b']
            self.deck_play_counts[learner_deck] = self.deck_play_counts.get(learner_deck, 0) + 1
            key = f"{learner_deck}|{inf['opponent']}"
            win = 1.0 if inf['reward'] > 0 else (0.5 if inf['reward'] == 0 else 0.0)
            old = self.ema_winrate.get(key, 0.5)
            self.ema_winrate[key] = 0.95 * old + 0.05 * win
            if inf['deck_a'] == inf['deck_b']:
                mkey = f"{learner_deck}|mirror_{inf['opponent']}"
                mold = self.ema_winrate.get(mkey, 0.5)
                self.ema_winrate[mkey] = 0.95 * mold + 0.05 * win

    def update_eval_anchor_wr(self, per_deck: dict[str, Any]) -> None:
        """Sync unbiased greedy validation vs-Heuristic per-deck winrates into weak-deck targeting."""
        for dk, stats in (per_deck or {}).items():
            if isinstance(stats, dict) and stats.get('games', 0) > 0:
                wr = float(stats['wins']) / float(stats['games'])
                prev = self.eval_anchor_wr.get(dk)
                self.eval_anchor_wr[dk] = wr if prev is None else (0.5 * prev + 0.5 * wr)

    def constructed_anchor_prob(self, d_a: str, d_b: str) -> float:
        """Anneal anchor-bot sparring on constructed decks: 50% -> 15% (65-80% WR), then 15% -> 8% (85-95% WR)."""
        min_plays = min(self.deck_play_counts.get(d_a, 0), self.deck_play_counts.get(d_b, 0))
        if min_plays < 10_000:
            return 0.50
        wr = float(np.mean([
            self.ema_winrate.get(f'{d_a}|anchor', 0.5),
            self.ema_winrate.get(f'{d_b}|anchor', 0.5),
        ]))
        if wr <= 0.65:
            return 0.50
        if wr <= 0.80:
            frac = (wr - 0.65) / 0.15
            return 0.50 - 0.35 * frac
        if wr <= 0.85:
            return 0.10
        if wr >= 0.95:
            return 0.05
        frac = (wr - 0.85) / 0.10
        return 0.10 - 0.05 * frac

    def _active_pfsp_pool(self, is_constructed: bool) -> list[str]:
        if is_constructed:
            if self.constructed_history_ckpts:
                ch = self.constructed_history_ckpts
                pinned: list[str] = []
                if self.pinned_baseline_ckpt:
                    pinned.append(self.pinned_baseline_ckpt)
                for c in self.champion_ckpts:
                    if c not in pinned:
                        pinned.append(c)
                if len(ch) <= 24:
                    pool = list(ch)
                    for p in pinned:
                        if p not in pool:
                            pool.append(p)
                    return pool
                # Keep pinned baseline + top-3 champions permanently inside the 24-slot PFSP pool,
                # alongside recent snapshots and 6 evenly-spaced older anchors to prevent self-play echo & drift.
                recent_n = 18
                extra_pinned = [c for c in pinned if c not in ch[-recent_n:]]
                if extra_pinned:
                    recent_n = max(12, 18 - len(extra_pinned))
                    extra_pinned = [c for c in pinned if c not in ch[-recent_n:]]
                recent = ch[-recent_n:]
                older = [c for c in ch[:-recent_n] if c not in extra_pinned]
                mid_start = len(older) // 2 if len(older) >= 24 else 0
                cand_older = older[mid_start:]
                step = max(1, len(cand_older) // 6)
                anchors = [cand_older[i] for i in range(0, len(cand_older), step)][:6]
                return anchors + extra_pinned + recent
            if self.pinned_baseline_ckpt:
                return [self.pinned_baseline_ckpt]
            return [self.history_ckpts[-1]] if self.history_ckpts else []
        if len(self.history_ckpts) <= 24:
            return list(self.history_ckpts)
        # Keep the 20 most recent + 4 evenly spaced older anchors so PFSP stays sharp & fast
        older = self.history_ckpts[:-20]
        step = max(1, len(older) // 4)
        anchors = [older[i] for i in range(0, len(older), step)][:4]
        return anchors + self.history_ckpts[-20:]

    def _sample_pfsp_checkpoint(self, pool: list[str], d_a: str, d_b: str) -> tuple[str, str]:
        pfsp_w = []
        for hp in pool:
            tag = f'history:{Path(hp).stem}'
            wr = float(np.mean([self.ema_winrate.get(f'{d}|{tag}', 0.5) for d in (d_a, d_b)]))
            pfsp_w.append((1.0 - wr) ** 2 + 0.05)
        pfsp_arr = np.asarray(pfsp_w, dtype=np.float64)
        pfsp_arr /= pfsp_arr.sum()
        chosen_hp = pool[int(self.rng.choice(len(pool), p=pfsp_arr))]
        return chosen_hp, f'history:{Path(chosen_hp).stem}'

    def update_eval_base_wr(self, per_deck_eval: dict[str, Any]) -> None:
        """Sync per-deck winrate vs the frozen RL baseline into weak_deck_focus."""
        for d, stats in (per_deck_eval or {}).items():
            if not isinstance(stats, dict) or not stats.get('games'):
                continue
            wr = float(stats['wins']) / float(stats['games'])
            prev = self.eval_base_wr.get(d)
            self.eval_base_wr[d] = wr if prev is None else (0.65 * prev + 0.35 * wr)

    def deck_deficit(self, deck: str) -> float:
        """Unbiased lag score for a mature constructed deck using eval vs-Heuristic + eval vs-Baseline + mirror-only self-play."""
        if self.weak_deck_focus <= 0.0 or self.deck_play_counts.get(deck, 0) < 10_000:
            return 0.0
        a_wr = self.eval_anchor_wr.get(deck, self.ema_winrate.get(f'{deck}|anchor', 0.85))
        b_wr = self.eval_base_wr.get(deck, 0.52)
        # Use mirror-only self/self_greedy EMA when available so cross-deck matchup asymmetry never contaminates deficit
        ms_wr = self.ema_winrate.get(f'{deck}|mirror_self', 0.50)
        msg_wr = self.ema_winrate.get(f'{deck}|mirror_self_greedy', 0.45)
        return (
            max(0.0, 0.92 - a_wr)
            + max(0.0, 0.52 - b_wr)
            + 0.5 * max(0.0, 0.50 - ms_wr)
            + 0.5 * max(0.0, 0.45 - msg_wr)
        )

    def deck_ent_scale(self, deck: str) -> float:
        """Gentle per-deck entropy nudge (capped at 1.08x) so mature decks get extra reps without noisy drift."""
        if deck.startswith('start01_'):
            return 1.0
        deficit = self.deck_deficit(deck)
        if deficit <= 0.0:
            return 1.0
        return round(min(1.08, 1.0 + self.weak_deck_focus * deficit * 0.4), 3)

    def constructed_mirror_prob(self, deck: str) -> float:
        """Boost mirror sparring for lagging decks (up to 0.55) so PPO gets clean same-deck strategy contrast."""
        deficit = self.deck_deficit(deck)
        if deficit <= 0.0:
            return self.mirror_prob
        boost = 0.30 * min(1.0, self.weak_deck_focus * deficit * 2.0)
        return min(0.55, self.mirror_prob + boost)

    def constructed_deck_weights(self) -> np.ndarray:
        c_decks = list(self.constructed_decks)
        weights = []
        for d in c_decks:
            plays = self.deck_play_counts.get(d, 0)
            w = 2.0 if plays < 50_000 else 1.0
            deficit = self.deck_deficit(d)
            if deficit > 0.0:
                w *= min(2.2, 1.0 + self.weak_deck_focus * deficit * 2.5)
            weights.append(w)
        arr = np.asarray(weights, dtype=np.float64)
        arr /= arr.sum()
        return arr

    def sample_rollout_specs(self, start_match: int, batch_matches: int) -> list[dict[str, Any]]:
        assert batch_matches % 4 == 0, 'batch_matches must be a multiple of 4 paired conditions'
        specs = []

        for g in range(batch_matches // 4):
            deal_seed = TRAIN_BASE + (start_match + g * 4) // 4
            use_start01 = (
                bool(self.start01_decks)
                and (not self.constructed_decks or float(self.rng.random()) < self.start01_ratio)
            )

            if use_start01:
                if {'start01_sora', 'start01_azki'}.issubset(self.start01_decks):
                    d_a, d_b = 'start01_sora', 'start01_azki'
                else:
                    d_a = self.start01_decks[int(self.rng.integers(0, len(self.start01_decks)))]
                    d_b = self.start01_decks[int(self.rng.integers(0, len(self.start01_decks)))]
                is_constructed_match = False
            else:
                c_decks = list(self.constructed_decks)
                c_weights = self.constructed_deck_weights()
                idx_a = int(self.rng.choice(len(c_decks), p=c_weights))
                d_a = c_decks[idx_a]
                if len(c_decks) == 1 or float(self.rng.random()) < self.constructed_mirror_prob(d_a):
                    d_b = d_a
                else:
                    rem_idx = [i for i in range(len(c_decks)) if i != idx_a]
                    rem_w = np.asarray([c_weights[i] for i in rem_idx], dtype=np.float64)
                    rem_w /= rem_w.sum()
                    d_b = c_decks[rem_idx[int(self.rng.choice(len(rem_idx), p=rem_w))]]
                is_constructed_match = True

            is_start01_pair = ({d_a, d_b} == {'start01_sora', 'start01_azki'})
            pfsp_pool = self._active_pfsp_pool(is_constructed_match)
            r = float(self.rng.random())

            if not is_constructed_match:
                if not pfsp_pool:
                    if is_start01_pair and r < 0.15:
                        opp_kind, opp_ckpt, opp_tag = 'ppo_v1', '', 'ppo_v1'
                    elif r < 0.65:
                        opp_kind, opp_ckpt, opp_tag = 'anchor', '', 'anchor'
                    else:
                        opp_kind, opp_ckpt, opp_tag = 'self', '', 'self'
                else:
                    if is_start01_pair and r < 0.15:
                        opp_kind, opp_ckpt, opp_tag = 'ppo_v1', '', 'ppo_v1'
                    elif r < 0.50:
                        opp_kind, opp_ckpt, opp_tag = 'anchor', '', 'anchor'
                    elif r < 0.78:
                        opp_kind, opp_ckpt, opp_tag = 'self', '', 'self'
                    else:
                        chosen_hp, opp_tag = self._sample_pfsp_checkpoint(pfsp_pool, d_a, d_b)
                        opp_kind, opp_ckpt = 'history', chosen_hp
            else:
                anchor_p = self.constructed_anchor_prob(d_a, d_b)
                rem_p = 1.0 - anchor_p
                if not pfsp_pool:
                    if r < anchor_p:
                        opp_kind, opp_ckpt, opp_tag = 'anchor', '', 'anchor'
                    else:
                        opp_kind, opp_ckpt, opp_tag = 'self', '', 'self'
                else:
                    greedy_cutoff = anchor_p + rem_p * 0.25
                    self_cutoff = anchor_p + rem_p * 0.50
                    if r < anchor_p:
                        opp_kind, opp_ckpt, opp_tag = 'anchor', '', 'anchor'
                    elif r < greedy_cutoff:
                        opp_kind, opp_ckpt, opp_tag = 'self_greedy', '', 'self_greedy'
                    elif r < self_cutoff:
                        opp_kind, opp_ckpt, opp_tag = 'self', '', 'self'
                    else:
                        chosen_hp, opp_tag = self._sample_pfsp_checkpoint(pfsp_pool, d_a, d_b)
                        opp_kind, opp_ckpt = 'history', chosen_hp

            for cond_i, (seat, first) in enumerate((('A', 'A'), ('A', 'B'), ('B', 'A'), ('B', 'B'))):
                learner_deck = d_a if seat == 'A' else d_b
                specs.append(dict(
                    seed=deal_seed,
                    deck_a=d_a,
                    deck_b=d_b,
                    seat=seat,
                    first=first,
                    opp_kind=opp_kind,
                    opp_ckpt=opp_ckpt,
                    opp_tag=opp_tag,
                    ent_scale=self.deck_ent_scale(learner_deck),
                    rng_seed=int(self.rng.integers(1, 2**31 - 1)),
                ))
        return specs


def evaluate_start01_v2(
    model: HolobotNetV2,
    registry: DeckRegistry,
    games: int = 100,
    final: bool = False,
    opponent: str = 'anchor',
    executor: ProcessPoolExecutor | None = None,
    workers: int = 1,
) -> dict[str, Any]:
    """Evaluate HolobotNetV2 greedily on paired Start01 deals vs Rule Bots or PPO-v1 (5.48M)."""
    assert games % 4 == 0
    base_seed = 500_000 if final else 100_000
    specs = []
    for i in range(games):
        deal = base_seed + i // 4
        seat = ('A', 'B')[(i // 2) % 2]
        first = ('A', 'B')[i % 2]
        specs.append(dict(
            seed=deal,
            deck_a='start01_sora',
            deck_b='start01_azki',
            seat=seat,
            first=first,
            opp_kind=opponent,
            opp_ckpt='',
            opp_tag=opponent,
            rng_seed=deal * 17 + i,
        ))

    state_cpu = {k: v.cpu() for k, v in model.state_dict().items()}
    if executor is not None and workers > 1:
        chunks = [list(c) for c in np.array_split(specs, min(workers, len(specs))) if len(c)]
        futures = [executor.submit(_worker_run_chunk, (state_cpu, ch, True, True)) for ch in chunks]
        infos = []
        for fut in futures:
            _, inf = fut.result()
            infos.extend(inf)
    else:
        infos = []
        cat_sora, _ = registry.decks['start01_sora']
        ppo_v1 = PPOPolicy(cat_sora) if opponent == 'ppo_v1' else None
        for sp in specs:
            opp_deck = sp['deck_b'] if sp['seat'] == 'A' else sp['deck_a']
            opp_bot = ppo_v1 if opponent == 'ppo_v1' else registry.anchor_bot_for(opp_deck)
            _, inf = play_episode_v2(registry, model, sp, opp_bot, greedy_learner=True, audit=True)
            infos.append(inf)

    summary = summarize(infos)
    total_wins = sum(v['wins'] for v in summary.values())
    return dict(
        opponent=opponent,
        split='final' if final else 'validation',
        base_seed=base_seed,
        games=games,
        total_wins=total_wins,
        summary=summary,
        matches=infos,
    )


def evaluate_expansion_v2(
    model: HolobotNetV2,
    registry: DeckRegistry,
    total_games: int = 80,
    opponent: str = 'anchor',
    baseline_ckpt: Path | None = None,
    executor: ProcessPoolExecutor | None = None,
    workers: int = 1,
) -> dict[str, Any]:
    """Evaluate HolobotNetV2 greedily on paired Constructed matchups vs Heuristic or Frozen Baseline."""
    c_decks = [d for d in registry.deck_names if not d.startswith('start01_')]
    if not c_decks:
        return dict(opponent=opponent, games=0, total_wins=0, winrate=0.0, per_deck={}, summary={})

    pairs: list[tuple[str, str]] = []
    if len(c_decks) == 1:
        pairs.append((c_decks[0], c_decks[0]))
    else:
        for i in range(len(c_decks)):
            for j in range(i + 1, len(c_decks)):
                pairs.append((c_decks[i], c_decks[j]))

    games_per_pair = max(4, (total_games // len(pairs)) // 4 * 4)
    base_seed = 200_000 if opponent == 'anchor' else 300_000
    opp_ckpt_str = str(baseline_ckpt.resolve()) if (opponent == 'history' and baseline_ckpt is not None) else ''
    opp_tag = f'history:{baseline_ckpt.stem}' if (opponent == 'history' and baseline_ckpt is not None) else opponent

    specs = []
    deal_cursor = base_seed
    for d_a, d_b in pairs:
        for i in range(games_per_pair):
            deal = deal_cursor + i // 4
            seat = ('A', 'B')[(i // 2) % 2]
            first = ('A', 'B')[i % 2]
            specs.append(dict(
                seed=deal,
                deck_a=d_a,
                deck_b=d_b,
                seat=seat,
                first=first,
                opp_kind=opponent,
                opp_ckpt=opp_ckpt_str,
                opp_tag=opp_tag,
                rng_seed=deal * 29 + i,
            ))
        deal_cursor += games_per_pair // 4 + 100

    state_cpu = {k: v.cpu() for k, v in model.state_dict().items()}
    if executor is not None and workers > 1:
        chunks = [list(c) for c in np.array_split(specs, min(workers, len(specs))) if len(c)]
        futures = [executor.submit(_worker_run_chunk, (state_cpu, ch, True, True)) for ch in chunks]
        infos = []
        for fut in futures:
            _, inf = fut.result()
            infos.extend(inf)
    else:
        infos = []
        base_bot = (
            FrozenV2Bot.from_checkpoint(opp_ckpt_str, greedy=True, db=registry.db)
            if opponent == 'history' and opp_ckpt_str else None
        )
        for sp in specs:
            opp_deck = sp['deck_b'] if sp['seat'] == 'A' else sp['deck_a']
            opp_bot = base_bot if base_bot is not None else registry.anchor_bot_for(opp_deck)
            _, inf = play_episode_v2(registry, model, sp, opp_bot, greedy_learner=True, audit=True)
            infos.append(inf)

    per_deck: dict[str, dict[str, Any]] = {}
    for d in c_decks:
        d_games = [inf for inf in infos if (inf['deck_a'] if inf['seat'] == 'A' else inf['deck_b']) == d]
        d_wins = sum(1 for inf in d_games if inf['reward'] > 0)
        per_deck[d] = dict(
            wins=d_wins,
            games=len(d_games),
            winrate=round(d_wins / max(1, len(d_games)), 4),
        )

    total_wins = sum(1 for inf in infos if inf['reward'] > 0)
    return dict(
        opponent=opp_tag,
        base_seed=base_seed,
        games=len(infos),
        total_wins=total_wins,
        winrate=round(total_wins / max(1, len(infos)), 4),
        per_deck=per_deck,
        summary=summarize(infos),
    )


def _league_match_num(path: Path) -> int:
    try:
        return int(path.stem.split('_')[-1])
    except ValueError:
        return 0


def train_league(
    target_matches: int,
    run_dir: Path,
    data_dirs: tuple[Path, ...] = (DEFAULT_DATA_DIR,),
    workers: int = 6,
    batch_matches: int = 32,
    eval_every: int = 4000,
    league_every: int = 8000,
    lr: float = 3e-4,
    lr_start_matches: int = 0,
    lr_horizon: int = 2_000_000,
    lr_floor: float = 0.33,
    ent_coef: float | None = None,
    ppo_epochs: int = 4,
    clip_eps: float | None = None,
    target_kl: float | None = None,
    ema_decay: float = 0.0,
    resume: bool = False,
    seed: int = 42,
    add_matches: int | None = None,
    start01_ratio: float | None = None,
    mirror_prob: float = 0.25,
    device: str = 'auto',
    priority: str = 'below_normal',
    baseline_name: str = 'baseline_expansion_zero_shot.pt',
    eval_games: int | None = None,
    weak_deck_focus: float = 0.0,
) -> PPOTrainerV2:
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    league_dir = run_dir / 'league'
    league_dir.mkdir(parents=True, exist_ok=True)

    if batch_matches % 4 != 0:
        raise ValueError('batch_matches must be a multiple of 4.')

    with training_lock(run_dir):
        _apply_process_priority(priority)
        resolved_device = resolve_device(device)
        torch.set_num_threads(max(1, min(8, (os.cpu_count() or 4) // 2)))
        registry = DeckRegistry(data_dirs)
        latest_path = run_dir / 'latest.pt'
        prev_active_decks: tuple[str, ...] = ()
        if resume and latest_path.is_file():
            trainer = PPOTrainerV2.load(latest_path, device=resolved_device)
            prev_active_decks = tuple(trainer.active_decks)
        else:
            trainer = PPOTrainerV2(lr=lr, seed=seed, device=resolved_device)
        if ent_coef is not None:
            trainer.ent_coef = float(ent_coef)
        if clip_eps is not None:
            trainer.clip_eps = float(clip_eps)
        if target_kl is not None:
            trainer.target_kl = float(target_kl)
        if ema_decay and float(ema_decay) > 0.0:
            trainer.enable_ema(float(ema_decay))
        use_ema = trainer.ema_model is not None and trainer.ema_decay > 0.0
        dev_desc = (
            f"{resolved_device} ({torch.cuda.get_device_name(resolved_device)})"
            if resolved_device.type == 'cuda' else str(resolved_device)
        )
        print(
            f"[HolobotNet-v2] Learner device: {dev_desc} | Rollout workers: {workers} (CPU, priority={priority}) "
            f"| batch={batch_matches} | epochs={ppo_epochs} | clip={trainer.clip_eps:g} | kl={trainer.target_kl:g} "
            f"| ent_coef={trainer.ent_coef:g} | ema={trainer.ema_decay:g} | baseline={baseline_name}",
            flush=True,
        )
        if add_matches is not None and add_matches > 0:
            target_matches = trainer.matches + int(add_matches)
        trainer.active_decks = list(registry.deck_names)

        scheduler = PFSPLeagueScheduler(
            registry.deck_names,
            trainer.rng,
            start01_ratio=start01_ratio,
            mirror_prob=mirror_prob,
            weak_deck_focus=weak_deck_focus,
        )
        scheduler.load_state_dict(
            trainer.scheduler_state,
            legacy_matches=trainer.matches,
            legacy_decks=prev_active_decks,
        )

        has_start01 = {'start01_sora', 'start01_azki'}.issubset(registry.decks)
        has_constructed = bool(scheduler.constructed_decks)
        baseline_exp_path = run_dir / baseline_name
        if has_constructed:
            if scheduler.phase1_start_matches is None:
                scheduler.phase1_start_matches = trainer.matches
            if not baseline_exp_path.is_file():
                seeded = False
                m_k = re.search(r'_(\d+)k\.pt$', baseline_exp_path.name)
                if m_k:
                    target_k = int(m_k.group(1)) * 1000
                    best_lp = None
                    best_diff = 1024
                    for lp in league_dir.glob('league_*.pt'):
                        diff = abs(_league_match_num(lp) - target_k)
                        if diff < best_diff:
                            best_diff = diff
                            best_lp = lp
                    if best_lp is not None:
                        shutil.copy2(best_lp, baseline_exp_path)
                        print(f"[HolobotNet-v2] Seeded frozen baseline {baseline_exp_path.name} from {best_lp.name}", flush=True)
                        seeded = True
                if not seeded:
                    trainer.scheduler_state = scheduler.state_dict()
                    trainer.save(baseline_exp_path)

        p1_cut = scheduler.phase1_start_matches
        for existing_h in sorted(league_dir.glob('league_*.pt')):
            is_c = (p1_cut is not None and _league_match_num(existing_h) > p1_cut)
            scheduler.register_history(existing_h, is_constructed=is_c)

        # Pin top-3 historical champion league snapshots (by combined_score for current deck pool + baseline)
        # into PFSP so peak policies (e.g. 6,048k / 5,936k) never age out of sparring and prevent deck drift.
        if has_constructed:
            cur_decks_s = sorted(registry.deck_names)
            cur_base_s = baseline_exp_path.name
            scored_champs: list[tuple[float, Path]] = []
            fallback_by_base: dict[str, list[tuple[int, float, Path]]] = {}
            for vf in run_dir.glob('validation_*.json'):
                try:
                    vdoc = json.loads(vf.read_text(encoding='utf-8'))
                except Exception:
                    continue
                if (
                    sorted(vdoc.get('active_decks') or ()) == cur_decks_s
                    and 'combined_score' in vdoc
                    and 'matches' in vdoc
                ):
                    lp = league_dir / f"league_{int(vdoc['matches']):07d}.pt"
                    if lp.is_file():
                        bname = vdoc.get('baseline_name', 'baseline_expansion_zero_shot.pt')
                        if bname == cur_base_s:
                            scored_champs.append((float(vdoc['combined_score']), lp))
                        else:
                            fallback_by_base.setdefault(bname, []).append((int(vdoc['matches']), float(vdoc['combined_score']), lp))
            if len(scored_champs) < 3 and fallback_by_base:
                # Only fall back to the most recent previous baseline (avoid mixing old Phase-2 scores!)
                # and skip the league snapshot already pinned as baseline_exp_path so all 4 pinned slots are distinct.
                m_base_k = re.search(r'_(\d+)k\.pt$', cur_base_s)
                base_target_m = int(m_base_k.group(1)) * 1000 if m_base_k else -1
                latest_prev_base = max(fallback_by_base.keys(), key=lambda b: max(m for m, _, _ in fallback_by_base[b]))
                prev_entries = sorted(fallback_by_base[latest_prev_base], key=lambda t: t[1])
                seen_lp = {lp for _, lp in scored_champs}
                for _, score, lp in reversed(prev_entries):
                    if base_target_m > 0 and abs(_league_match_num(lp) - base_target_m) < 1024:
                        continue
                    if lp not in seen_lp:
                        scored_champs.append((score, lp))
                        seen_lp.add(lp)
                    if len(scored_champs) >= 3:
                        break
            scored_champs.sort(key=lambda t: t[0])
            for _, lp in scored_champs[-3:]:
                scheduler.register_champion(lp)
            if baseline_exp_path.is_file():
                scheduler.pinned_baseline_ckpt = str(baseline_exp_path.resolve())
            if scheduler.champion_ckpts or scheduler.pinned_baseline_ckpt:
                pinned_names = ([Path(scheduler.pinned_baseline_ckpt).name] if scheduler.pinned_baseline_ckpt else []) + [
                    Path(p).name for p in scheduler.champion_ckpts
                ]
                print(
                    f"[HolobotNet-v2] Pinned PFSP opponents (baseline + champions): {pinned_names}",
                    flush=True,
                )

        data_dirs_str = [str(Path(d).resolve()) for d in data_dirs]
        executor = (
            ProcessPoolExecutor(
                max_workers=workers,
                initializer=_worker_init,
                initargs=(data_dirs_str, trainer.model.config, priority),
            )
            if workers > 1 else None
        )

        try:
            t_start = time.time()
            while trainer.matches < target_matches:
                step_t0 = time.time()
                cur_batch = min(batch_matches, target_matches - trainer.matches)
                if cur_batch < 4:
                    cur_batch = 4
                # Continuous-training / warm-restart LR schedule: decay smoothly over lr_start_matches..lr_horizon down to lr * lr_floor
                lr_span = max(1, lr_horizon - lr_start_matches)
                progress = max(0.0, min(1.0, (trainer.matches - lr_start_matches) / lr_span))
                floor_frac = max(0.01, min(1.0, float(lr_floor)))
                cur_lr = lr * (floor_frac + (1.0 - floor_frac) * 0.5 * (1.0 + np.cos(np.pi * progress)))
                trainer.set_lr(float(cur_lr))

                specs = scheduler.sample_rollout_specs(trainer.matches, cur_batch)
                state_cpu = {k: v.cpu() for k, v in trainer.model.state_dict().items()}
                ema_state_cpu = (
                    {k: v.cpu() for k, v in trainer.ema_model.state_dict().items()}
                    if use_ema else None
                )

                if executor is not None:
                    chunks = [list(c) for c in np.array_split(specs, min(workers, len(specs))) if len(c)]
                    futures = [executor.submit(_worker_run_chunk, (state_cpu, ch, False, False, ema_state_cpu)) for ch in chunks]
                    transitions, infos = [], []
                    for fut in futures:
                        tr, inf = fut.result()
                        transitions.extend(tr)
                        infos.extend(inf)
                else:
                    transitions, infos = [], []
                    cat_sora = registry.decks['start01_sora'][0] if 'start01_sora' in registry.decks else None
                    local_v1 = None
                    for sp in specs:
                        opp_deck = sp['deck_b'] if sp['seat'] == 'A' else sp['deck_a']
                        if sp['opp_kind'] == 'anchor':
                            opp_bot = registry.anchor_bot_for(opp_deck)
                        elif sp['opp_kind'] == 'ppo_v1':
                            if local_v1 is None and cat_sora is not None:
                                local_v1 = PPOPolicy(cat_sora)
                            opp_bot = local_v1
                        elif sp['opp_kind'] == 'self':
                            opp_bot = FrozenV2Bot(trainer.model, db=registry.db, greedy=False)
                        elif sp['opp_kind'] == 'self_greedy':
                            opp_bot = FrozenV2Bot(trainer.eval_model, db=registry.db, greedy=True)
                        else:
                            opp_bot = FrozenV2Bot.from_checkpoint(sp['opp_ckpt'], greedy=True, db=registry.db)
                        tr, inf = play_episode_v2(registry, trainer.model, sp, opp_bot, greedy_learner=False)
                        transitions.extend(tr)
                        infos.append(inf)

                scheduler.record_outcomes(infos)
                stats = trainer.update(transitions, epochs=max(1, int(ppo_epochs)), minibatch_size=256)
                prev_matches = trainer.matches
                trainer.matches += len(infos)
                trainer.scheduler_state = scheduler.state_dict()
                trainer.save(latest_path)

                wins = sum(1 for inf in infos if inf['reward'] > 0)
                dt = time.time() - step_t0
                print(json.dumps(dict(
                    matches=trainer.matches,
                    batch_wins=f'{wins}/{len(infos)}',
                    decisions=len(transitions),
                    lr=round(float(cur_lr), 6),
                    mps=round(len(infos) / max(dt, 1e-3), 1),
                    **stats,
                )), flush=True)

                if league_every and (prev_matches // league_every < trainer.matches // league_every):
                    l_path = league_dir / f'league_{trainer.matches:07d}.pt'
                    trainer.save(l_path, use_ema_weights=use_ema)
                    scheduler.register_history(l_path, is_constructed=has_constructed)

                if eval_every and (
                    (prev_matches // eval_every < trainer.matches // eval_every)
                    or trainer.matches >= target_matches
                ):
                    snap_path = run_dir / f'match_{trainer.matches:07d}.pt'
                    trainer.save(snap_path, use_ema_weights=use_ema)
                    eval_net = trainer.eval_model
                    report: dict[str, Any] = dict(
                        matches=trainer.matches,
                        elapsed_sec=round(time.time() - t_start, 1),
                        parameters=eval_net.count_parameters(),
                        eval_weights='ema' if use_ema else 'raw',
                        active_decks=list(registry.deck_names),
                        deck_play_counts=dict(scheduler.deck_play_counts),
                    )
                    log_parts: list[str] = []

                    rep_rules = None
                    if has_start01:
                        rep_rules = evaluate_start01_v2(
                            eval_net, registry, games=100, opponent='anchor',
                            executor=executor, workers=workers,
                        )
                        rep_v1 = evaluate_start01_v2(
                            eval_net, registry, games=100, opponent='ppo_v1',
                            executor=executor, workers=workers,
                        )
                        report['vs_rules'] = rep_rules['summary']
                        report['vs_rules_wins'] = rep_rules['total_wins']
                        report['vs_ppo_v1_5480k'] = rep_v1['summary']
                        report['vs_ppo_v1_5480k_wins'] = rep_v1['total_wins']
                        log_parts.append(f"Start01 Rules: {rep_rules['total_wins']}/100")
                        log_parts.append(f"PPO-v1: {rep_v1['total_wins']}/100")

                    rep_exp_h = None
                    rep_exp_b = None
                    if has_constructed:
                        exp_games = int(eval_games) if eval_games else (120 if len(scheduler.constructed_decks) >= 5 else 80)
                        rep_exp_h = evaluate_expansion_v2(
                            eval_net, registry, total_games=exp_games, opponent='anchor',
                            executor=executor, workers=workers,
                        )
                        scheduler.update_eval_anchor_wr(rep_exp_h['per_deck'])
                        trainer.scheduler_state = scheduler.state_dict()
                        trainer.save(latest_path)
                        report['expansion_vs_heuristic'] = rep_exp_h['per_deck']
                        report['expansion_vs_heuristic_wins'] = rep_exp_h['total_wins']
                        report['expansion_vs_heuristic_games'] = rep_exp_h['games']
                        log_parts.append(f"Exp vs Heur: {rep_exp_h['total_wins']}/{rep_exp_h['games']}")

                        if baseline_exp_path.is_file():
                            rep_exp_b = evaluate_expansion_v2(
                                eval_net, registry, total_games=exp_games, opponent='history',
                                baseline_ckpt=baseline_exp_path,
                                executor=executor, workers=workers,
                            )
                            scheduler.update_eval_base_wr(rep_exp_b['per_deck'])
                            trainer.scheduler_state = scheduler.state_dict()
                            trainer.save(latest_path)
                            report['expansion_vs_baseline'] = rep_exp_b['per_deck']
                            report['expansion_vs_baseline_wins'] = rep_exp_b['total_wins']
                            report['expansion_vs_baseline_games'] = rep_exp_b['games']
                            report['baseline_name'] = baseline_exp_path.name
                            log_parts.append(f"Exp vs Base: {rep_exp_b['total_wins']}/{rep_exp_b['games']}")

                    if has_constructed:
                        h_wr = rep_exp_h['winrate'] if rep_exp_h else 0.0
                        b_wr = rep_exp_b['winrate'] if rep_exp_b else h_wr
                        if has_start01 and rep_rules is not None:
                            promo = round(0.35 * (rep_rules['total_wins'] / 100.0) + 0.35 * h_wr + 0.30 * b_wr, 4)
                        else:
                            promo = round(0.40 * h_wr + 0.60 * b_wr, 4)
                        report['combined_score'] = promo
                        log_parts.append(f"Combined: {promo:.3f}")

                    out_file = run_dir / f'validation_{trainer.matches:07d}.json'
                    out_file.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
                    print(f"[Eval @ {trainer.matches:,}] " + ' | '.join(log_parts), flush=True)

                    # Auto-refresh Unity's exported ppo_v2_latest.npz when setting a new record for this deck pool + baseline
                    should_export = False
                    if has_constructed:
                        cur_decks = sorted(registry.deck_names)
                        cur_base = baseline_exp_path.name
                        prev_scores = []
                        for vf in run_dir.glob('validation_*.json'):
                            if vf == out_file:
                                continue
                            vdoc = json.loads(vf.read_text(encoding='utf-8'))
                            if (
                                sorted(vdoc.get('active_decks') or ()) == cur_decks
                                and vdoc.get('baseline_name', 'baseline_expansion_zero_shot.pt') == cur_base
                                and 'combined_score' in vdoc
                            ):
                                prev_scores.append(float(vdoc['combined_score']))
                        prev_best_c = max(prev_scores, default=-1.0)
                        start01_ok = (not has_start01) or (rep_rules is not None and rep_rules['total_wins'] >= 45)
                        heur_ok = (rep_exp_h is not None and rep_exp_h['winrate'] >= 0.70)
                        if rep_exp_b is None:
                            base_ok = True
                        elif cur_base.startswith('baseline_phase5_'):
                            base_ok = rep_exp_b['winrate'] > 0.52 and rep_exp_h['winrate'] >= 0.92
                        elif cur_base.startswith('baseline_phase4_'):
                            base_ok = rep_exp_b['winrate'] > 0.52 and rep_exp_h['winrate'] >= 0.91
                        elif cur_base.startswith('baseline_phase3_'):
                            base_ok = rep_exp_b['winrate'] > 0.52 and rep_exp_h['winrate'] >= 0.90
                        elif cur_base.startswith(('baseline_phase2_39', 'baseline_phase2_4', 'baseline_phase2_5')):
                            base_ok = rep_exp_b['winrate'] > 0.52 and rep_exp_h['winrate'] >= 0.89
                        elif cur_base.startswith(('baseline_phase2_2', 'baseline_phase2_3')):
                            base_ok = rep_exp_b['winrate'] > 0.52 and rep_exp_h['winrate'] >= 0.85
                        elif cur_base.startswith('baseline_phase2_18'):
                            base_ok = rep_exp_b['winrate'] > 0.52 and rep_exp_h['winrate'] >= 0.80
                        else:
                            base_ok = True
                        should_export = start01_ok and heur_ok and base_ok and (report['combined_score'] >= prev_best_c)
                    elif rep_rules is not None:
                        prev_best = max(
                            (json.loads(vf.read_text(encoding='utf-8')).get('vs_rules_wins', -1)
                             for vf in run_dir.glob('validation_*.json') if vf != out_file),
                            default=-1,
                        )
                        should_export = rep_rules['total_wins'] >= prev_best

                    if should_export:
                        from rl_v2.export_npz import export_v2_to_npz
                        export_v2_to_npz(snap_path)
                        l_cur = league_dir / f'league_{trainer.matches:07d}.pt'
                        if l_cur.is_file():
                            scheduler.register_champion(l_cur)
        finally:
            if executor is not None:
                executor.shutdown(wait=True)

        return trainer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--matches', type=int, default=4000)
    p.add_argument('--add-matches', type=int, default=None,
                   help='If set, train N additional matches beyond current checkpoint matches')
    p.add_argument('--run', type=Path, default=Path('runs/league_v2'))
    p.add_argument('--workers', type=int, default=6)
    p.add_argument('--batch-matches', type=int, default=32)
    p.add_argument('--eval-every', type=int, default=4000)
    p.add_argument('--league-every', type=int, default=8000)
    p.add_argument('--lr', type=float, default=3e-4)
    p.add_argument('--lr-start-matches', type=int, default=0,
                   help='Match count where cosine LR warm-restart begins (default 0)')
    p.add_argument('--lr-horizon', type=int, default=2_000_000)
    p.add_argument('--lr-floor', type=float, default=0.33,
                   help='Minimum cosine LR fraction at lr_horizon (default 0.33)')
    p.add_argument('--ent-coef', type=float, default=None,
                   help='Optional PPO entropy coefficient override (e.g. 0.005 for late-stage polish)')
    p.add_argument('--ppo-epochs', type=int, default=4,
                   help='PPO optimization epochs per rollout batch (default 4; 3 for tight late polish)')
    p.add_argument('--clip-eps', type=float, default=None,
                   help='Optional PPO clip epsilon override (default 0.2; 0.12 for tight late polish)')
    p.add_argument('--target-kl', type=float, default=None,
                   help='Optional PPO target KL early-stop threshold override (default 0.03; 0.015 for polish)')
    p.add_argument('--ema-decay', type=float, default=0.0,
                   help='Polyak EMA decay for shadow eval/sparring weights (0.0=off; e.g. 0.995 for polish)')
    p.add_argument('--data-dirs', type=Path, nargs='+', default=[DEFAULT_DATA_DIR],
                   help='One or more dataset directories (e.g. data/start01 data/expansion)')
    p.add_argument('--start01-ratio', type=float, default=None,
                   help='Fraction of Start01 matches when both tiers are loaded (default 0.20; 0.0 to cut off Start01)')
    p.add_argument('--mirror-prob', type=float, default=0.25,
                   help='Mirror-match probability on constructed decks (default 0.25)')
    p.add_argument('--resume', action='store_true')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--device', type=str, default='auto',
                   help='Learner PPO update device: auto (CUDA if available, else CPU), cuda, or cpu')
    p.add_argument('--priority', type=str, choices=('below_normal', 'normal', 'idle'), default='below_normal',
                   help='OS process priority for trainer and rollout workers (default below_normal)')
    p.add_argument('--baseline-name', type=str, default='baseline_expansion_zero_shot.pt',
                   help='Filename inside run dir for frozen expansion baseline snapshot')
    p.add_argument('--eval-games', type=int, default=None,
                   help='Total games per expansion eval pass (default 120 for 5+ decks, 80 otherwise)')
    p.add_argument('--weak-deck-focus', type=float, default=0.0,
                   help='Softly upweight lagging constructed decks using EMA anchor/self winrates (e.g. 1.0 for polish)')
    args = p.parse_args()
    train_league(
        target_matches=args.matches,
        run_dir=args.run,
        data_dirs=tuple(args.data_dirs),
        workers=args.workers,
        batch_matches=args.batch_matches,
        eval_every=args.eval_every,
        league_every=args.league_every,
        lr=args.lr,
        lr_start_matches=args.lr_start_matches,
        lr_horizon=args.lr_horizon,
        lr_floor=args.lr_floor,
        ent_coef=args.ent_coef,
        ppo_epochs=args.ppo_epochs,
        clip_eps=args.clip_eps,
        target_kl=args.target_kl,
        ema_decay=args.ema_decay,
        resume=args.resume,
        seed=args.seed,
        add_matches=args.add_matches,
        start01_ratio=args.start01_ratio,
        mirror_prob=args.mirror_prob,
        device=args.device,
        priority=args.priority,
        baseline_name=args.baseline_name,
        eval_games=args.eval_games,
        weak_deck_focus=args.weak_deck_focus,
    )


if __name__ == '__main__':
    main()
