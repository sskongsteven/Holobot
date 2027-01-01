"""Board Entity-Set Tokenizer and Card-Pool-Agnostic Pointer Action Compiler.

Represents any hOCG game state as a variable-length set of 128-dim Entity Tokens
(CLS, Oshis, 16 Stage zones, Archives, Hand cards, and active Inspection/Pool cards)
and compiles legal actions into direct entity-pointer candidates (kind, src_token,
dst_token, 16-dim tactical context).

Works both with NumPy/PyTorch during training and in pure Python stdlib inside
Unity's bundled Tools/Python embeddable runtime.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

try:
    import numpy as np
except ImportError:  # pragma: no cover - Unity bundled stdlib Python fallback
    np = None

from engine.basic_rules import COLORS
from engine.effect_registry import MECHANIC_TAGS, TRIGGER_KINDS
from rl_v2.card_encoder import COLOR_NAMES, CardFeatureDB, D_CARD_STATIC, get_card_feature_db

_MECH_BASE = D_CARD_STATIC - len(MECHANIC_TAGS)
_TRIG_BASE = _MECH_BASE - len(TRIGGER_KINDS)
_COLLAB_TRIG_IDX = _TRIG_BASE + TRIGGER_KINDS.index('collab')
_BLOOM_TRIG_IDX = _TRIG_BASE + TRIGGER_KINDS.index('bloom')
_DRAW_MECH_IDX = _MECH_BASE + MECHANIC_TAGS.index('draw')
_SEARCH_MECH_IDX = _MECH_BASE + MECHANIC_TAGS.index('search')
_LOOK_TOP_MECH_IDX = _MECH_BASE + MECHANIC_TAGS.index('look_top')
_DMG_BUFF_MECH_IDX = _MECH_BASE + MECHANIC_TAGS.index('dmg_buff')
_HP_BUFF_MECH_IDX = _MECH_BASE + MECHANIC_TAGS.index('hp_buff')
_HPWR_MECH_IDX = _MECH_BASE + MECHANIC_TAGS.index('holopower')

ZONES: tuple[str, ...] = ('Center', 'Collab', 'Back1', 'Back2', 'Back3', 'Back4', 'Back5', 'Back6')
ZONE_INDEX = {z: i for i, z in enumerate(ZONES)}

# Fixed entity token indices for instant O(1) pointer lookups:
CLS_TOKEN = 0
OWN_OSHI_TOKEN = 1
OPP_OSHI_TOKEN = 2
OWN_STAGE_BASE = 3       # 3..10  -> Own Center, Collab, Back1..6
OPP_STAGE_BASE = 11      # 11..18 -> Opp Center, Collab, Back1..6
OWN_ARCHIVE_TOKEN = 19
OPP_ARCHIVE_TOKEN = 20
DYNAMIC_BASE = 21        # 21..   -> Hand tokens followed by Pool/Inspected tokens

MAX_HAND_TOKENS = 16
MAX_POOL_TOKENS = 12
MAX_ENTITIES = DYNAMIC_BASE + MAX_HAND_TOKENS + MAX_POOL_TOKENS  # 49

D_SLOT_CTX = 42
D_ENTITY = D_CARD_STATIC + D_SLOT_CTX  # 86 + 42 = 128
D_CAND_CTX = 16

ACTION_KINDS: tuple[str, ...] = (
    'voluntary_mulligan',
    'choose_center',
    'place_back',
    'finish_back',
    'promote_center',
    'attach_cheer',
    'attach_life',
    'deploy',
    'bloom',
    'collab',
    'baton_pass',
    'baton_pick_cheer',
    'play_support',
    'attach_support',
    'oshi_skill',
    'sp_oshi_skill',
    'stage_skill',
    'end_main',
    'attack',
    'end_performance',
    'roll',
    'search',
    'look_power',
    'replace_power',
    'reattach',
    'swap',
    'green_target',
    'green_cheer',
    'paint',
    'recover_cheer',
    'send_top',
    'move_back',
    'pick_take',
    'finish_take',
    'pick_bottom',
    'pick_penalty',
)
KIND_INDEX = {k: i for i, k in enumerate(ACTION_KINDS)}
NUM_ACTION_KINDS = len(ACTION_KINDS)


def _clamp01(x: float) -> float:
    return 0.0 if x <= 0.0 else (1.0 if x >= 1.0 else float(x))


@dataclass
class EncodedStep:
    """Network-ready representation of one player decision with M >= 2 candidates."""
    entity_feats: Any     # (N_ent, D_ENTITY) float32 ndarray (or list[list[float]] if no NumPy)
    entity_buckets: Any   # (N_ent,) int64 ndarray (or list[int])
    cand_kinds: Any       # (M,) int64 ndarray (or list[int])
    cand_srcs: Any        # (M,) int64 ndarray (or list[int])
    cand_dsts: Any        # (M,) int64 ndarray (or list[int])
    cand_ctxs: Any        # (M, D_CAND_CTX) float32 ndarray (or list[list[float]])


def _cheer_color(db: CardFeatureDB, card_number: str | None) -> str:
    if not card_number:
        return ''
    raw = db.raw_of(card_number)
    cols = raw.get('color') or []
    if isinstance(cols, str):
        return cols.title()
    return cols[0].title() if cols else ''


def _member_names(db: CardFeatureDB, member: dict[str, Any] | None) -> set[str]:
    if not member:
        return set()
    names = set(member.get('name') or ())
    cnum = member.get('card_number')
    if cnum:
        names.update(db.raw_of(cnum).get('name') or ())
    return names


def _art_readiness(member: dict[str, Any], cheer_counts: Counter, total_cheers: int | None = None) -> list[tuple[int, int]]:
    """Return [(gap, printed_damage)] for art slots 0 and 1."""
    total = sum(cheer_counts.values()) if total_cheers is None else int(total_cheers)
    arts = member.get('arts') or {}
    out = []
    for idx in (0, 1):
        art = arts.get(idx) if idx in arts else arts.get(str(idx))
        if not art:
            out.append((-1, 0))
            continue
        cost = str(art.get('cost', '') or '')
        req = Counter(COLORS[c] for c in cost if c in COLORS)
        gap = max(len(cost) - total, sum((req - cheer_counts).values()))
        out.append((gap, int(art.get('damage', 0) or 0)))
    return out


def _raw_art_readiness(raw: dict[str, Any], cheer_counts: Counter, total_cheers: int | None = None) -> list[tuple[int, int]]:
    """Return [(gap, printed_damage)] for printed arts of a raw catalog card (e.g. a Bloom card in hand)."""
    total = sum(cheer_counts.values()) if total_cheers is None else int(total_cheers)
    arts = raw.get('arts') or []
    if isinstance(arts, dict):
        arts = [arts[k] for k in sorted(arts.keys(), key=lambda x: int(x))]
    out = []
    for art in arts:
        cost = str(art.get('cost', '') or '')
        req = Counter(COLORS[c] for c in cost if c in COLORS)
        gap = max(len(cost) - total, sum((req - cheer_counts).values()))
        out.append((gap, int(art.get('damage', 0) or 0)))
    return out


def _stage_cheer_counter(db: CardFeatureDB, member: dict[str, Any] | None) -> Counter:
    c: Counter = Counter()
    if not member:
        return c
    for att in member.get('attached') or ():
        if att.get('card_type') == 'Cheer' and att.get('card_number'):
            col = _cheer_color(db, att['card_number'])
            if col:
                c[col] += 1
    return c


def _effective_cheer_counts(
    db: CardFeatureDB,
    side_dict: dict[str, Any],
    member: dict[str, Any] | None,
    extra_color: str = '',
) -> tuple[Counter, int]:
    """Return (effective_color_counts, actual_total_cheer_count), respecting FUWAMOCO Red-as-Blue Stage Skill."""
    base = _stage_cheer_counter(db, member)
    if extra_color:
        base[extra_color] += 1
    total = sum(base.values())
    eff_c = Counter(base)
    if side_dict.get('oshi') == 'hBP08-003' and eff_c.get('Red', 0) > 0:
        names = _member_names(db, member)
        if names & {'フワワ・アビスガード', 'モココ・アビスガード', 'Fuwawa Abyssgard', 'Mococo Abyssgard'}:
            eff_c['Blue'] = eff_c.get('Blue', 0) + eff_c['Red']
    return eff_c, total


def _archive_tag_support_count(db: CardFeatureDB, side_dict: dict[str, Any], tag: str) -> int:
    cnt = 0
    for cnum in side_dict.get('archive') or ():
        raw = db.raw_of(cnum)
        if raw.get('cardType') == 'Support' and tag in (raw.get('tags') or ()):
            cnt += 1
    return cnt


def _estimate_art_damage(
    db: CardFeatureDB,
    att_side: dict[str, Any],
    def_side: dict[str, Any],
    eff: dict[str, Any],
    source_zone: str,
    member: dict[str, Any],
    art_idx: int,
    target: dict[str, Any] | None = None,
    is_active_side: bool = True,
    view: dict[str, Any] | None = None,
    att_pid: str = '',
) -> int:
    """Estimate deterministic Art damage purely from public view (base + weakness + buffs + Tools + Stage Skill + Art self-bonus)."""
    arts = member.get('arts') or {}
    art = arts.get(art_idx) if art_idx in arts else arts.get(str(art_idx))
    if not art:
        return 0
    dmg = int(art.get('damage', 0) or 0)
    if target is not None and art.get('advantage') in (target.get('color') or ()):
        dmg += int(art.get('advantageAmount', 0) or 0)
    if is_active_side:
        dmg += int((eff.get('bonus_by_zone') or {}).get(source_zone, 0) or 0)

    names = _member_names(db, member)
    eff_cc, _ = _effective_cheer_counts(db, att_side, member)

    # Passive Oshi Stage Skill: Lamy (+20 / +50 if >=5 #ラミィのお酒 Supports in Archive)
    if att_side.get('oshi') == 'hBP09-007' and (names & {'雪花ラミィ', 'Yukihana Lamy'}):
        dmg += 50 if _archive_tag_support_count(db, att_side, '#ラミィのお酒') >= 5 else 20

    # Attached Support static damage buffs (Make-up, Bloom&Gloom)
    for att in member.get('attached') or ():
        if att.get('card_type') != 'Support':
            continue
        anum = att.get('card_number')
        if anum == 'hBP09-109' and (names & {'綺々羅々ヴィヴィ', 'Kikirara Vivi'}):
            dmg += 20
        elif anum == 'hBP08-105' and ('IRyS' in names) and eff_cc.get('White', 0) > 0 and eff_cc.get('Purple', 0) > 0:
            dmg += 20

    # Deterministic Art self-bonuses
    cnum = member.get('card_number') or ''
    opp_hand = int(def_side.get('hand_count', 0) or 0)
    if cnum == 'hSD01-011' and art_idx == 1:
        if any(m and ('AZKi' in _member_names(db, m)) for m in att_side['zones'].values()):
            dmg += 50
    elif cnum == 'hBP08-039' and art_idx == 0:
        dmg += 20 * eff_cc.get('Blue', 0)
    elif cnum == 'hBP08-057' and art_idx == 0:
        if eff_cc.get('Red', 0) > 0:
            dmg += 20
    elif cnum == 'hBP08-059' and art_idx == 0 and is_active_side and view is not None:
        # Fuwawa 2nd: +50 if Mococo used an Art earlier this turn
        for ev in reversed(view.get('public_events') or ()):
            if ev.get('type') == 'turn_started':
                break
            if ev.get('type') == 'attack' and (not att_pid or ev.get('player_id') == att_pid):
                att_num = ev.get('attacker') or ev.get('card_number') or ''
                if set(db.raw_of(att_num).get('name') or ()) & {'モココ・アビスガード', 'Mococo Abyssgard'}:
                    dmg += 50
                    break
    elif cnum == 'hBP08-014' and art_idx == 0:
        dmg += 20 * eff_cc.get('Purple', 0)
    elif cnum == 'hBP09-064' and art_idx == 0:
        if opp_hand >= 4:
            dmg += 20
    elif cnum == 'hBP10-068' and art_idx == 0:
        if opp_hand >= 7:
            dmg += 50
    elif cnum == 'hBP09-070' and art_idx == 0:
        if opp_hand >= 10:
            dmg += 100
        elif opp_hand >= 7:
            dmg += 70
    elif cnum == 'hSD10-009' and art_idx == 0:
        dmg += 10 * opp_hand
    return max(0, dmg)


def encode_board_entities(
    view: dict[str, Any],
    pid: str,
    db: CardFeatureDB,
    pool_cards: list[dict[str, Any]] = (),
    pool_eligible: set[int] | None = None,
    needed_left: int = 0,
    in_draft: bool = False,
) -> tuple[Any, Any, dict[int, int], dict[Any, int]]:
    """Encode the board + hand + optional prompt pool into (feats, buckets, hand_id_to_tok, pool_key_to_tok)."""
    opp_id = 'B' if pid == 'A' else 'A'
    own = view['players'][pid]
    opp = view['players'][opp_id]
    eff = view.get('effect_state') or {
        'limited_used': False, 'oshi_used': False, 'sp_used_by': [], 'bonus_by_zone': {}
    }

    hand_list = list(own.get('hand') or ())[:MAX_HAND_TOKENS]
    pool_list = list(pool_cards)[:MAX_POOL_TOKENS]
    n_ent = DYNAMIC_BASE + len(hand_list) + len(pool_list)

    feats: list[list[float]] = [[0.0] * D_ENTITY for _ in range(n_ent)]
    buckets: list[int] = [0] * n_ent
    off = D_CARD_STATIC

    def set_static(tok_i: int, static_seq) -> None:
        row = feats[tok_i]
        row[:off] = list(static_seq)

    def max_front_dmg(side_dict, def_dict, side_pid: str, is_active_side: bool) -> int:
        best = 0
        for fz in ('Center', 'Collab'):
            m = side_dict['zones'].get(fz)
            if not m or m.get('face_down') or m.get('rested'):
                continue
            eff_cc, tot_c = _effective_cheer_counts(db, side_dict, m)
            for a_idx, (gap, _) in enumerate(_art_readiness(m, eff_cc, tot_c)):
                if gap == 0:
                    est = _estimate_art_damage(
                        db, side_dict, def_dict, eff, fz, m, a_idx,
                        target=None, is_active_side=is_active_side, view=view, att_pid=side_pid,
                    )
                    if est > best:
                        best = est
        return best

    own_active = (view.get('active_player_id') == pid)
    own_ready_dmg = max_front_dmg(own, opp, pid, own_active)
    opp_ready_dmg = max_front_dmg(opp, own, opp_id, not own_active)

    opp_front_min_hp = min(
        (max(1, int(opp['zones'][z].get('hp', 999)) - int(opp['zones'][z].get('damage', 0)))
         for z in ('Center', 'Collab') if opp['zones'].get(z) and not opp['zones'][z].get('face_down')),
        default=999,
    )

    own_oshi_names = set(db.raw_of(own['oshi']).get('name') or ())
    own_stage_names: set[str] = set()
    own_stage_levels: dict[str, set[int]] = {}
    for z, m in own['zones'].items():
        if m and m.get('card_number'):
            for nm in (m.get('name') or db.raw_of(m['card_number']).get('name') or ()):
                own_stage_names.add(nm)
                own_stage_levels.setdefault(nm, set()).add(int(m.get('level', 0) or 0))

    # --- Token 0: [CLS] Global Match Context ---
    cls_row = feats[CLS_TOKEN]
    cls_row[off + 0] = 1.0
    cls_row[off + 6] = 1.0
    cls_row[off + 16] = min(float(view.get('current_turn', 0)) / 50.0, 1.0)
    cls_row[off + 17] = 1.0 if view.get('first_player_id') == pid else 0.0
    cls_row[off + 18] = 1.0 if own_active else 0.0
    cls_row[off + 19] = 1.0 if own.get('first_turn') else 0.0
    cls_row[off + 20] = 1.0 if opp.get('first_turn') else 0.0
    cls_row[off + 21] = 1.0 if view.get('collab_used') else 0.0
    cls_row[off + 22] = 1.0 if eff.get('limited_used') else 0.0
    cls_row[off + 23] = 1.0 if eff.get('oshi_used') else 0.0
    cls_row[off + 24] = 1.0 if pid in (eff.get('sp_used_by') or ()) else 0.0

    pending_choice = view.get('pending_choice') or {}
    rev_cheer = (view.get('pending_cheer') or {}).get('card_number') or pending_choice.get('card_number')
    if pending_choice.get('step') == 'send_top':
        rev_cheer = next(
            (e['card_number'] for e in reversed(view.get('public_events') or ())
             if e.get('type') == 'effect_cheer_revealed'),
            None,
        )
    if rev_cheer:
        rcol = _cheer_color(db, rev_cheer)
        if rcol in COLOR_NAMES:
            cls_row[off + 25 + COLOR_NAMES.index(rcol)] = 1.0
        cls_row[off + 31] = 1.0

    tphase = view.get('turn_phase') or ''
    cls_row[off + 32] = 1.0 if view.get('phase') != 'playing' else 0.0
    cls_row[off + 33] = 1.0 if tphase == 'MAIN' else 0.0
    cls_row[off + 34] = 1.0 if tphase == 'PERFORMANCE' else 0.0
    cls_row[off + 35] = 1.0 if (in_draft or bool(pending_choice)) else 0.0
    cls_row[off + 36] = min(own_ready_dmg / 300.0, 1.0)
    cls_row[off + 37] = min(opp_ready_dmg / 300.0, 1.0)
    cls_row[off + 38] = _clamp01((own['life_count'] - opp['life_count'] + 6) / 12.0)
    cls_row[off + 39] = sum(1 for c in own['zones'].values() if c) / 6.0
    cls_row[off + 40] = sum(1 for c in opp['zones'].values() if c) / 6.0
    cls_row[off + 41] = _clamp01((own['hand_count'] - opp['hand_count'] + 10) / 20.0)

    # --- Tokens 1 & 2: Own Oshi & Opp Oshi ---
    for tok_idx, side_d, is_own_side, seat_id in (
        (OWN_OSHI_TOKEN, own, True, pid),
        (OPP_OSHI_TOKEN, opp, False, opp_id),
    ):
        oshi_num = side_d['oshi']
        set_static(tok_idx, db.static_features(oshi_num))
        buckets[tok_idx] = db.bucket(oshi_num)
        row = feats[tok_idx]
        row[off + 1] = 1.0
        row[off + (6 if is_own_side else 7)] = 1.0
        raw_o = db.raw_of(oshi_num)
        skills = raw_o.get('skills') or ()
        hpwr = side_d['holopower_count']
        norm_sk = next((s for s in skills if not s.get('sp') and not s.get('stageSkill')), None)
        sp_sk = next((s for s in skills if s.get('sp') and not s.get('stageSkill')), None)
        stg_sk = next((s for s in skills if s.get('stageSkill')), None)
        sp_used = seat_id in (eff.get('sp_used_by') or ())
        row[off + 16] = 1.0 if sp_used else 0.0
        row[off + 17] = 1.0 if (norm_sk and hpwr >= int(norm_sk.get('cost', 99)) and not eff.get('oshi_used')) else 0.0
        row[off + 18] = 1.0 if (sp_sk and hpwr >= int(sp_sk.get('cost', 99)) and not sp_used) else 0.0
        row[off + 19] = 1.0 if (stg_sk and hpwr >= int(stg_sk.get('cost', 99))) else 0.0
        row[off + 20] = min(hpwr / 15.0, 1.0)
        row[off + 21] = min(side_d['life_count'] / 6.0, 1.0)
        row[off + 22] = min(side_d['deck_count'] / 50.0, 1.0)
        row[off + 23] = min(side_d['cheer_deck_count'] / 20.0, 1.0)
        row[off + 24] = min(side_d['hand_count'] / 15.0, 1.0)
        # Explicit low-deck danger indicator (0.0 when deck >= 10, ramps to 1.0 at deck <= 2)
        row[off + 25] = _clamp01((10.0 - float(side_d['deck_count'])) / 8.0)

    # --- Tokens 3..18: Own & Opp 8 Stage Zones ---
    for base_tok, side_d, is_own_side in (
        (OWN_STAGE_BASE, own, True),
        (OPP_STAGE_BASE, opp, False),
    ):
        is_side_active = (own_active if is_own_side else not own_active)
        bonuses = eff.get('bonus_by_zone', {}) if is_side_active else {}
        for z_i, z_name in enumerate(ZONES):
            tok_idx = base_tok + z_i
            row = feats[tok_idx]
            row[off + 2] = 1.0
            row[off + (6 if is_own_side else 7)] = 1.0
            row[off + 8 + z_i] = 1.0
            m = side_d['zones'].get(z_name)
            if not m:
                continue
            cnum = m.get('card_number')
            if cnum:
                set_static(tok_idx, db.static_features(cnum))
                buckets[tok_idx] = db.bucket(cnum)
            row[off + 16] = 1.0
            row[off + 17] = 1.0 if m.get('face_down') else 0.0
            row[off + 18] = 1.0 if m.get('rested') else 0.0
            row[off + 19] = 1.0 if m.get('entered_this_turn') else 0.0
            row[off + 20] = 1.0 if m.get('bloomed_this_turn') else 0.0
            dmg = float(m.get('damage', 0) or 0)
            hp = float(m.get('hp', 0) or 0)
            rem_hp = max(0.0, hp - dmg)
            row[off + 21] = min(dmg / 500.0, 1.0)
            row[off + 22] = min(rem_hp / 500.0, 1.0)
            row[off + 23] = min(len(m.get('stack') or ()) / 4.0, 1.0)
            t_bonus = float(bonuses.get(z_name, 0) or 0)
            row[off + 24] = min(max(0.0, t_bonus) / 200.0, 1.0)

            cc = _stage_cheer_counter(db, m)
            for c_i, cname in enumerate(COLOR_NAMES):
                row[off + 25 + c_i] = min(cc[cname] / 6.0, 1.0)
            row[off + 31] = min(sum(cc.values()) / 10.0, 1.0)

            supp_counts: Counter = Counter()
            for att in m.get('attached') or ():
                if att.get('card_type') == 'Support' and att.get('card_number'):
                    st = str(db.raw_of(att['card_number']).get('supportType', '')).title()
                    supp_counts[st] += 1
            row[off + 32] = min(supp_counts['Tool'] / 2.0, 1.0)
            row[off + 33] = min(supp_counts['Mascot'] / 2.0, 1.0)
            row[off + 34] = min(supp_counts['Fan'] / 3.0, 1.0)

            if cnum and not m.get('face_down'):
                eff_cc, tot_c = _effective_cheer_counts(db, side_d, m)
                arts_r = _art_readiness(m, eff_cc, tot_c)
                (g0, _), (g1, _) = arts_r[0], arts_r[1]
                row[off + 35] = 1.0 if g0 == 0 else 0.0
                row[off + 36] = min(max(0, g0) / 4.0, 1.0) if g0 >= 0 else 1.0
                row[off + 37] = 1.0 if g1 == 0 else 0.0
                row[off + 38] = min(max(0, g1) / 4.0, 1.0) if g1 >= 0 else 1.0
                def_side_d = opp if is_own_side else own
                side_pid_s = pid if is_own_side else opp_id
                best_d = max(
                    (
                        _estimate_art_damage(
                            db, side_d, def_side_d, eff, z_name, m, a_idx,
                            target=None, is_active_side=is_side_active, view=view, att_pid=side_pid_s,
                        )
                        for a_idx, (g, _) in enumerate(arts_r) if g == 0
                    ),
                    default=0,
                )
                row[off + 39] = min(best_d / 300.0, 1.0)
                if is_own_side:
                    row[off + 40] = 1.0 if (best_d >= opp_front_min_hp and z_name in ('Center', 'Collab')) else 0.0
                    row[off + 41] = 1.0 if (rem_hp > 0 and opp_ready_dmg >= rem_hp and z_name in ('Center', 'Collab')) else 0.0
                else:
                    row[off + 41] = 1.0 if (rem_hp > 0 and own_ready_dmg >= rem_hp and z_name in ('Center', 'Collab')) else 0.0

    # --- Tokens 19 & 20: Own & Opp Archives ---
    for tok_idx, side_d, is_own_side in (
        (OWN_ARCHIVE_TOKEN, own, True),
        (OPP_ARCHIVE_TOKEN, opp, False),
    ):
        arch = side_d.get('archive') or ()
        row = feats[tok_idx]
        row[off + 5] = 1.0
        row[off + (6 if is_own_side else 7)] = 1.0
        if arch:
            inv_len = 1.0 / len(arch)
            acc_static = [0.0] * D_CARD_STATIC
            n_holo = n_supp = n_cheer = n_lim = n_buzz = 0
            arch_colors: Counter = Counter()
            for cn in arch:
                sf = db.static_features(cn)
                for k_i in range(D_CARD_STATIC):
                    acc_static[k_i] += sf[k_i]
                r = db.raw_of(cn)
                ct = r.get('cardType')
                if ct == 'Holomem':
                    n_holo += 1
                    if r.get('buzz'):
                        n_buzz += 1
                elif ct == 'Support':
                    n_supp += 1
                    if r.get('limited'):
                        n_lim += 1
                elif ct == 'Cheer':
                    n_cheer += 1
                    col = _cheer_color(db, cn)
                    if col:
                        arch_colors[col] += 1
            row[:off] = [v * inv_len for v in acc_static]
            row[off + 16] = min(len(arch) / 50.0, 1.0)
            row[off + 17] = min(n_holo / 30.0, 1.0)
            row[off + 18] = min(n_supp / 20.0, 1.0)
            row[off + 19] = min(n_cheer / 20.0, 1.0)
            row[off + 20] = min(n_lim / 15.0, 1.0)
            row[off + 21] = min(n_buzz / 10.0, 1.0)
            for c_i, cname in enumerate(COLOR_NAMES):
                row[off + 25 + c_i] = min(arch_colors[cname] / 6.0, 1.0)
            row[off + 31] = min(n_cheer / 10.0, 1.0)

    # --- Dynamic Hand Tokens ---
    hand_id_to_tok: dict[int, int] = {}
    hand_num_counts = Counter(c['card_number'] for c in hand_list)
    for h_i, h_card in enumerate(hand_list):
        tok_idx = DYNAMIC_BASE + h_i
        cnum = h_card['card_number']
        cid = h_card['card_id']
        hand_id_to_tok[cid] = tok_idx
        set_static(tok_idx, db.static_features(cnum))
        buckets[tok_idx] = db.bucket(cnum)
        row = feats[tok_idx]
        row[off + 3] = 1.0
        row[off + 6] = 1.0
        raw_h = db.raw_of(cnum)
        h_names = set(raw_h.get('name') or ())
        h_lvl = raw_h.get('level')
        can_bloom_stage = False
        if raw_h.get('cardType') == 'Holomem' and h_lvl in (1, 2) and not own.get('first_turn'):
            for nm in h_names:
                lvls = own_stage_levels.get(nm, set())
                if (h_lvl - 1) in lvls or h_lvl in lvls:
                    can_bloom_stage = True
                    break
        row[off + 16] = 1.0 if can_bloom_stage else 0.0
        row[off + 17] = 1.0 if bool(h_names & own_stage_names) else 0.0
        row[off + 18] = 1.0 if bool(h_names & own_oshi_names) else 0.0
        row[off + 20] = min(hand_num_counts[cnum] / 4.0, 1.0)
        row[off + 21] = h_i / max(1.0, float(MAX_HAND_TOKENS))

    # --- Dynamic Pool / Inspected Tokens ---
    pool_key_to_tok: dict[Any, int] = {}
    pool_base = DYNAMIC_BASE + len(hand_list)
    pool_num_counts = Counter(p['card_number'] for p in pool_list if p.get('card_number'))
    for p_i, p_item in enumerate(pool_list):
        tok_idx = pool_base + p_i
        cnum = p_item.get('card_number') or ''
        pkey = p_item.get('key', p_item.get('card_id', cnum))
        pool_key_to_tok[pkey] = tok_idx
        if cnum:
            set_static(tok_idx, db.static_features(cnum))
            buckets[tok_idx] = db.bucket(cnum)
        row = feats[tok_idx]
        row[off + 4] = 1.0
        row[off + 6] = 1.0
        raw_p = db.raw_of(cnum) if cnum else {}
        p_names = set(raw_p.get('name') or ())
        row[off + 17] = 1.0 if bool(p_names & own_stage_names) else 0.0
        row[off + 18] = 1.0 if bool(p_names & own_oshi_names) else 0.0
        is_elig = True if pool_eligible is None else (p_item.get('card_id') in pool_eligible)
        row[off + 19] = 1.0 if is_elig else 0.0
        row[off + 20] = min(pool_num_counts.get(cnum, 1) / 4.0, 1.0)
        row[off + 21] = p_i / max(1.0, float(len(pool_list)))
        row[off + 22] = min(needed_left / 5.0, 1.0)

    if np is not None:
        return (
            np.asarray(feats, dtype=np.float32),
            np.asarray(buckets, dtype=np.int64),
            hand_id_to_tok,
            pool_key_to_tok,
        )
    return feats, buckets, hand_id_to_tok, pool_key_to_tok


class DecisionSession:
    """Card-pool-agnostic decision compiler translating legal_actions into pointer steps."""

    def __init__(self, view: dict[str, Any], legal_actions: list[dict[str, Any]], db: CardFeatureDB | None = None):
        self.view = view
        self.pid = view['current_player_id']
        self.opp_id = 'B' if self.pid == 'A' else 'A'
        self.legal = legal_actions
        self.db = db or get_card_feature_db()
        self._draft: dict[str, Any] | None = None
        self.final_action: dict[str, Any] | None = None
        self.current_encoded: EncodedStep | None = None
        self._candidate_resolvers: list[Any] = []
        self._prepare_next()

    def _own_zone_tok(self, zone: str | None) -> int:
        return OWN_STAGE_BASE + ZONE_INDEX[zone] if zone in ZONE_INDEX else CLS_TOKEN

    def _opp_zone_tok(self, zone: str | None) -> int:
        return OPP_STAGE_BASE + ZONE_INDEX[zone] if zone in ZONE_INDEX else CLS_TOKEN

    def _search_holomem_ctx(self, cnum: str | None, extra_hand_nums: list[str] = ()) -> tuple[float, float]:
        """Round C #1 (Pure Observation): Playability (ctx[10]) & Pair/Duplicate (ctx[11]) for Holomem tutor picks."""
        if not cnum:
            return 0.0, 0.0
        raw = self.db.raw_of(cnum)
        if raw.get('cardType') != 'Holomem':
            return 0.0, 0.0
        own = self.view['players'][self.pid]
        stage_lvls: dict[str, set[int]] = {}
        for m in own['zones'].values():
            if m and m.get('card_number'):
                mlvl = int(m.get('level', 0) or 0)
                for nm in (m.get('name') or self.db.raw_of(m['card_number']).get('name') or ()):
                    stage_lvls.setdefault(nm, set()).add(mlvl)
        hand_lvls: dict[str, set[int]] = {}
        hand_counts: Counter = Counter()
        for hc in own.get('hand') or ():
            hnum = hc.get('card_number')
            if not hnum:
                continue
            hand_counts[hnum] += 1
            hraw = self.db.raw_of(hnum)
            if hraw.get('cardType') == 'Holomem':
                hlvl = int(hraw.get('level', 0) or 0)
                for nm in (hraw.get('name') or ()):
                    hand_lvls.setdefault(nm, set()).add(hlvl)
        for hnum in extra_hand_nums:
            if not hnum:
                continue
            hand_counts[hnum] += 1
            hraw = self.db.raw_of(hnum)
            if hraw.get('cardType') == 'Holomem':
                hlvl = int(hraw.get('level', 0) or 0)
                for nm in (hraw.get('name') or ()):
                    hand_lvls.setdefault(nm, set()).add(hlvl)

        lvl = int(raw.get('level', 0) or 0)
        names = set(raw.get('name') or ())
        if lvl == 0:
            c10 = 1.0
        elif any(((lvl - 1) in stage_lvls.get(nm, ()) or lvl in stage_lvls.get(nm, ())) for nm in names):
            c10 = 1.0
        elif any((lvl - 1) in hand_lvls.get(nm, ()) for nm in names):
            c10 = 0.5
        else:
            c10 = -1.0

        completes_hand_pair = any(
            (lvl + 1) in hand_lvls.get(nm, ()) and lvl not in stage_lvls.get(nm, ())
            for nm in names
        )
        if completes_hand_pair:
            c11 = 0.5
        elif lvl >= 1 and hand_counts[cnum] >= 1:
            c11 = -0.5
        else:
            c11 = 0.0
        return c10, c11

    def choose_candidate(self, index: int) -> bool:
        resolver = self._candidate_resolvers[index]
        resolver()
        if self.final_action is not None:
            self.current_encoded = None
            return True
        self._prepare_next()
        return self.final_action is not None

    def _finish_with(self, action: dict[str, Any]) -> None:
        self.final_action = action

    def _prepare_next(self) -> None:
        while self.final_action is None:
            if self._draft is not None:
                self._build_draft_candidates()
            else:
                self._build_root_candidates()
            if self.final_action is not None:
                return
            if len(self._candidate_resolvers) == 1:
                only = self._candidate_resolvers[0]
                self._candidate_resolvers = []
                only()
                continue
            return

    def _build_draft_candidates(self) -> None:
        d = self._draft
        mode = d['mode']

        if mode == 'baton_cheer':
            rem_ids: list[int] = d['remaining_ids']
            chosen: list[int] = d['chosen']
            needed = d['cost'] - len(chosen)
            id_to_num = d['id_to_num']
            distinct_nums = {id_to_num[cid] for cid in rem_ids}
            if needed <= 0 or needed == len(rem_ids) or len(distinct_nums) <= 1:
                final_ids = chosen + rem_ids[:max(0, needed)]
                self._draft = None
                self._finish_with({'type': 'baton_pass', 'zone': d['zone'], 'cheer_ids': final_ids})
                return
            seen_nums = set()
            pool_cards = []
            picks = []
            for cid in rem_ids:
                cnum = id_to_num[cid]
                if cnum not in seen_nums:
                    seen_nums.add(cnum)
                    pool_cards.append({'key': cid, 'card_id': cid, 'card_number': cnum})
                    picks.append((cid, cnum))
            feats, buckets, _, pool_tok = encode_board_entities(
                self.view, self.pid, self.db, pool_cards=pool_cards, needed_left=needed, in_draft=True
            )
            kinds, srcs, dsts, ctxs, resolvers = [], [], [], [], []
            dst_tok = self._own_zone_tok(d['zone'])
            for cid, _ in picks:
                kinds.append(KIND_INDEX['baton_pick_cheer'])
                srcs.append(pool_tok[cid])
                dsts.append(dst_tok)
                ctx = [0.0] * D_CAND_CTX
                ctx[15] = min(needed / 4.0, 1.0)
                ctxs.append(ctx)

                def _pick_cheer(picked_id=cid):
                    d['chosen'].append(picked_id)
                    d['remaining_ids'].remove(picked_id)

                resolvers.append(_pick_cheer)
            self._pack(feats, buckets, kinds, srcs, dsts, ctxs, resolvers)
            return

        if mode == 'penalty':
            rem_ids = d['remaining_ids']
            chosen = d['chosen']
            needed = d['count'] - len(chosen)
            id_to_num = d['id_to_num']
            distinct_nums = {id_to_num[cid] for cid in rem_ids}
            if needed <= 0 or needed == len(rem_ids) or len(distinct_nums) <= 1:
                final_ids = chosen + rem_ids[:max(0, needed)]
                self._draft = None
                self._finish_with({'type': 'choose_penalty', 'ordered_card_ids': final_ids})
                return
            feats, buckets, hand_tok, _ = encode_board_entities(
                self.view, self.pid, self.db, needed_left=needed, in_draft=True
            )
            seen_nums = set()
            kinds, srcs, dsts, ctxs, resolvers = [], [], [], [], []
            for cid in rem_ids:
                cnum = id_to_num[cid]
                if cnum in seen_nums:
                    continue
                seen_nums.add(cnum)
                kinds.append(KIND_INDEX['pick_penalty'])
                srcs.append(hand_tok.get(cid, CLS_TOKEN))
                dsts.append(CLS_TOKEN)
                ctx = [0.0] * D_CAND_CTX
                ctx[15] = min(needed / 5.0, 1.0)
                ctxs.append(ctx)

                def _pick_pen(picked_id=cid):
                    d['chosen'].append(picked_id)
                    d['remaining_ids'].remove(picked_id)

                resolvers.append(_pick_pen)
            self._pack(feats, buckets, kinds, srcs, dsts, ctxs, resolvers)
            return

        if mode in ('look_take', 'look_bottom'):
            looked: list[dict[str, Any]] = d['looked']
            eligible: set[int] = d['eligible']
            taken: list[int] = d['taken']
            bottom: list[int] = d['bottom']
            remaining = [r for r in looked if r['card_id'] not in taken and r['card_id'] not in bottom]

            if mode == 'look_take':
                rem_elig = [r for r in remaining if r['card_id'] in eligible]
                if len(taken) >= d['max_take'] or not rem_elig:
                    d['mode'] = 'look_bottom'
                    self._build_draft_candidates()
                    return
                pool_cards = [{'key': r['card_id'], 'card_id': r['card_id'], 'card_number': r['card_number']} for r in remaining]
                feats, buckets, _, pool_tok = encode_board_entities(
                    self.view, self.pid, self.db, pool_cards=pool_cards,
                    pool_eligible=eligible, needed_left=d['max_take'] - len(taken), in_draft=True,
                )
                kinds, srcs, dsts, ctxs, resolvers = [], [], [], [], []
                seen_nums = set()
                taken_nums = [r['card_number'] for r in looked if r['card_id'] in taken and r.get('card_number')]
                own_deck_d = int(self.view['players'][self.pid].get('deck_count', 50) or 0)
                deck_risk_d = _clamp01((10.0 - float(own_deck_d)) / 8.0) if own_deck_d <= 10 else 0.0
                for r in rem_elig:
                    cid, cnum = r['card_id'], r['card_number']
                    if cnum in seen_nums:
                        continue
                    seen_nums.add(cnum)
                    kinds.append(KIND_INDEX['pick_take'])
                    srcs.append(pool_tok[cid])
                    dsts.append(CLS_TOKEN)
                    pctx = [0.0] * D_CAND_CTX
                    c10, c11 = self._search_holomem_ctx(cnum, extra_hand_nums=taken_nums)
                    pctx[10] = c10 if (own_deck_d > 6 or c10 < 0.0) else 0.0
                    pctx[11] = c11 if (own_deck_d > 6 or c11 < 0.0) else 0.0
                    if deck_risk_d > 0.0:
                        pctx[15] = deck_risk_d
                    ctxs.append(pctx)

                    def _take_one(picked_id=cid):
                        d['taken'].append(picked_id)

                    resolvers.append(_take_one)
                kinds.append(KIND_INDEX['finish_take'])
                srcs.append(CLS_TOKEN)
                dsts.append(CLS_TOKEN)
                skip_ctx = [0.0] * D_CAND_CTX
                skip_ctx[2] = 1.0
                ctxs.append(skip_ctx)

                def _stop_take():
                    d['mode'] = 'look_bottom'

                resolvers.append(_stop_take)
                self._pack(feats, buckets, kinds, srcs, dsts, ctxs, resolvers)
                return

            distinct_rem = {r['card_number'] for r in remaining}
            if len(remaining) <= 1 or len(distinct_rem) <= 1:
                final_bottom = bottom + [r['card_id'] for r in remaining]
                final_take = list(taken)
                self._draft = None
                self._finish_with({
                    'type': 'effect_choice', 'step': 'look_and_order',
                    'take': final_take, 'bottom': final_bottom,
                })
                return
            pool_cards = [{'key': r['card_id'], 'card_id': r['card_id'], 'card_number': r['card_number']} for r in remaining]
            feats, buckets, _, pool_tok = encode_board_entities(
                self.view, self.pid, self.db, pool_cards=pool_cards,
                needed_left=len(remaining), in_draft=True,
            )
            kinds, srcs, dsts, ctxs, resolvers = [], [], [], [], []
            seen_nums = set()
            for r in remaining:
                cid, cnum = r['card_id'], r['card_number']
                if cnum in seen_nums:
                    continue
                seen_nums.add(cnum)
                kinds.append(KIND_INDEX['pick_bottom'])
                srcs.append(pool_tok[cid])
                dsts.append(CLS_TOKEN)
                ctxs.append([0.0] * D_CAND_CTX)

                def _bot_one(picked_id=cid):
                    d['bottom'].append(picked_id)

                resolvers.append(_bot_one)
            self._pack(feats, buckets, kinds, srcs, dsts, ctxs, resolvers)
            return

    def _build_root_candidates(self) -> None:
        own = self.view['players'][self.pid]
        opp = self.view['players'][self.opp_id]
        eff = self.view.get('effect_state') or {'bonus_by_zone': {}}
        own_deck = int(own.get('deck_count', 50) or 0)
        deck_risk = _clamp01((10.0 - float(own_deck)) / 8.0) if own_deck <= 10 else 0.0

        # Detect ready turn-order attack synergy (e.g. Mococo attacking before Fuwawa 2nd hBP08-059 unlocks +50)
        mococo_attacked_this_turn = False
        for ev in reversed(self.view.get('public_events') or ()):
            if ev.get('type') == 'turn_started':
                break
            if ev.get('type') == 'attack' and ev.get('player_id') == self.pid:
                att_num = ev.get('attacker') or ev.get('card_number') or ''
                if set(self.db.raw_of(att_num).get('name') or ()) & {'モココ・アビスガード', 'Mococo Abyssgard'}:
                    mococo_attacked_this_turn = True
                    break
        ready_atk_sources = {a['source'] for a in self.legal if a.get('type') == 'attack'}
        has_ready_mococo = any(
            (_member_names(self.db, own['zones'].get(z)) & {'モココ・アビスガード', 'Mococo Abyssgard'})
            for z in ready_atk_sources
        )
        has_ready_fuwawa2 = any(
            (own['zones'].get(z) or {}).get('card_number') == 'hBP08-059'
            for z in ready_atk_sources
        )
        fwmc_combo_pending = (not mococo_attacked_this_turn) and has_ready_mococo and has_ready_fuwawa2
        first = self.legal[0]
        first_kind = first.get('step', first['type'])

        if len(self.legal) == 1 and first_kind not in ('choose_penalty', 'look_and_order', 'baton_pass'):
            self._finish_with(first)
            return

        if first['type'] == 'choose_penalty':
            hand_map = {c['card_id']: c['card_number'] for c in (own.get('hand') or ())}
            self._draft = {
                'mode': 'penalty',
                'count': first['count'],
                'remaining_ids': list(first['candidate_card_ids']),
                'chosen': [],
                'id_to_num': hand_map,
            }
            self._build_draft_candidates()
            return

        if first_kind == 'look_and_order':
            self._draft = {
                'mode': 'look_take',
                'looked': list(first['looked']),
                'eligible': set(first['eligible']),
                'max_take': int(first['max_take']),
                'taken': [],
                'bottom': [],
            }
            self._build_draft_candidates()
            return

        pool_cards: list[dict[str, Any]] = []
        if first_kind in ('search', 'look_power', 'paint', 'green_cheer', 'recover_cheer'):
            seen_pool = set()
            for a in self.legal:
                cn = a.get('card_number')
                if cn and cn not in seen_pool:
                    seen_pool.add(cn)
                    pool_cards.append({'key': cn, 'card_id': a.get('card_id'), 'card_number': cn})

        feats, buckets, hand_tok, pool_tok = encode_board_entities(
            self.view, self.pid, self.db, pool_cards=pool_cards
        )

        hand_id_to_num = {c['card_id']: c['card_number'] for c in (own.get('hand') or ())}
        stage_att_id_to_num: dict[int, str] = {}
        for m in own['zones'].values():
            if m:
                for att in m.get('attached') or ():
                    if 'card_id' in att and att.get('card_number'):
                        stage_att_id_to_num[att['card_id']] = att['card_number']

        # Universal Collab-before-Bloom observation: Back Holomem with a [Collab Effect] + legal non-Collab Bloom while Collab is open
        collab_before_bloom_zones: set[str] = set()
        if (not self.view.get('collab_used')) and (own['zones'].get('Collab') is None):
            legal_collab_zones = {
                a['zone'] for a in self.legal
                if a.get('type') == 'collab' and a.get('zone')
            }
            for a in self.legal:
                if a.get('type') != 'bloom':
                    continue
                bz = a.get('zone')
                if not bz or bz not in legal_collab_zones:
                    continue
                base_num = (own['zones'].get(bz) or {}).get('card_number')
                b_cid = a.get('card_id')
                bloom_num = a.get('card_number') or (hand_id_to_num.get(b_cid) if b_cid is not None else None)
                if (
                    base_num
                    and self.db.static_features(base_num)[_COLLAB_TRIG_IDX] > 0.5
                    and (not bloom_num or self.db.static_features(bloom_num)[_COLLAB_TRIG_IDX] < 0.5)
                ):
                    collab_before_bloom_zones.add(bz)

        # Pre-compute per-(source, target) max Art damage when 2+ front attackers are ready (for 2-hit combined KO cue)
        atk_max_dmg: dict[tuple[str, str], int] = {}
        if len(ready_atk_sources) >= 2:
            for a in self.legal:
                if a.get('type') != 'attack':
                    continue
                sz, tz, ai = a['source'], a['target'], int(a['art_index'])
                am, tm = own['zones'].get(sz), opp['zones'].get(tz)
                if am and tm:
                    d_est = _estimate_art_damage(
                        self.db, own, opp, eff, sz, am, ai,
                        target=tm, is_active_side=True, view=self.view, att_pid=self.pid,
                    )
                    key = (sz, tz)
                    if d_est > atk_max_dmg.get(key, 0):
                        atk_max_dmg[key] = d_est

        # Pre-compute opponent front targets & opponent ready damage vs own front (for Cheer, Baton Pass, Attach Support & Bloom cues)
        has_cheer_attach = any(
            a.get('step', a['type']) in ('attach_cheer', 'attach_life', 'send_top', 'reattach')
            for a in self.legal
        )
        has_baton_pass = any(a.get('type') == 'baton_pass' for a in self.legal)
        has_attach_support = any(a.get('type') == 'attach_support' for a in self.legal)
        has_legal_bloom = any(a.get('type') == 'bloom' for a in self.legal)
        opp_front_targets: list[tuple[str, dict[str, Any], int]] = []
        if has_cheer_attach or has_baton_pass or has_attach_support or has_legal_bloom:
            for oz in ('Center', 'Collab'):
                om = opp['zones'].get(oz)
                if om and not om.get('face_down'):
                    orem = max(1, int(om.get('hp', 100) or 100) - int(om.get('damage', 0) or 0))
                    opp_front_targets.append((oz, om, orem))

        def _opp_threat_vs(def_member: dict[str, Any]) -> int:
            best_t = 0
            for ofz in ('Center', 'Collab'):
                om = opp['zones'].get(ofz)
                if not om or om.get('face_down') or om.get('rested'):
                    continue
                occ, otot = _effective_cheer_counts(self.db, opp, om)
                for a_i, (g, _) in enumerate(_art_readiness(om, occ, otot)):
                    if g == 0:
                        d_t = _estimate_art_damage(
                            self.db, opp, own, eff, ofz, om, a_i,
                            target=def_member, is_active_side=False, view=self.view, att_pid=self.opp_id,
                        )
                        if d_t > best_t:
                            best_t = d_t
            return best_t

        def _own_ready_dmg_and_ko(zone_name: str, member: dict[str, Any] | None) -> tuple[int, bool]:
            if not member or member.get('face_down') or member.get('rested') or own.get('first_turn') or not opp_front_targets:
                return 0, False
            mcc, mtot = _effective_cheer_counts(self.db, own, member)
            best_d = 0
            can_ko = False
            for a_i, (g, _) in enumerate(_art_readiness(member, mcc, mtot)):
                if g != 0:
                    continue
                for _, om, orem in opp_front_targets:
                    d_est = _estimate_art_damage(
                        self.db, own, opp, eff, zone_name, member, a_i,
                        target=om, is_active_side=True, view=self.view, att_pid=self.pid,
                    )
                    if d_est > best_d:
                        best_d = d_est
                    if d_est >= orem:
                        can_ko = True
            return best_d, can_ko

        bp_center_threatened = False
        bp_center_high_value = False
        bp_center_is_buzz = False
        bp_center_dmg = 0
        bp_center_ko = False
        if has_baton_pass:
            bp_c = own['zones'].get('Center')
            if bp_c and not bp_c.get('face_down'):
                bp_c_rem = max(1, int(bp_c.get('hp', 100) or 100) - int(bp_c.get('damage', 0) or 0))
                bp_center_threatened = _opp_threat_vs(bp_c) >= bp_c_rem
                bp_center_is_buzz = bool(self.db.raw_of(bp_c.get('card_number', '')).get('buzz'))
                bp_c_lvl = int(bp_c.get('level', 0) or 0)
                bp_c_ch = sum(_stage_cheer_counter(self.db, bp_c).values())
                bp_center_high_value = bp_center_is_buzz or bp_c_lvl >= 2 or bp_c_ch >= 3
                bp_center_dmg, bp_center_ko = _own_ready_dmg_and_ko('Center', bp_c)

        # Cue A (Pure Observation): Draw/Search-before-Bloom information cue when deck > 10.
        # Excludes hand-reset/shuffle Supports (e.g. Manechan) where dumping hand before Support is often right,
        # and excludes Bloom cards that themselves have a Bloom-triggered draw/search/look_top effect.
        info_draw_support_nums: set[str] = set()
        if has_legal_bloom and own_deck > 10:
            for a in self.legal:
                if a.get('type') != 'play_support':
                    continue
                scid = a.get('card_id')
                snum = a.get('card_number') or (hand_id_to_num.get(scid) if scid is not None else None)
                if not snum:
                    continue
                sf = self.db.static_features(snum)
                if not (sf[_DRAW_MECH_IDX] > 0.5 or sf[_SEARCH_MECH_IDX] > 0.5 or sf[_LOOK_TOP_MECH_IDX] > 0.5):
                    continue
                sraw = self.db.raw_of(snum)
                snames = ' '.join(str(x) for x in (sraw.get('name') or ()))
                seff = str(sraw.get('effect') or '')
                if (
                    'マネちゃん' in snames
                    or 'Manechan' in snames
                    or '手札をすべてデッキに戻' in seff
                    or 'shuffle your hand' in seff.lower()
                ):
                    continue
                info_draw_support_nums.add(snum)

        # Cue B (Pure Observation): Overkill Collab & Last-Funded-Backup Carry risk cues.
        # 1) collab_overkill: opp Collab is empty AND own Center alone already KOs opp Center.
        # 2) back_cheer_counts: per-Back-zone Cheer counts to flag Collabing the ONLY funded/Lv2 carry.
        collab_overkill = False
        back_cheer_counts: dict[str, int] = {}
        has_legal_collab = any(a.get('type') == 'collab' for a in self.legal)
        if has_legal_collab and (not self.view.get('collab_used')) and (own['zones'].get('Collab') is None):
            for z, bm in own['zones'].items():
                if z.startswith('Back') and bm and not bm.get('rested'):
                    back_cheer_counts[z] = sum(_stage_cheer_counter(self.db, bm).values())
            opp_center = opp['zones'].get('Center')
            own_center = own['zones'].get('Center')
            if (
                opp['zones'].get('Collab') is None
                and opp_center and not opp_center.get('face_down')
                and own_center and not own_center.get('face_down') and not own_center.get('rested')
                and not own.get('first_turn')
            ):
                oc_rem_hp = max(1, int(opp_center.get('hp', 100) or 100) - int(opp_center.get('damage', 0) or 0))
                cc_c, tot_c = _effective_cheer_counts(self.db, own, own_center)
                for a_idx, (gap, _) in enumerate(_art_readiness(own_center, cc_c, tot_c)):
                    if gap == 0:
                        est_d = _estimate_art_damage(
                            self.db, own, opp, eff, 'Center', own_center, a_idx,
                            target=opp_center, is_active_side=True, view=self.view, att_pid=self.pid,
                        )
                        if est_d >= oc_rem_hp:
                            collab_overkill = True
                            break

        empty_back = next((z for z, c in own['zones'].items() if z.startswith('Back') and not c), None)

        pending_choice = self.view.get('pending_choice') or {}
        rev_cheer = (self.view.get('pending_cheer') or {}).get('card_number') or pending_choice.get('card_number')
        if first_kind == 'send_top':
            rev_cheer = next(
                (e['card_number'] for e in reversed(self.view.get('public_events') or ())
                 if e.get('type') == 'effect_cheer_revealed'),
                None,
            )
        rev_color = _cheer_color(self.db, rev_cheer)

        kinds, srcs, dsts, ctxs, resolvers = [], [], [], [], []
        seen_signatures: set[tuple[Any, ...]] = set()

        for act in self.legal:
            akind = act.get('step', act['type'])

            if (act['type'] in ('place_back', 'deploy') or akind == 'move_back') and act.get('zone') and act['zone'] != empty_back:
                continue

            cid = act.get('card_id')
            cnum = act.get('card_number') or (hand_id_to_num.get(cid) if cid is not None else None)
            cheer_num = stage_att_id_to_num.get(act['cheer_id']) if 'cheer_id' in act else None

            sig = (
                akind,
                cnum if cid is not None else ('NONE' if 'card_id' in act else ''),
                act.get('source', ''),
                cheer_num or '',
                act.get('zone', ''),
                act.get('art_index', -1),
                act.get('target', ''),
                act.get('redraw', None),
                act.get('roll', None),
                act.get('declare', -1),
            )
            if sig in seen_signatures:
                continue
            seen_signatures.add(sig)

            kind_idx = KIND_INDEX[akind]
            src_idx = CLS_TOKEN
            dst_idx = CLS_TOKEN
            ctx = [0.0] * D_CAND_CTX

            if cid is not None and cid in hand_tok:
                src_idx = hand_tok[cid]
            elif cnum and cnum in pool_tok:
                src_idx = pool_tok[cnum]
            elif 'source' in act:
                src_idx = self._own_zone_tok(act['source'])
            elif akind in ('oshi_skill', 'sp_oshi_skill', 'stage_skill'):
                src_idx = OWN_OSHI_TOKEN
            elif akind == 'baton_pass':
                src_idx = self._own_zone_tok('Center')
            elif akind == 'move_back':
                src_idx = self._own_zone_tok('Collab')

            if akind == 'attack':
                art_i = int(act['art_index'])
                dst_idx = self._opp_zone_tok(act['target'])
                ctx[0 if art_i == 0 else 1] = 1.0
                attacker = own['zones'][act['source']]
                target = opp['zones'][act['target']]
                dmg = _estimate_art_damage(
                    self.db, own, opp, eff, act['source'], attacker, art_i,
                    target=target, is_active_side=True, view=self.view, att_pid=self.pid,
                )
                rem_hp = max(1, int(target.get('hp', 100)) - int(target.get('damage', 0)))
                is_ko = dmg >= rem_hp
                is_buzz = bool(self.db.raw_of(target.get('card_number', '')).get('buzz'))
                ctx[10] = min(dmg / 300.0, 1.0)
                ctx[11] = 1.0 if is_ko else 0.0
                ctx[12] = (1.0 if is_buzz else 0.5) if is_ko else 0.0
                if (not is_ko) and len(ready_atk_sources) >= 2:
                    partner_dmg = max(
                        (d for (sz, tz), d in atk_max_dmg.items() if sz != act['source'] and tz == act['target']),
                        default=0,
                    )
                    if partner_dmg > 0 and (dmg + partner_dmg) >= rem_hp:
                        ctx[13] = 1.0
                # Round B #2 (Pure Observation): Target investment value on 1-hit / 2-hit KO (prioritize Lv2/funded carries over 0-Cheer Debuts)
                if is_ko or ctx[13] > 0.5:
                    tgt_lvl = int(target.get('level', 0) or 0)
                    tgt_ch = sum(_stage_cheer_counter(self.db, target).values())
                    ctx[14] = min((tgt_lvl + tgt_ch) / 6.0, 1.0)
                if fwmc_combo_pending:
                    # Place on positive-polarity ctx[13] (leaving ctx[15] 100% pure risk/cost across all action kinds!)
                    att_names = _member_names(self.db, attacker)
                    if att_names & {'モココ・アビスガード', 'Mococo Abyssgard'}:
                        ctx[13] = 1.0
                    elif attacker.get('card_number') == 'hBP08-059':
                        ctx[13] = -0.5
            elif akind == 'swap':
                dst_idx = self._opp_zone_tok(act.get('zone'))
            elif act.get('zone'):
                dst_idx = self._own_zone_tok(act['zone'])
            elif akind == 'choose_center' and cid is not None:
                dst_idx = self._own_zone_tok('Center')

            if deck_risk > 0.0:
                if akind == 'collab':
                    ctx[15] = deck_risk
                elif akind == 'play_support' and cnum:
                    sf = self.db.static_features(cnum)
                    if sf[_DRAW_MECH_IDX] > 0.5 or sf[_SEARCH_MECH_IDX] > 0.5 or sf[_HPWR_MECH_IDX] > 0.5:
                        ctx[15] = deck_risk
                elif akind == 'bloom' and cnum:
                    sf = self.db.static_features(cnum)
                    if sf[_BLOOM_TRIG_IDX] > 0.5 and (sf[_DRAW_MECH_IDX] > 0.5 or sf[_SEARCH_MECH_IDX] > 0.5 or sf[_LOOK_TOP_MECH_IDX] > 0.5):
                        ctx[15] = deck_risk

            if collab_before_bloom_zones:
                if akind == 'collab' and act.get('zone') in collab_before_bloom_zones:
                    ctx[13] = 1.0
                elif (
                    akind == 'bloom'
                    and act.get('zone') in collab_before_bloom_zones
                    and (not cnum or self.db.static_features(cnum)[_COLLAB_TRIG_IDX] < 0.5)
                ):
                    ctx[14] = 1.0

            if info_draw_support_nums:
                if akind == 'play_support' and cnum in info_draw_support_nums:
                    ctx[12] = 1.0
                elif akind == 'bloom' and cnum:
                    bsf = self.db.static_features(cnum)
                    is_draw_bloom = (
                        bsf[_BLOOM_TRIG_IDX] > 0.5
                        and (bsf[_DRAW_MECH_IDX] > 0.5 or bsf[_SEARCH_MECH_IDX] > 0.5 or bsf[_LOOK_TOP_MECH_IDX] > 0.5)
                    )
                    if not is_draw_bloom:
                        ctx[12] = -0.5

            if akind == 'collab' and act.get('zone'):
                cz = act['zone']
                if collab_overkill:
                    ctx[10] = -0.5
                cm = own['zones'].get(cz)
                if cm:
                    cm_lvl = int(cm.get('level', 0) or 0)
                    cm_ch = back_cheer_counts.get(cz, 0)
                    if cm_lvl >= 2 or cm_ch >= 2:
                        other_funded = sum(1 for oz, och in back_cheer_counts.items() if oz != cz and och >= 2)
                        if other_funded == 0:
                            ctx[11] = -1.0

            if akind in ('attach_cheer', 'attach_life', 'send_top', 'reattach') and act.get('zone'):
                tz_name = act['zone']
                t_member = own['zones'].get(tz_name)
                add_col = _cheer_color(self.db, cheer_num) if akind == 'reattach' else rev_color
                if t_member and add_col:
                    cc_before, tot_before = _effective_cheer_counts(self.db, own, t_member)
                    cc_after, tot_after = _effective_cheer_counts(self.db, own, t_member, extra_color=add_col)
                    r_before = _art_readiness(t_member, cc_before, tot_before)
                    r_after = _art_readiness(t_member, cc_after, tot_after)
                    unlocked = any(g0 > 0 and g1 == 0 for (g0, _), (g1, _) in zip(r_before, r_after))
                    progressed = any(0 <= g1 < g0 for (g0, _), (g1, _) in zip(r_before, r_after))
                    ctx[13] = 1.0 if unlocked else 0.0
                    ctx[14] = 1.0 if progressed else 0.0
                    # Option A #2 (Pure Observation): Immediate Front KO unlock (+1.0) & Doomed Frontliner risk (-1.0)
                    if tz_name in ('Center', 'Collab') and not t_member.get('face_down'):
                        pre_can_ko = False
                        post_can_ko = False
                        if (not t_member.get('rested')) and (not own.get('first_turn')) and opp_front_targets:
                            for a_i, ((g0, _), (g1, _)) in enumerate(zip(r_before, r_after)):
                                if g0 != 0 and g1 != 0:
                                    continue
                                for _, om, orem in opp_front_targets:
                                    d_est = _estimate_art_damage(
                                        self.db, own, opp, eff, tz_name, t_member, a_i,
                                        target=om, is_active_side=True, view=self.view, att_pid=self.pid,
                                    )
                                    if d_est >= orem:
                                        if g0 == 0:
                                            pre_can_ko = True
                                        if g1 == 0:
                                            post_can_ko = True
                            if post_can_ko and not pre_can_ko:
                                ctx[10] = 1.0
                        t_rem_hp = max(1, int(t_member.get('hp', 100) or 100) - int(t_member.get('damage', 0) or 0))
                        if (not post_can_ko) and _opp_threat_vs(t_member) >= t_rem_hp:
                            ctx[11] = -1.0
                    # Look ahead to matching higher-level Blooms in hand (e.g. 2nd Mio needing 3 Cheer)
                    if not progressed:
                        m_lvl = int(t_member.get('level', 0) or 0)
                        m_names = _member_names(self.db, t_member)
                        if m_names:
                            for hc in own.get('hand') or ():
                                hnum = hc.get('card_number')
                                if not hnum:
                                    continue
                                hraw = self.db.raw_of(hnum)
                                if hraw.get('cardType') != 'Holomem':
                                    continue
                                h_lvl = int(hraw.get('level', 0) or 0)
                                if h_lvl <= m_lvl or h_lvl > m_lvl + 2:
                                    continue
                                if not (m_names & set(hraw.get('name') or ())):
                                    continue
                                br_b = _raw_art_readiness(hraw, cc_before, tot_before)
                                br_a = _raw_art_readiness(hraw, cc_after, tot_after)
                                if any(0 <= g1 < g0 for (g0, _), (g1, _) in zip(br_b, br_a)):
                                    ctx[14] = 0.75
                                    if any(g0 > 0 and g1 == 0 for (g0, _), (g1, _) in zip(br_b, br_a)) and ctx[13] == 0.0:
                                        ctx[13] = 0.5
                                    break

            if akind == 'bloom' and act.get('zone') in ('Center', 'Collab') and cnum:
                tz_name = act['zone']
                t_member = own['zones'].get(tz_name)
                if t_member and not t_member.get('face_down'):
                    braw = self.db.raw_of(cnum)
                    new_hp = int(braw.get('hp', 0) or 0)
                    if new_hp > 0:
                        old_dmg = int(t_member.get('damage', 0) or 0)
                        old_rem_hp = max(1, int(t_member.get('hp', 100) or 100) - old_dmg)
                        new_rem_hp = max(1, new_hp - old_dmg)
                        threat = _opp_threat_vs(t_member)
                        saves_from_lethal = (threat >= old_rem_hp) and (threat < new_rem_hp)
                        still_doomed = threat >= new_rem_hp
                        unlocks_ko = False
                        if (not t_member.get('rested')) and (not own.get('first_turn')) and opp_front_targets:
                            _, pre_ko = _own_ready_dmg_and_ko(tz_name, t_member)
                            if not pre_ko:
                                mcc, mtot = _effective_cheer_counts(self.db, own, t_member)
                                opp_min_hp = min(orem for _, _, orem in opp_front_targets)
                                for g_b, d_b in _raw_art_readiness(braw, mcc, mtot):
                                    if g_b == 0 and d_b >= opp_min_hp:
                                        unlocks_ko = True
                                        break
                        if saves_from_lethal or unlocks_ko:
                            ctx[10] = 1.0
                        elif still_doomed:
                            ctx[11] = -1.0

            if akind in ('search', 'paint', 'look_power') and cnum:
                ctx[10], ctx[11] = self._search_holomem_ctx(cnum)

            if akind == 'attach_support' and act.get('zone'):
                tz_name = act['zone']
                t_member = own['zones'].get(tz_name)
                if t_member and not t_member.get('face_down'):
                    sf_sup = self.db.static_features(cnum) if cnum else None
                    has_dmg_buff = bool(sf_sup is not None and sf_sup[_DMG_BUFF_MECH_IDX] > 0.5)
                    has_hp_buff = bool(sf_sup is not None and sf_sup[_HP_BUFF_MECH_IDX] > 0.5)
                    t_rem_hp = max(1, int(t_member.get('hp', 100) or 100) - int(t_member.get('damage', 0) or 0))
                    eff_rem_hp = t_rem_hp + (20 if has_hp_buff else 0)
                    is_doomed = (tz_name in ('Center', 'Collab')) and (_opp_threat_vs(t_member) >= eff_rem_hp)
                    unlocks_ko = False
                    if has_dmg_buff and tz_name in ('Center', 'Collab') and not t_member.get('rested') and not own.get('first_turn') and opp_front_targets:
                        mcc, mtot = _effective_cheer_counts(self.db, own, t_member)
                        for a_i, (g, _) in enumerate(_art_readiness(t_member, mcc, mtot)):
                            if g != 0:
                                continue
                            for _, om, orem in opp_front_targets:
                                d_est = _estimate_art_damage(
                                    self.db, own, opp, eff, tz_name, t_member, a_i,
                                    target=om, is_active_side=True, view=self.view, att_pid=self.pid,
                                )
                                if d_est < orem <= d_est + 20:
                                    unlocks_ko = True
                                    break
                            if unlocks_ko:
                                break
                    if unlocks_ko:
                        ctx[10] = 1.0
                    elif not is_doomed and (
                        int(t_member.get('level', 0) or 0) >= 1
                        or sum(_stage_cheer_counter(self.db, t_member).values()) >= 1
                    ):
                        ctx[10] = 0.5
                    if is_doomed and not unlocks_ko:
                        ctx[11] = -1.0

            if ('card_id' in act and cid is None) or akind in ('end_main', 'end_performance', 'finish_back') or (akind == 'move_back' and not act.get('zone')):
                ctx[2] = 1.0
            if act.get('redraw') is True or act.get('roll') is True:
                ctx[3] = 1.0
            if act.get('roll') is False:
                ctx[2] = 1.0
            if 'declare' in act:
                face = int(act['declare'])
                if 1 <= face <= 6:
                    ctx[3 + face] = 1.0

            if akind == 'baton_pass':
                ctx[15] = min(float(act['cost']) / 4.0, 1.0)
                # Round B #1 (Pure Observation): Defensive save value (ctx[10]) & incoming Back attack/KO readiness (ctx[11])
                bm = own['zones'].get(act.get('zone', ''))
                if bm and not bm.get('face_down'):
                    bm_is_buzz = bool(self.db.raw_of(bm.get('card_number', '')).get('buzz'))
                    bm_rem = max(1, int(bm.get('hp', 100) or 100) - int(bm.get('damage', 0) or 0))
                    bm_safer = (bp_center_is_buzz and not bm_is_buzz) or (bm_rem > _opp_threat_vs(bm))
                    if bp_center_threatened and bm_safer:
                        ctx[10] = 1.0 if bp_center_high_value else 0.5
                    bm_dmg, bm_ko = _own_ready_dmg_and_ko(act['zone'], bm)
                    if bm_ko and not bp_center_ko:
                        ctx[11] = 1.0
                    elif bm_dmg > bp_center_dmg:
                        ctx[11] = 0.5

                def _start_baton(desc=act):
                    self._draft = {
                        'mode': 'baton_cheer',
                        'zone': desc['zone'],
                        'cost': int(desc['cost']),
                        'remaining_ids': list(desc['candidate_cheer_ids']),
                        'chosen': [],
                        'id_to_num': stage_att_id_to_num,
                    }

                resolvers.append(_start_baton)
            else:
                resolvers.append(lambda chosen_act=act: self._finish_with(chosen_act))

            kinds.append(kind_idx)
            srcs.append(src_idx)
            dsts.append(dst_idx)
            ctxs.append(ctx)

        self._pack(feats, buckets, kinds, srcs, dsts, ctxs, resolvers)

    def _pack(self, feats, buckets, kinds, srcs, dsts, ctxs, resolvers) -> None:
        self._candidate_resolvers = resolvers
        if len(resolvers) <= 1:
            self.current_encoded = None
            return
        if np is not None:
            self.current_encoded = EncodedStep(
                entity_feats=feats,
                entity_buckets=buckets,
                cand_kinds=np.asarray(kinds, dtype=np.int64),
                cand_srcs=np.asarray(srcs, dtype=np.int64),
                cand_dsts=np.asarray(dsts, dtype=np.int64),
                cand_ctxs=np.asarray(ctxs, dtype=np.float32),
            )
        else:
            self.current_encoded = EncodedStep(
                entity_feats=feats,
                entity_buckets=buckets,
                cand_kinds=kinds,
                cand_srcs=srcs,
                cand_dsts=dsts,
                cand_ctxs=ctxs,
            )
