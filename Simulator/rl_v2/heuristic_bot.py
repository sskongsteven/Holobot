"""Deck-agnostic heuristic opponent for any hOCG deck (Start01 through hBP10+).

Uses only the player-relative observation, legal actions, and printed stats from
CardFeatureDB (zero deck-specific hardcoded card IDs). Serves as a universal
sanity-check and bootstrap anchor when adding new decks to the simulator.
"""
from __future__ import annotations

from collections import Counter
import math
from typing import Any

from engine.basic_rules import COLORS
from rl_v2.card_encoder import CardFeatureDB, get_card_feature_db


def _cheer_color_of(db: CardFeatureDB, card_number: str) -> str:
    raw = db.raw_of(card_number)
    colors = raw.get('color') or []
    if isinstance(colors, str):
        return colors.title()
    return colors[0].title() if colors else 'COLORLESS'


def _art_gap_and_damage(member: dict[str, Any], cheer_counts: Counter) -> list[tuple[int, int, int]]:
    out = []
    total = sum(cheer_counts.values())
    for idx, art in sorted((member.get('arts') or {}).items(), key=lambda kv: int(kv[0])):
        cost = str(art.get('cost', '') or '')
        req = Counter(COLORS[c] for c in cost if c in COLORS)
        missing_color = sum((req - cheer_counts).values())
        gap = max(len(cost) - total, missing_color)
        out.append((gap, int(art.get('damage', 0) or 0), int(idx)))
    return out


class GenericHeuristicPolicy:
    """Universal rule-based policy operating on printed stats and board tactics."""

    def __init__(self, catalog=None, extra_catalogs=()):
        self.scores = {}
        self.db = get_card_feature_db(catalog)
        for extra in extra_catalogs:
            self.db.register_catalog(extra)
        self.last_win_rate: float | None = None

    def evaluate_win_rate(self, view: dict[str, Any]) -> float:
        pid = view['current_player_id']
        opp_id = 'B' if pid == 'A' else 'A'
        own = view['players'][pid]
        opp = view['players'][opp_id]

        def side_power(side: dict[str, Any]) -> float:
            life = int(side.get('life_count', 0) or 0)
            hand_cnt = len(side['hand']) if isinstance(side.get('hand'), list) else int(side.get('hand_count', 0) or 0)
            hpwr = int(side.get('holopower_count', 0) or 0)
            board = 0.0
            for m in (side.get('zones') or {}).values():
                if not m or m.get('face_down'):
                    continue
                rem_hp = max(0, int(m.get('hp', 0) or 0) - int(m.get('damage', 0) or 0))
                lvl = max(0, int(self.db.raw_of(m.get('card_number', '')).get('level', 0) or 0))
                cheers = sum(1 for a in (m.get('attached') or ()) if a.get('card_type') == 'Cheer')
                board += 0.30 + 0.22 * lvl + 0.14 * cheers + (rem_hp / 400.0)
            return life * 0.85 + board + 0.08 * hand_cnt + 0.07 * hpwr

        diff = side_power(own) - side_power(opp)
        prob = 1.0 / (1.0 + math.exp(-max(-10.0, min(10.0, diff))))
        return max(2.0, min(98.0, prob * 100.0))

    def _card_value(self, card_number: str | None) -> float:
        if not card_number:
            return -1.0
        raw = self.db.raw_of(card_number)
        if not raw:
            return 0.0
        ctype = raw.get('cardType', '')
        if ctype == 'Holomem':
            arts = raw.get('arts') or []
            if isinstance(arts, dict):
                arts = list(arts.values())
            max_dmg = max((int(a.get('damage', 0) or 0) for a in arts), default=0)
            lvl = max(0, int(raw.get('level', 0) or 0))
            return float(raw.get('hp', 0) or 0) + 2.0 * max_dmg + 40.0 * lvl + (35.0 if raw.get('buzz') else 0.0)
        if ctype == 'Support':
            return 180.0 if raw.get('limited') else 130.0
        return 50.0

    def _attached_cheers(self, member: dict[str, Any] | None) -> Counter:
        counts: Counter = Counter()
        if not member:
            return counts
        for att in member.get('attached') or ():
            if att.get('card_type') == 'Cheer' and att.get('card_number'):
                counts[_cheer_color_of(self.db, att['card_number'])] += 1
        return counts

    def _opp_max_ready_damage(self, opp: dict[str, Any]) -> int:
        best = 0
        for z in ('Center', 'Collab'):
            m = opp['zones'].get(z)
            if not m or m.get('face_down') or m.get('rested'):
                continue
            cc = self._attached_cheers(m)
            for gap, dmg, _ in _art_gap_and_damage(m, cc):
                if gap == 0 and dmg > best:
                    best = dmg
        return best

    def _raw_art_gap_and_damage(self, raw: dict[str, Any], cheer_counts: Counter) -> list[tuple[int, int]]:
        arts = raw.get('arts') or []
        if isinstance(arts, dict):
            arts = list(arts.values())
        total = sum(cheer_counts.values())
        out = []
        for art in arts:
            cost = str(art.get('cost', '') or '')
            req = Counter(COLORS[c] for c in cost if c in COLORS)
            missing_color = sum((req - cheer_counts).values())
            gap = max(len(cost) - total, missing_color)
            out.append((gap, int(art.get('damage', 0) or 0)))
        return out

    def _should_hold_for_sp(self, view: dict[str, Any], own: dict[str, Any], pid: str) -> bool:
        """Hold Holo Power instead of burning a cheaper normal Oshi skill when SP Skill is still unused and affordable soon."""
        if int(own.get('life_count', 6) or 0) <= 1:
            return False
        sp_used = pid in ((view.get('effect_state') or {}).get('sp_used_by') or ())
        if sp_used:
            return False
        raw_o = self.db.raw_of(own.get('oshi', ''))
        skills = raw_o.get('skills') or ()
        norm_sk = next((s for s in skills if not s.get('sp') and not s.get('stageSkill')), None)
        sp_sk = next((s for s in skills if s.get('sp') and not s.get('stageSkill')), None)
        if not norm_sk or not sp_sk:
            return False
        norm_cost = int(norm_sk.get('cost', 0) or 0)
        sp_cost = int(sp_sk.get('cost', 0) or 0)
        hpwr = int(own.get('holopower_count', 0) or 0)
        return norm_cost > 0 and sp_cost > norm_cost and (hpwr - norm_cost) < sp_cost

    def choose(self, view: dict[str, Any], actions: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
        self.last_win_rate = self.evaluate_win_rate(view)
        pid = view['current_player_id']
        opp_id = 'B' if pid == 'A' else 'A'
        own = view['players'][pid]
        opp = view['players'][opp_id]
        first = actions[0]
        kind = first.get('step', first['type'])

        if kind == 'choose_first':
            return next((a for a in actions if a['first_player_id'] == pid), first), ''

        if kind == 'voluntary_mulligan':
            debuts = sum(
                1 for c in (own.get('hand') or ())
                if self.db.raw_of(c['card_number']).get('cardType') == 'Holomem'
                and self.db.raw_of(c['card_number']).get('level') == 0
            )
            want_redraw = debuts < 2
            return next((a for a in actions if a['redraw'] == want_redraw), first), ''

        if kind == 'choose_center':
            hand_map = {c['card_id']: c['card_number'] for c in (own.get('hand') or ())}
            real = [a for a in actions if a.get('card_id') is not None]
            pool = real or actions
            best = max(pool, key=lambda a: self._card_value(hand_map.get(a.get('card_id'))))
            return best, ''

        if kind == 'choose_penalty':
            hand_map = {c['card_id']: c['card_number'] for c in (own.get('hand') or ())}
            ranked = sorted(first['candidate_card_ids'], key=lambda cid: self._card_value(hand_map.get(cid)))
            return {'type': 'choose_penalty', 'ordered_card_ids': ranked[:first['count']]}, ''

        if kind == 'look_and_order':
            eligible = set(first['eligible'])
            looked = first['looked']
            ranked = sorted(looked, key=lambda r: self._card_value(r['card_number']), reverse=True)
            take = [r['card_id'] for r in ranked if r['card_id'] in eligible][:first['max_take']]
            bottom = [r['card_id'] for r in looked if r['card_id'] not in take]
            return {'type': 'effect_choice', 'step': 'look_and_order', 'take': take, 'bottom': bottom}, ''

        if first['type'] == 'effect_choice':
            if kind in ('search', 'look_power', 'paint', 'green_cheer', 'recover_cheer'):
                real = [a for a in actions if a.get('card_id') is not None]
                if real:
                    return max(real, key=lambda a: self._card_value(a.get('card_number'))), ''
            if kind == 'replace_power':
                return min(actions, key=lambda a: self._card_value(a.get('card_number'))), ''
            if kind == 'roll':
                decl1 = next((a for a in actions if a.get('declare') == 1), None)
                roll_yes = next((a for a in actions if a.get('roll') and 'declare' not in a), None)
                return (decl1 or roll_yes or first), ''
            return first, ''

        if kind in ('attach_cheer', 'attach_life'):
            card_num = ((view.get('pending_cheer') or {}).get('card_number')
                        or (view.get('pending_choice') or {}).get('card_number') or '')
            color = _cheer_color_of(self.db, card_num) if card_num else 'COLORLESS'
            opp_ready_dmg = self._opp_max_ready_damage(opp)
            opp_front_min_hp = min(
                (max(1, int(opp['zones'][z].get('hp', 999)) - int(opp['zones'][z].get('damage', 0)))
                 for z in ('Center', 'Collab') if opp['zones'].get(z) and not opp['zones'][z].get('face_down')),
                default=999,
            )
            hand_holos = [
                self.db.raw_of(c['card_number'])
                for c in (own.get('hand') or ())
                if c.get('card_number') and self.db.raw_of(c['card_number']).get('cardType') == 'Holomem'
            ]
            own_active = (view.get('active_player_id') == pid)

            def score_recipient(act):
                z = act['zone']
                m = own['zones'].get(z) or {}
                cc_before = self._attached_cheers(m)
                cc_after = cc_before + Counter([color])
                before = _art_gap_and_damage(m, cc_before)
                after = _art_gap_and_damage(m, cc_after)
                unlocked = max((dmg for (g0, _, _), (g1, dmg, _) in zip(before, after) if g0 > 0 and g1 == 0), default=0)
                progressed = max((dmg / (1 + g1) for (g0, _, _), (g1, dmg, _) in zip(before, after) if g1 < g0), default=0.0)

                # Look ahead to matching higher-level Blooms in hand (e.g. 2nd-stage carries needing 2-3 Cheer)
                m_lvl = int(m.get('level', 0) or 0)
                m_names = set(m.get('name') or self.db.raw_of(m.get('card_number', '')).get('name') or ())
                bloom_score = 0.0
                if m_names:
                    for hraw in hand_holos:
                        h_lvl = int(hraw.get('level', 0) or 0)
                        if h_lvl <= m_lvl or h_lvl > m_lvl + 2:
                            continue
                        if not (m_names & set(hraw.get('name') or ())):
                            continue
                        b_before = self._raw_art_gap_and_damage(hraw, cc_before)
                        b_after = self._raw_art_gap_and_damage(hraw, cc_after)
                        step_mult = 1.0 if h_lvl == m_lvl + 1 else 0.55
                        carry_mult = 1.35 if h_lvl >= 2 else 1.0
                        for (g0, _), (g1, dmg) in zip(b_before, b_after):
                            if g1 < g0:
                                sc = (dmg * (1.25 if g1 == 0 else 1.0 / (1.0 + g1))) * step_mult * carry_mult
                                if sc > bloom_score:
                                    bloom_score = sc

                rem_hp = max(0, int(m.get('hp', 0) or 0) - int(m.get('damage', 0) or 0))
                # Avoid dumping Cheer onto a frontliner threatened with lethal unless it unlocks an immediate KO!
                threatened = (z in ('Center', 'Collab') and opp_ready_dmg > 0 and opp_ready_dmg >= rem_hp)
                can_ko_now = (own_active and z in ('Center', 'Collab') and not m.get('rested') and unlocked >= opp_front_min_hp)
                survival_penalty = -120.0 if (threatened and not can_ko_now) else 0.0

                # Reward building a single carry (higher level / already has Cheer toward an unready Art)
                carry_invest = 18.0 * m_lvl + (12.0 * min(sum(cc_before.values()), 2) if (progressed > 0 or bloom_score > 0) else 0.0)
                front_weight = 20.0 if z == 'Center' else (15.0 if z == 'Collab' else 10.0)
                total_score = (
                    (unlocked * 1.4 if (own_active and z in ('Center', 'Collab')) else unlocked * 0.9)
                    + progressed
                    + bloom_score * 0.85
                    + carry_invest
                    + front_weight
                    + survival_penalty
                )
                return (1 if can_ko_now else 0, round(total_score, 3), rem_hp)

            return max(actions, key=score_recipient), ''

        # Performance Phase: prioritize lethal KOs (especially Buzz 2-Life targets), then highest net damage
        attacks = [a for a in actions if a['type'] == 'attack']
        if attacks:
            def score_attack(act):
                attacker = own['zones'][act['source']]
                target = opp['zones'][act['target']]
                art = attacker['arts'][act['art_index']]
                adv = art.get('advantageAmount', 0) if art.get('advantage') in (target.get('color') or ()) else 0
                bonus = (view.get('effect_state') or {}).get('bonus_by_zone', {}).get(act['source'], 0)
                dmg = int(art.get('damage', 0)) + int(adv) + int(bonus)
                rem_hp = max(1, int(target.get('hp', 100)) - int(target.get('damage', 0)))
                is_ko = dmg >= rem_hp
                raw_t = self.db.raw_of(target.get('card_number', ''))
                life_gain = (2 if raw_t.get('buzz') else 1) if is_ko else 0
                return (life_gain, min(dmg, rem_hp), dmg)

            return max(attacks, key=score_attack), ''

        # Main Phase tactical ordering: Bloom -> Attach Support -> Play Support -> Deploy -> Collab -> Skills -> End
        hand_map = {c['card_id']: c['card_number'] for c in (own.get('hand') or ())}
        for preferred in ('bloom', 'attach_support', 'play_support', 'place_back', 'deploy', 'collab', 'stage_skill', 'sp_oshi_skill', 'oshi_skill'):
            subset = [a for a in actions if a['type'] == preferred]
            if not subset:
                continue
            if preferred in ('bloom', 'place_back', 'deploy', 'attach_support'):
                return max(subset, key=lambda a: (a.get('zone') == 'Center', self._card_value(hand_map.get(a.get('card_id'))))), ''
            if preferred == 'collab':
                # Prefer sending a Back member that has a payable Art or Collab trigger
                def collab_score(a):
                    m = own['zones'][a['zone']]
                    ready_dmg = max((d for g, d, _ in _art_gap_and_damage(m, self._attached_cheers(m)) if g == 0), default=0)
                    has_collab = '.collab' in ' '.join(self.db.raw_of(m['card_number']).get('effect_ids', ()))
                    return (ready_dmg > 0, has_collab, ready_dmg, m.get('hp', 0) - m.get('damage', 0))
                best = max(subset, key=collab_score)
                if collab_score(best)[:2] != (False, False) or not (own['first_turn'] and pid == view['first_player_id']):
                    return best, ''
                continue
            if preferred == 'oshi_skill' and self._should_hold_for_sp(view, own, pid):
                continue
            return subset[0], ''

        batons = [a for a in actions if a['type'] == 'baton_pass']
        if batons and own['zones'].get('Center'):
            c = own['zones']['Center']
            if c.get('damage', 0) >= 0.65 * max(1, c.get('hp', 100)) and batons[0]['cost'] <= 1:
                chosen = max(batons, key=lambda a: (own['zones'][a['zone']].get('hp', 0) - own['zones'][a['zone']].get('damage', 0)))
                return {'type': 'baton_pass', 'zone': chosen['zone'], 'cheer_ids': chosen['candidate_cheer_ids'][:chosen['cost']]}, ''

        return next((a for a in actions if a['type'] in ('finish_back', 'end_main', 'end_performance', 'end_turn')), first), ''
