"""Deck-agnostic heuristic opponent for any hOCG deck (Start01 through hBP10+).

Uses only the player-relative observation, legal actions, and printed stats from
CardFeatureDB (zero deck-specific hardcoded card IDs). Serves as a universal
sanity-check and bootstrap anchor when adding new decks to the simulator.
"""
from __future__ import annotations

from collections import Counter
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

    def choose(self, view: dict[str, Any], actions: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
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

            def score_recipient(act):
                z = act['zone']
                m = own['zones'].get(z) or {}
                before = _art_gap_and_damage(m, self._attached_cheers(m))
                after = _art_gap_and_damage(m, self._attached_cheers(m) + Counter([color]))
                unlocked = max((dmg for (g0, _, _), (g1, dmg, _) in zip(before, after) if g0 > 0 and g1 == 0), default=0)
                progressed = max((dmg / (1 + g1) for (g0, _, _), (g1, dmg, _) in zip(before, after) if g1 < g0), default=0.0)
                front_weight = 20.0 if z == 'Center' else (15.0 if z == 'Collab' else 10.0)
                return (unlocked, progressed, front_weight, (m.get('hp', 0) - m.get('damage', 0)))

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
            return subset[0], ''

        batons = [a for a in actions if a['type'] == 'baton_pass']
        if batons and own['zones'].get('Center'):
            c = own['zones']['Center']
            if c.get('damage', 0) >= 0.65 * max(1, c.get('hp', 100)) and batons[0]['cost'] <= 1:
                chosen = max(batons, key=lambda a: (own['zones'][a['zone']].get('hp', 0) - own['zones'][a['zone']].get('damage', 0)))
                return {'type': 'baton_pass', 'zone': chosen['zone'], 'cheer_ids': chosen['candidate_cheer_ids'][:chosen['cost']]}, ''

        return next((a for a in actions if a['type'] in ('finish_back', 'end_main', 'end_performance', 'end_turn')), first), ''
