"""Cross-Architecture Knowledge Distillation from PPO-v1 (5.48M MLP) to HolobotNet-v2 (Transformer).

Because v1 (71.8K-param flat 23-card one-hot MLP) and v2 (604.8K-param card-pool-agnostic
Entity-Set Transformer + Pointer Network) have incompatible weight shapes, direct weight
copying is impossible. Instead, this module transfers v1's 6.42M-match tactical behavior
into HolobotNet-v2 via Teacher-Student Policy & Value Distillation before RL fine-tuning.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from engine.basic_rules import same_action
from examples.ppo_policy import PPOPolicy
from rl_v2.encoding import DecisionSession, EncodedStep
from rl_v2.league_train import DeckRegistry, evaluate_start01_v2
from rl_v2.network import PPOTrainerV2, collate_transitions


def _match_teacher_to_session(session: DecisionSession, teacher_action: dict[str, Any], view: dict[str, Any]) -> list[tuple[EncodedStep, int]]:
    """Step `session` along the candidate sequence corresponding to `teacher_action`."""
    own = view['players'][view['current_player_id']]
    hand_id_to_num = {c['card_id']: c['card_number'] for c in (own.get('hand') or ())}
    att_id_to_num = {
        att['card_id']: att['card_number']
        for m in own['zones'].values() if m
        for att in (m.get('attached') or ()) if 'card_id' in att and att.get('card_number')
    }
    pairs: list[tuple[EncodedStep, int]] = []

    while session.final_action is None:
        enc = session.current_encoded
        m_count = len(session._candidate_resolvers)
        chosen_idx = 0

        if session._draft is None:
            t_kind = teacher_action.get('step', teacher_action['type'])
            t_cid = teacher_action.get('card_id')
            t_cnum = teacher_action.get('card_number') or (hand_id_to_num.get(t_cid) if t_cid is not None else None)
            t_cheer_num = att_id_to_num.get(teacher_action['cheer_id']) if 'cheer_id' in teacher_action else None

            # Probe which candidate matches teacher_action (including equivalent physical copies / empty Back collapse)
            for idx in range(m_count):
                probe = DecisionSession(view, session.legal, db=session.db)
                probe.choose_candidate(idx)
                while probe.final_action is None:
                    probe.choose_candidate(0)
                cand_act = probe.final_action
                if same_action(cand_act, teacher_action):
                    chosen_idx = idx
                    break
                c_kind = cand_act.get('step', cand_act['type'])
                if c_kind != t_kind:
                    continue
                c_cid = cand_act.get('card_id')
                c_cnum = cand_act.get('card_number') or (hand_id_to_num.get(c_cid) if c_cid is not None else None)
                c_cheer_num = att_id_to_num.get(cand_act['cheer_id']) if 'cheer_id' in cand_act else None
                c_zone = cand_act.get('zone', '')
                t_zone = teacher_action.get('zone', '')
                same_back = (c_zone.startswith('Back') and t_zone.startswith('Back')
                             and not own['zones'].get(c_zone) and not own['zones'].get(t_zone))
                if (c_cnum == t_cnum and c_cheer_num == t_cheer_num
                        and cand_act.get('source') == teacher_action.get('source')
                        and (c_zone == t_zone or same_back)
                        and cand_act.get('art_index') == teacher_action.get('art_index')
                        and cand_act.get('target') == teacher_action.get('target')
                        and cand_act.get('redraw') == teacher_action.get('redraw')
                        and cand_act.get('roll') == teacher_action.get('roll')
                        and cand_act.get('declare') == teacher_action.get('declare')):
                    chosen_idx = idx
                    break
        else:
            mode = session._draft['mode']
            if mode == 'baton_cheer':
                wanted_nums = [att_id_to_num.get(i) for i in teacher_action.get('cheer_ids', ())]
                for ch_i in session._draft['chosen']:
                    n = att_id_to_num.get(ch_i)
                    if n in wanted_nums:
                        wanted_nums.remove(n)
                target_num = wanted_nums[0] if wanted_nums else None
                for idx in range(m_count):
                    probe = DecisionSession(view, session.legal, db=session.db)
                    probe._draft = {k: (list(v) if isinstance(v, list) else v) for k, v in session._draft.items()}
                    before_len = len(probe._draft['chosen'])
                    session._candidate_resolvers  # keep reference
                    # Match pool card number
                    rem_ids = session._draft['remaining_ids']
                    seen = []
                    for r_id in rem_ids:
                        cn = session._draft['id_to_num'][r_id]
                        if cn not in seen:
                            seen.append(cn)
                    if idx < len(seen) and seen[idx] == target_num:
                        chosen_idx = idx
                        break
            elif mode == 'look_take':
                looked_map = {r['card_id']: r['card_number'] for r in session._draft['looked']}
                wanted_take = [looked_map[i] for i in teacher_action.get('take', ())]
                for tk_i in session._draft['taken']:
                    n = looked_map.get(tk_i)
                    if n in wanted_take:
                        wanted_take.remove(n)
                if not wanted_take:
                    chosen_idx = m_count - 1  # finish_take
                else:
                    rem_elig = [
                        r for r in session._draft['looked']
                        if r['card_id'] not in session._draft['taken']
                        and r['card_id'] in session._draft['eligible']
                    ]
                    seen = []
                    for r in rem_elig:
                        if r['card_number'] not in seen:
                            seen.append(r['card_number'])
                    if wanted_take[0] in seen:
                        chosen_idx = seen.index(wanted_take[0])
            elif mode == 'look_bottom':
                looked_map = {r['card_id']: r['card_number'] for r in session._draft['looked']}
                wanted_bot = [looked_map[i] for i in teacher_action.get('bottom', ())]
                for b_i in session._draft['bottom']:
                    n = looked_map.get(b_i)
                    if n in wanted_bot:
                        wanted_bot.remove(n)
                rem = [
                    r for r in session._draft['looked']
                    if r['card_id'] not in session._draft['taken']
                    and r['card_id'] not in session._draft['bottom']
                ]
                seen = []
                for r in rem:
                    if r['card_number'] not in seen:
                        seen.append(r['card_number'])
                if wanted_bot and wanted_bot[0] in seen:
                    chosen_idx = seen.index(wanted_bot[0])

        pairs.append((enc, chosen_idx))
        session.choose_candidate(chosen_idx)
    return pairs


def distill_v1_into_v2(
    episodes: int = 400,
    epochs: int = 4,
    lr: float = 5e-4,
    seed_base: int = 900_000,
    out_path: Path | None = None,
) -> tuple[PPOTrainerV2, dict[str, Any]]:
    """Collect teacher trajectories from PPO-v1 (5.48M) and train HolobotNet-v2 via supervised distillation."""
    registry = DeckRegistry()
    cat_sora, _ = registry.decks['start01_sora']
    teacher = PPOPolicy(cat_sora)
    trainer = PPOTrainerV2(lr=lr, seed=42)
    trainer.active_decks = list(registry.deck_names)

    dataset: list[tuple[EncodedStep, int, float, float, float]] = []
    teacher_wins = 0

    for ep in range(episodes):
        deal = seed_base + ep // 4
        seat = ('A', 'B')[(ep // 2) % 2]
        first = ('A', 'B')[ep % 2]
        opp_deck = 'start01_azki' if seat == 'A' else 'start01_sora'
        opp_bot = registry.anchor_bot_for(opp_deck) if ep % 2 == 0 else teacher

        game = registry.make_match_game(deal, 'start01_sora', 'start01_azki')
        game.start()
        ep_pairs: list[tuple[EncodedStep, int]] = []

        while not game.game_over:
            pid = game.current_player_id
            legal = game.legal_actions(pid)
            if legal[0]['type'] == 'choose_first':
                game.apply_action(pid, next(a for a in legal if a['first_player_id'] == first))
                continue
            descriptor = legal[0].get('step', legal[0]['type']) in ('choose_penalty', 'look_and_order', 'baton_pass')
            if len(legal) == 1 and not descriptor:
                game.apply_action(pid, legal[0])
                continue
            view = game.observation_for(pid)
            if pid != seat:
                act, _ = opp_bot.choose(view, legal)
                game.apply_action(pid, act)
            else:
                t_act, _ = teacher.choose(view, legal)
                sess = DecisionSession(view, legal, db=registry.db)
                ep_pairs.extend(_match_teacher_to_session(sess, t_act, view))
                game.apply_action(pid, sess.final_action)

        outcome = 0.0 if game.winner == 'Draw' else (1.0 if game.winner == seat else -1.0)
        if outcome > 0:
            teacher_wins += 1
        n_steps = max(1, len(ep_pairs))
        for t_i, (enc, target_idx) in enumerate(ep_pairs):
            disc_ret = outcome * (0.995 ** (n_steps - 1 - t_i))
            dataset.append((enc, target_idx, 0.0, float(disc_ret), 0.0))

    rng = np.random.default_rng(42)
    ce_losses, v_losses, accs = [], [], []
    for _ in range(epochs):
        perm = rng.permutation(len(dataset))
        for s in range(0, len(dataset), 256):
            mb = collate_transitions([dataset[int(i)] for i in perm[s:s + 256]], device=trainer.device)
            logits, values = trainer.model(
                mb['entity_feats'], mb['entity_buckets'], mb['entity_pad_mask'],
                mb['cand_kinds'], mb['cand_srcs'], mb['cand_dsts'],
                mb['cand_ctxs'], mb['cand_valid_mask'],
            )
            ce = F.cross_entropy(logits, mb['actions'])
            vl = 0.5 * F.mse_loss(values, mb['returns'])
            loss = ce + 0.5 * vl
            trainer.optimizer.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(trainer.model.parameters(), 0.5)
            trainer.optimizer.step()
            trainer.updates += 1

            ce_losses.append(float(ce.item()))
            v_losses.append(float(vl.item()))
            accs.append(float((logits.argmax(dim=-1) == mb['actions']).float().mean().item()))

    if out_path is not None:
        trainer.save(out_path, extra_meta={'distilled_from': 'ppo_v1_5480k.npz', 'distill_episodes': episodes})

    metrics = dict(
        episodes=episodes,
        transitions=len(dataset),
        teacher_winrate=round(teacher_wins / max(1, episodes), 4),
        top1_agreement=round(float(np.mean(accs[-max(1, len(accs) // epochs):])), 4),
        ce_loss=round(float(np.mean(ce_losses[-max(1, len(ce_losses) // epochs):])), 4),
        value_loss=round(float(np.mean(v_losses[-max(1, len(v_losses) // epochs):])), 4),
    )
    return trainer, metrics


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--episodes', type=int, default=800)
    p.add_argument('--epochs', type=int, default=5)
    p.add_argument('--lr', type=float, default=5e-4)
    p.add_argument('--out', type=Path, default=Path('runs/league_v2_distilled/latest.pt'))
    args = p.parse_args()
    trainer, metrics = distill_v1_into_v2(args.episodes, args.epochs, args.lr, out_path=args.out)
    registry = DeckRegistry()
    ev = evaluate_start01_v2(trainer.model, registry, games=100, opponent='anchor')
    metrics['validation_vs_rules'] = f"{ev['total_wins']}/100"
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
