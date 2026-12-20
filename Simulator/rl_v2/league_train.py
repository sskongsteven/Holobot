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
import time
from typing import Any

for _var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_var, '1')

import numpy as np
import torch

from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.deck_validator import validate_and_prepare_deck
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
from rl_v2.network import FrozenV2Bot, HolobotNetV2, PPOTrainerV2, compute_gae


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
    transitions = compute_gae([tuple(r) for r in raw_steps]) if (raw_steps and not greedy_learner) else []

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
_W_HIST_CACHE: dict[str, FrozenV2Bot] = {}
_W_PPO_V1: PPOPolicy | None = None


def _worker_init(data_dirs_str: list[str], net_config: dict[str, Any]) -> None:
    global _W_REG, _W_NET, _W_HIST_CACHE
    torch.set_num_threads(1)
    _W_REG = DeckRegistry([Path(p) for p in data_dirs_str])
    _W_NET = HolobotNetV2(**net_config)
    _W_NET.eval()
    _W_HIST_CACHE = {}


def _worker_run_chunk(payload: tuple[dict[str, Any], list[dict[str, Any]], bool, bool]):
    global _W_PPO_V1
    state_dict, specs, greedy, audit = payload
    _W_NET.load_state_dict(state_dict)
    _W_NET.eval()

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
            opp_bot = FrozenV2Bot(_W_NET, db=_W_REG.db, greedy=True)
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
                _W_HIST_CACHE[cpath] = FrozenV2Bot.from_checkpoint(cpath, greedy=True)
            opp_bot = _W_HIST_CACHE[cpath]
        else:
            raise ValueError(f'Unknown opponent kind: {opp_kind}')

        tr, inf = play_episode_v2(_W_REG, _W_NET, sp, opp_bot, greedy_learner=greedy, audit=audit)
        all_trans.extend(tr)
        infos.append(inf)
    return all_trans, infos


class PFSPLeagueScheduler:
    """Samples multi-deck deals and opponents with PFSP + new-deck warmup."""

    def __init__(self, deck_names: tuple[str, ...], rng: np.random.Generator):
        self.deck_names = deck_names
        self.rng = rng
        self.deck_play_counts: dict[str, int] = {d: 0 for d in deck_names}
        self.history_ckpts: list[str] = []
        self.ema_winrate: dict[str, float] = {}

    def register_history(self, ckpt_path: Path) -> None:
        p = str(ckpt_path.resolve())
        if p not in self.history_ckpts:
            self.history_ckpts.append(p)

    def record_outcomes(self, infos: list[dict[str, Any]]) -> None:
        for inf in infos:
            learner_deck = inf['deck_a'] if inf['seat'] == 'A' else inf['deck_b']
            self.deck_play_counts[learner_deck] = self.deck_play_counts.get(learner_deck, 0) + 1
            key = f"{learner_deck}|{inf['opponent']}"
            win = 1.0 if inf['reward'] > 0 else (0.5 if inf['reward'] == 0 else 0.0)
            old = self.ema_winrate.get(key, 0.5)
            self.ema_winrate[key] = 0.95 * old + 0.05 * win

    def sample_rollout_specs(self, start_match: int, batch_matches: int) -> list[dict[str, Any]]:
        assert batch_matches % 4 == 0, 'batch_matches must be a multiple of 4 paired conditions'
        specs = []
        decks = list(self.deck_names)
        # 2x warmup weight on newly promoted decks (< 50k games)
        weights = np.asarray([2.0 if self.deck_play_counts.get(d, 0) < 50_000 else 1.0 for d in decks], dtype=np.float64)
        weights /= weights.sum()

        for g in range(batch_matches // 4):
            deal_seed = TRAIN_BASE + (start_match + g * 4) // 4
            if len(decks) == 2 and set(decks) == {'start01_sora', 'start01_azki'}:
                d_a, d_b = 'start01_sora', 'start01_azki'
            else:
                idx_a = int(self.rng.choice(len(decks), p=weights))
                rem = [i for i in range(len(decks)) if i != idx_a] or [idx_a]
                idx_b = int(self.rng.choice(rem))
                d_a, d_b = decks[idx_a], decks[idx_b]

            # Curriculum mix:
            # On Start01 deals, include 15% sparring directly against the 5.48M PPO-v1 neural baseline!
            is_start01_pair = ({d_a, d_b} == {'start01_sora', 'start01_azki'})
            r = float(self.rng.random())
            if not self.history_ckpts:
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
                    # PFSP weighting: prioritize historical checkpoints where learner winrate is lowest
                    pfsp_w = []
                    for hp in self.history_ckpts:
                        tag = f'history:{Path(hp).stem}'
                        wr = np.mean([self.ema_winrate.get(f'{d}|{tag}', 0.5) for d in (d_a, d_b)])
                        pfsp_w.append((1.0 - wr) ** 2 + 0.05)
                    pfsp_arr = np.asarray(pfsp_w, dtype=np.float64)
                    pfsp_arr /= pfsp_arr.sum()
                    chosen_hp = self.history_ckpts[int(self.rng.choice(len(self.history_ckpts), p=pfsp_arr))]
                    opp_kind, opp_ckpt, opp_tag = 'history', chosen_hp, f'history:{Path(chosen_hp).stem}'

            for cond_i, (seat, first) in enumerate((('A', 'A'), ('A', 'B'), ('B', 'A'), ('B', 'B'))):
                specs.append(dict(
                    seed=deal_seed,
                    deck_a=d_a,
                    deck_b=d_b,
                    seat=seat,
                    first=first,
                    opp_kind=opp_kind,
                    opp_ckpt=opp_ckpt,
                    opp_tag=opp_tag,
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


def train_league(
    target_matches: int,
    run_dir: Path,
    data_dirs: tuple[Path, ...] = (DEFAULT_DATA_DIR,),
    workers: int = 6,
    batch_matches: int = 32,
    eval_every: int = 4000,
    league_every: int = 8000,
    lr: float = 3e-4,
    lr_horizon: int = 2_000_000,
    resume: bool = False,
    seed: int = 42,
) -> PPOTrainerV2:
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    league_dir = run_dir / 'league'
    league_dir.mkdir(parents=True, exist_ok=True)

    if batch_matches % 4 != 0:
        raise ValueError('batch_matches must be a multiple of 4.')

    with training_lock(run_dir):
        torch.set_num_threads(max(1, min(8, (os.cpu_count() or 4) // 2)))
        registry = DeckRegistry(data_dirs)
        latest_path = run_dir / 'latest.pt'
        if resume and latest_path.is_file():
            trainer = PPOTrainerV2.load(latest_path)
        else:
            trainer = PPOTrainerV2(lr=lr, seed=seed)
        trainer.active_decks = list(registry.deck_names)

        scheduler = PFSPLeagueScheduler(registry.deck_names, trainer.rng)
        for existing_h in sorted(league_dir.glob('league_*.pt')):
            scheduler.register_history(existing_h)

        data_dirs_str = [str(Path(d).resolve()) for d in data_dirs]
        executor = (
            ProcessPoolExecutor(
                max_workers=workers,
                initializer=_worker_init,
                initargs=(data_dirs_str, trainer.model.config),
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
                # Continuous-training LR schedule: decay smoothly over lr_horizon (not per short CLI stop) with 1/3 floor
                progress = min(1.0, trainer.matches / max(1, lr_horizon))
                cur_lr = lr * (0.33 + 0.67 * 0.5 * (1.0 + np.cos(np.pi * progress)))
                trainer.set_lr(float(cur_lr))

                specs = scheduler.sample_rollout_specs(trainer.matches, cur_batch)
                state_cpu = {k: v.cpu() for k, v in trainer.model.state_dict().items()}

                if executor is not None:
                    chunks = [list(c) for c in np.array_split(specs, min(workers, len(specs))) if len(c)]
                    futures = [executor.submit(_worker_run_chunk, (state_cpu, ch, False, False)) for ch in chunks]
                    transitions, infos = [], []
                    for fut in futures:
                        tr, inf = fut.result()
                        transitions.extend(tr)
                        infos.extend(inf)
                else:
                    transitions, infos = [], []
                    cat_sora, _ = registry.decks['start01_sora']
                    local_v1 = None
                    for sp in specs:
                        opp_deck = sp['deck_b'] if sp['seat'] == 'A' else sp['deck_a']
                        if sp['opp_kind'] == 'anchor':
                            opp_bot = registry.anchor_bot_for(opp_deck)
                        elif sp['opp_kind'] == 'ppo_v1':
                            if local_v1 is None:
                                local_v1 = PPOPolicy(cat_sora)
                            opp_bot = local_v1
                        elif sp['opp_kind'] == 'self':
                            opp_bot = FrozenV2Bot(trainer.model, db=registry.db, greedy=False)
                        else:
                            opp_bot = FrozenV2Bot.from_checkpoint(sp['opp_ckpt'], greedy=True)
                        tr, inf = play_episode_v2(registry, trainer.model, sp, opp_bot, greedy_learner=False)
                        transitions.extend(tr)
                        infos.append(inf)

                scheduler.record_outcomes(infos)
                stats = trainer.update(transitions, epochs=4, minibatch_size=256)
                trainer.matches += len(infos)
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

                if league_every and trainer.matches % league_every == 0:
                    l_path = league_dir / f'league_{trainer.matches:07d}.pt'
                    trainer.save(l_path)
                    scheduler.register_history(l_path)

                if eval_every and (trainer.matches % eval_every == 0 or trainer.matches >= target_matches):
                    snap_path = run_dir / f'match_{trainer.matches:07d}.pt'
                    trainer.save(snap_path)
                    rep_rules = evaluate_start01_v2(
                        trainer.model, registry, games=100, opponent='anchor',
                        executor=executor, workers=workers,
                    )
                    rep_v1 = evaluate_start01_v2(
                        trainer.model, registry, games=100, opponent='ppo_v1',
                        executor=executor, workers=workers,
                    )
                    report = dict(
                        matches=trainer.matches,
                        elapsed_sec=round(time.time() - t_start, 1),
                        parameters=trainer.model.count_parameters(),
                        active_decks=list(registry.deck_names),
                        vs_rules=rep_rules['summary'],
                        vs_rules_wins=rep_rules['total_wins'],
                        vs_ppo_v1_5480k=rep_v1['summary'],
                        vs_ppo_v1_5480k_wins=rep_v1['total_wins'],
                    )
                    out_file = run_dir / f'validation_{trainer.matches:07d}.json'
                    out_file.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
                    print(f"[Eval @ {trainer.matches:,}] vs Rules: {rep_rules['total_wins']}/100 | "
                          f"vs PPO-v1 (5.48M): {rep_v1['total_wins']}/100", flush=True)
                    # Auto-refresh Unity's exported ppo_v2_latest.npz when setting a new validation record
                    prev_best = max(
                        (json.loads(vf.read_text(encoding='utf-8')).get('vs_rules_wins', -1)
                         for vf in run_dir.glob('validation_*.json') if vf != out_file),
                        default=-1,
                    )
                    if rep_rules['total_wins'] >= prev_best:
                        from rl_v2.export_npz import export_v2_to_npz
                        export_v2_to_npz(snap_path)
        finally:
            if executor is not None:
                executor.shutdown(wait=True)

        return trainer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--matches', type=int, default=4000)
    p.add_argument('--run', type=Path, default=Path('runs/league_v2'))
    p.add_argument('--workers', type=int, default=6)
    p.add_argument('--batch-matches', type=int, default=32)
    p.add_argument('--eval-every', type=int, default=2000)
    p.add_argument('--league-every', type=int, default=4000)
    p.add_argument('--lr', type=float, default=3e-4)
    p.add_argument('--lr-horizon', type=int, default=2_000_000)
    p.add_argument('--resume', action='store_true')
    p.add_argument('--seed', type=int, default=42)
    args = p.parse_args()
    train_league(
        target_matches=args.matches,
        run_dir=args.run,
        workers=args.workers,
        batch_matches=args.batch_matches,
        eval_every=args.eval_every,
        league_every=args.league_every,
        lr=args.lr,
        lr_horizon=args.lr_horizon,
        resume=args.resume,
        seed=args.seed,
    )


if __name__ == '__main__':
    main()
