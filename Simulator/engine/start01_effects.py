"""Executable rules for the Start01 card pool and modular v2 expansion hooks.

Game owns timing and pending choices. Start01 cards execute identically to M3b,
while expansion cards (hBP01..hBP10+) dispatch through engine.effect_registry.
"""
from dataclasses import dataclass, field
from .basic_rules import can_pay_art, can_pay_art_colors, same_action
from .effect_registry import EFFECT_REGISTRY, register_effect, zone_matches

SORA, AZKI = ('ときのそら', 'AZKi')

def ident(n, slot):
    return f'hSD01-{n:03d}.{slot}'


SORA_OSHI, SORA_SP = (ident(1, 'oshi'), ident(1, 'sp_oshi'))
AZKI_OSHI, AZKI_SP = (ident(2, 'oshi'), ident(2, 'sp_oshi'))
DANCE, HOPE, MAP, PAINT, KOYORI = [ident(n, 'collab') for n in (4, 7, 9, 12, 15)]
SYMPATHY, GRAVITY, DESTINY, FUTURE = [ident(n, f'art.{i}') for n, i in ((6, 2), (11, 1), (11, 2), (13, 1))]
NODOKA, MANAGER, SUB_PC, GREAT_PC, LISTENERS, FIRST_GRAVITY = [ident(n, 'ability.1') for n in range(16, 22)]
ALIASES = ident(13, 'extra.1')
ACTIVE = {
    SORA_OSHI, SORA_SP, AZKI_OSHI, AZKI_SP, DANCE, HOPE, MAP, PAINT, KOYORI,
    SYMPATHY, GRAVITY, DESTINY, FUTURE, NODOKA, MANAGER, SUB_PC, GREAT_PC,
    LISTENERS, FIRST_GRAVITY,
}
CORE = {ident(n, 'extra.1') for n in (6, 13, 14, 15)} | {f'hY0{n}-001.ability.1' for n in (1, 2)}
BOUND = ACTIVE | CORE
POOL = {f'hSD01-{n:03d}' for n in range(1, 22)} | {'hY01-001', 'hY02-001'}
ATTACHABLE_SUBTYPES = ('Tool', 'Mascot', 'Fan')

# Register canonical trigger & mechanic signatures for all 25 Start01 entries.
for _eid, _trig, _tags in (
    (SORA_OSHI, 'oshi_skill', ('cheer_move', 'holopower')),
    (SORA_SP, 'sp_oshi_skill', ('force_swap', 'dmg_buff', 'holopower')),
    (AZKI_OSHI, 'oshi_skill', ('dice', 'holopower')),
    (AZKI_SP, 'sp_oshi_skill', ('cheer_from_archive', 'holopower')),
    (DANCE, 'collab', ('dmg_buff',)),
    (HOPE, 'collab', ('holopower',)),
    (MAP, 'collab', ('dice', 'cheer_from_deck', 'baton_mod')),
    (PAINT, 'collab', ('cheer_from_archive',)),
    (KOYORI, 'collab', ('draw', 'cheer_from_deck')),
    (SYMPATHY, 'art', ('dmg_buff',)),
    (GRAVITY, 'art', ('cheer_from_deck',)),
    (DESTINY, 'art', ('dice', 'dmg_buff')),
    (FUTURE, 'art', ('dice', 'cheer_from_deck', 'draw')),
    (NODOKA, 'support', ('draw',)),
    (MANAGER, 'support', ('draw',)),
    (SUB_PC, 'support', ('look_top',)),
    (GREAT_PC, 'support', ('search',)),
    (LISTENERS, 'support', ('dice', 'cheer_from_archive')),
    (FIRST_GRAVITY, 'support', ('look_top',)),
    *(tuple((c, 'core', ()) for c in sorted(CORE))),
):
    register_effect(_eid, _trig, _tags)


def members(side):
    return {zone: card for zone, card in side.zones.items() if card is not None}


def cheer_on_stage(side):
    return [(zone, card) for zone, host in members(side).items() for card in host.attached if card.cardType == 'Cheer']


def cheers_in_archive(side):
    return [card for card in side.archive if card.cardType == 'Cheer']


def options(key, values):
    return [{key: v} for v in values]


@dataclass
class Effects:
    limited: bool = False
    normal_used: bool = False
    stage_skill_used: bool = False
    sp_used: set = field(default_factory=set)
    bonuses: dict = field(default_factory=dict)
    zone_bonuses: list = field(default_factory=list)
    shields: dict = field(default_factory=dict)
    # Private continuation. Only legal response options go to the decision owner.
    frame: dict = field(default_factory=dict)
    answers: list = field(default_factory=list)
    trigger_queue: list = field(default_factory=list)
    deferred_life: list = field(default_factory=list)
    _managed_extra_hp: dict = field(default_factory=dict)
    art_used_names: set = field(default_factory=set)
    debut_to_1st_this_turn: set = field(default_factory=set)
    used_card_names_this_turn: set = field(default_factory=set)
    used_skill_names_this_turn: set = field(default_factory=set)
    no_life_down_ids: set = field(default_factory=set)
    downed_in_cur_turn: set = field(default_factory=set)
    downed_in_prev_turn: set = field(default_factory=set)
    chicken_venue_pending: dict = field(default_factory=dict)
    skip_unrest_next_reset: dict = field(default_factory=dict)
    last_paid_holopower_cards: list = field(default_factory=list)
    pending_hp_archive_return: list = field(default_factory=list)
    _down_hooks_fired: set = field(default_factory=set)

    def reset_turn(self):
        self.limited = self.normal_used = self.stage_skill_used = False
        self.bonuses.clear()
        self.zone_bonuses.clear()
        self.art_used_names.clear()
        self.debut_to_1st_this_turn.clear()
        self.used_card_names_this_turn.clear()
        self.used_skill_names_this_turn.clear()
        self.no_life_down_ids.clear()
        self.downed_in_prev_turn = set(self.downed_in_cur_turn)
        self.downed_in_cur_turn.clear()
        # Expire shields that lasted until the start/end of this active player's turn.

    @staticmethod
    def effective_cheer_colors(side, host, cheer_card) -> set[str]:
        """Return effective Cheer colors on host (accounts for FUWAMOCO Oshi Stage Skill hBP08-003)."""
        if cheer_card.cardType != 'Cheer':
            return set()
        col = getattr(cheer_card, 'cheer_color', 'COLORLESS')
        if not col or col == 'COLORLESS':
            return set()
        cols = {col}
        if (
            col == 'Red'
            and side is not None
            and getattr(side.oshi, 'number', None) == 'hBP08-003'
            and host is not None
            and (host.has_name('フワワ・アビスガード') or host.has_name('モココ・アビスガード'))
        ):
            cols.add('Blue')
        return cols

    def effective_art_cost(self, game, side, zone: str, art_index: int) -> str:
        card = side.zones.get(zone)
        if card is None or art_index not in card.arts:
            return ''
        # hBP03-037 Mococo Debut Art 1: costs 0 Cheer if Center is <Fuwawa Abyssgard>
        if card.number == 'hBP03-037' and art_index == 0:
            center = side.zones.get('Center')
            if center is not None and center.has_name('フワワ・アビスガード'):
                return ''
        cost = card.arts[art_index].get('cost', '')
        delta_n = 0
        # hBP09-070 Kikirara Vivi 2nd Gift ([Center] only): opp hand >= 7 -> Colorless -2
        if card.number == 'hBP09-070' and zone == 'Center':
            opp = next((p for p in game.players.values() if p is not side), None)
            if opp is not None and len(opp.hand) >= 7:
                delta_n -= 2
        # hBP09-081 Yukihana Lamy 1st Gift: archive #ラミィのお酒 Supports <= 1 -> Colorless +1
        elif card.number == 'hBP09-081':
            sake = sum(1 for c in side.archive if c.cardType == 'Support' and c.has_tag('#ラミィのお酒'))
            if sake <= 1:
                delta_n += 1
        # hBP09-083 Yukihana Lamy 2nd Gift: archive #ラミィのお酒 Supports <= 4 -> Colorless +2
        elif card.number == 'hBP09-083':
            sake = sum(1 for c in side.archive if c.cardType == 'Support' and c.has_tag('#ラミィのお酒'))
            if sake <= 4:
                delta_n += 2
        if delta_n > 0:
            cost = cost + ('N' * delta_n)
        elif delta_n < 0:
            to_drop = -delta_n
            out = []
            for ch in cost:
                if ch == 'N' and to_drop > 0:
                    to_drop -= 1
                    continue
                out.append(ch)
            cost = ''.join(out)
        return cost

    def can_pay_art(self, game, side, zone: str, art_index: int) -> bool:
        card = side.zones.get(zone)
        if card is None or art_index not in card.arts:
            return False
        # hBP03-037 Mococo Debut Art 1: costs 0 Cheer if Center is <Fuwawa Abyssgard>
        if card.number == 'hBP03-037' and art_index == 0:
            center = side.zones.get('Center')
            if center is not None and center.has_name('フワワ・アビスガード'):
                return True
        cost = self.effective_art_cost(game, side, zone, art_index)
        if getattr(side.oshi, 'number', None) == 'hBP08-003':
            csets = [self.effective_cheer_colors(side, card, c) for c in card.attached if c.cardType == 'Cheer']
            return can_pay_art_colors(cost, csets)
        return can_pay_art(card, cost)

    def extra_attack_targets(self, game, side, source_zone: str, art_index: int = 0) -> list[str]:
        """Return extra opposing zones targetable by Arts (e.g. hBP08-059 Fuwawa 2nd Gift, hSD12-004 Shiori Art 1)."""
        card = side.zones.get(source_zone)
        if card is None:
            return []
        opp = game.passive_player
        if card.number == 'hBP08-059':
            red_count = sum(
                1 for z, h in members(side).items()
                for c in h.attached if c.cardType == 'Cheer' and 'Red' in self.effective_cheer_colors(side, h, c)
            )
            if red_count >= 6:
                return [
                    z for z, m in opp.zones.items()
                    if z.startswith('Back') and m is not None and getattr(m, 'level', 0) != 0
                ]
        if card.number == 'hSD12-004' and art_index == 0:
            return [z for z, m in opp.zones.items() if z.startswith('Back') and m is not None]
        return []

    def reset_shields_for(self, player_id: str):
        self.shields.pop(player_id, None)

    @staticmethod
    def can_attach_support(card, host) -> bool:
        subtype = getattr(card, 'supportType', 'Event')
        if subtype not in ATTACHABLE_SUBTYPES or host is None or host.cardType != 'Holomem':
            return False
        # Comprehensive Rules: max 1 Tool and max 1 Mascot per Holomem by default; Fan stacks unless restricted.
        if subtype in ('Tool', 'Mascot'):
            if any(getattr(att, 'supportType', None) == subtype for att in host.attached if att.cardType == 'Support'):
                return False
        return True

    def main_actions(self, game):
        side = game.active_player
        actions = []
        for card in side.hand:
            if card.cardType != 'Support':
                continue
            if card.limited and (self.limited or (side.first_turn and side.player_id == game.first_player_id)):
                continue
            subtype = getattr(card, 'supportType', 'Event')
            if subtype in ATTACHABLE_SUBTYPES:
                for zone, host in members(side).items():
                    if not self.can_attach_support(card, host):
                        continue
                    spec = EFFECT_REGISTRY.get(card.effect_ids[0]) if card.effect_ids else None
                    if spec and spec.can_activate and not spec.can_activate(self, game, card):
                        continue
                    if spec and spec.can_stay_attached and not spec.can_stay_attached(game, side, zone, host, card):
                        continue
                    actions.append({'type': 'attach_support', 'card_id': card.id, 'zone': zone})
                continue
            if not card.effect_ids:
                continue
            eid = card.effect_ids[0]
            if eid in (NODOKA, SUB_PC, FIRST_GRAVITY) and not side.deck:
                continue
            if eid == FIRST_GRAVITY and len(side.hand) - 1 > 6:
                continue
            if eid == MANAGER and len(side.hand) < 2:
                continue
            if eid == LISTENERS and not cheers_in_archive(side):
                continue
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.can_activate and not spec.can_activate(self, game, card):
                continue
            if spec and spec.build_actions:
                actions.extend(spec.build_actions(self, game, card))
                continue
            action = {'type': 'play_support', 'card_id': card.id}
            if eid == GREAT_PC:
                actions.extend((dict(action, source=zone, cheer_id=cheer.id) for zone, cheer in cheer_on_stage(side)))
            else:
                actions.append(action)
        for skill in side.oshi.skills:
            eid = skill['effect_id']
            if len(side.holopower) < skill['cost'] or eid == AZKI_OSHI:
                continue
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.can_activate and not spec.can_activate(self, game, skill):
                continue
            if skill.get('stageSkill'):
                if spec and spec.resolve and not self.stage_skill_used:
                    actions.append({'type': 'stage_skill'})
            elif skill['sp']:
                if side.player_id not in self.sp_used:
                    actions.append({'type': 'sp_oshi_skill'})
            elif not self.normal_used:
                actions.append({'type': 'oshi_skill'})
        return actions

    def _recompute_stage_hp(self, game):
        """Recompute dynamic extra_hp delta from attached Supports, [Gift] passives, and passive Oshi Stage Skills."""
        active_keys = set()
        for side in game.players.values():
            gift_specs = [
                (z, m, EFFECT_REGISTRY[eid])
                for z, m in members(side).items()
                for eid in m.effect_ids
                if eid in EFFECT_REGISTRY
                and EFFECT_REGISTRY[eid].trigger == 'gift'
                and EFFECT_REGISTRY[eid].hp_mod
                and zone_matches(EFFECT_REGISTRY[eid].active_zones, z)
            ]
            oshi_hp_specs = [
                EFFECT_REGISTRY[eid]
                for eid in getattr(side.oshi, 'effect_ids', ())
                if eid in EFFECT_REGISTRY
                and EFFECT_REGISTRY[eid].trigger == 'stage_skill'
                and EFFECT_REGISTRY[eid].hp_mod
            ]
            for zone, host in members(side).items():
                key = (side.player_id, host.id)
                active_keys.add(key)
                bonus_hp = 0
                for att in host.attached:
                    if att.cardType == 'Support':
                        for eid in getattr(att, 'effect_ids', ()):
                            spec = EFFECT_REGISTRY.get(eid)
                            if spec and spec.hp_mod and zone_matches(spec.active_zones, zone):
                                bonus_hp += spec.hp_mod(game, zone, host, att)
                for g_zone, g_host, g_spec in gift_specs:
                    bonus_hp += g_spec.hp_mod(game, zone, host, g_host)
                for o_spec in oshi_hp_specs:
                    bonus_hp += o_spec.hp_mod(game, zone, host, side.oshi)
                new_bonus = max(0, bonus_hp)
                prev_bonus = self._managed_extra_hp.get(key, 0)
                delta = new_bonus - prev_bonus
                if delta != 0:
                    host.extra_hp = max(0, host.extra_hp + delta)
                self._managed_extra_hp[key] = new_bonus
        for key in list(self._managed_extra_hp):
            if key not in active_keys:
                del self._managed_extra_hp[key]

    def sync_stage_hp(self, game, *, check_downs: bool = True):
        """Recompute dynamic extra_hp and enforce Check-Timing Downs on HP-buff loss (4.4.5.3 / 11.3.1)."""
        self._recompute_stage_hp(game)
        if check_downs and not self.frame and not game.game_over:
            self.check_timing(game)
            if not game.pending_choice:
                self._flush_deferred_life(game)

    def _fire_down_hooks(self, game, owner_side, zone: str, host):
        """Invoke pre-archive on_down / on_ko hooks before a Downed Holomem leaves stage (11.3.1.1)."""
        for eid in getattr(host, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.on_down and zone_matches(spec.active_zones, zone):
                spec.on_down(self, game, owner_side, zone, host)
        for att in list(host.attached):
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.on_down and zone_matches(spec.active_zones, zone):
                        spec.on_down(self, game, owner_side, zone, host)
        for gz, gm in list(members(owner_side).items()):
            if gm is host:
                continue
            for eid in getattr(gm, 'effect_ids', ()):
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'gift' and spec.on_down and zone_matches(spec.active_zones, gz):
                    spec.on_down(self, game, owner_side, zone, host)
        for eid in getattr(owner_side.oshi, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.on_down:
                spec.on_down(self, game, owner_side, zone, host)
        other_side = next((p for p in game.players.values() if p is not owner_side), None)
        if other_side is not None:
            for gz, gm in list(members(other_side).items()):
                for eid in getattr(gm, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.on_ko and zone_matches(spec.active_zones, gz):
                        spec.on_ko(self, game, owner_side, zone, host)
            for eid in getattr(other_side.oshi, 'effect_ids', ()):
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.on_ko:
                    spec.on_ko(self, game, owner_side, zone, host)

    def archive_holopower(self, game, side, count: int, *, emit_event: bool = True) -> list:
        """Archive `count` cards from `side.holopower` and queue hBP10-052 Gift if archived on owner's turn."""
        if len(side.holopower) < count:
            raise ValueError('Insufficient holo Power')
        spent = [side.holopower.pop() for _ in range(count)]
        side.archive_cards(spent)
        if emit_event and spent:
            game._event('holopower_archived', player_id=side.player_id,
                        cards=[c.number for c in spent], count=len(spent))
        if side is game.active_player:
            for c in spent:
                if c.number == 'hBP10-052':
                    self.pending_hp_archive_return.append((side.player_id, c))
        return spent

    def _flush_hp_archive_returns(self, game) -> None:
        if not self.pending_hp_archive_return or self.frame:
            return
        queued = list(self.pending_hp_archive_return)
        self.pending_hp_archive_return.clear()
        for pid, card in queued:
            side = game.players[pid]
            if card in side.archive:
                side.take_into_hand(side.archive, card)
                game._event('revealed_to_hand', player_id=pid, card_number=card.number,
                            reason='holopower_gift')

    def on_performance_start(self, game) -> None:
        """Execute start-of-Performance triggers (e.g. hBP10-095 Chicken Warming Venue)."""
        opp = game.passive_player
        tracked_id = self.chicken_venue_pending.pop(opp.player_id, None)
        if tracked_id is None:
            return
        center = opp.zones.get('Center')
        if center is not None and center.id == tracked_id and opp.zones.get('Collab') is not None:
            empty_back = next((z for z, c in opp.zones.items() if z.startswith('Back') and c is None), None)
            if empty_back is not None:
                center.rest()
                opp.move_member('Center', empty_back)
                self.skip_unrest_next_reset.setdefault(opp.player_id, set()).add(center.id)
                game._event('member_moved_back_rested', player_id=opp.player_id,
                            zone=empty_back, card_number=center.number)
                self.sync_stage_hp(game)

    def on_performance_end(self, game) -> None:
        """Execute end-of-Performance triggers (hBP09-110 Yukiyozuki, hBP09-109 Make-up)."""
        side = game.active_player
        # hBP09-110 Yukiyozuki: if attached to <雪花ラミィ> that used an Art this turn, archive it and draw 1
        for zone, host in list(members(side).items()):
            if not host.has_name('雪花ラミィ') or host.id not in game.attacked_members:
                continue
            yuki = next((a for a in list(host.attached) if a.number == 'hBP09-110'), None)
            if yuki is not None:
                host.attached.remove(yuki)
                side.archive_cards([yuki])
                game._event('support_unattached', player_id=side.player_id, zone=zone, card_number=yuki.number)
                self.draw(game, 1)
        # hBP09-109 Make-up: if attached to 1st+ <綺々羅々ヴィヴィ> in Center, optional extra Bloom on a #FLOW GLOW
        center = side.zones.get('Center')
        if (
            center is not None
            and center.level >= 1
            and center.has_name('綺々羅々ヴィヴィ')
            and not side.first_turn
            and any(a.number == 'hBP09-109' for a in center.attached)
            and 'hBP09-109.perf_end' in EFFECT_REGISTRY
        ):
            self.trigger_queue.append(('hBP09-109.perf_end', {'zone': 'Center', 'host_id': center.id}))
            self._pump_triggers(game)

    def check_timing(self, game):
        """Execute hOCG Check Timing: illegal attachment cleanup (11.4.2), HP sync, simultaneous Downs (11.1.2/11.3.1)."""
        if game.game_over:
            return
        self._flush_hp_archive_returns(game)
        sides = (
            [game.active_player, game.passive_player]
            if (game.active_player is not None and game.passive_player is not None)
            else list(game.players.values())
        )
        for _ in range(20):
            self._recompute_stage_hp(game)
            detached_any = False
            # Rule 11.4.2: Remove attached Supports that can no longer stay attached.
            for side in sides:
                for zone, host in list(members(side).items()):
                    for att in list(host.attached):
                        if att.cardType != 'Support':
                            continue
                        illegal = False
                        for eid in getattr(att, 'effect_ids', ()):
                            spec = EFFECT_REGISTRY.get(eid)
                            if spec and spec.can_stay_attached and not spec.can_stay_attached(game, side, zone, host, att):
                                illegal = True
                                break
                        if illegal:
                            host.attached.remove(att)
                            side.archive_cards([att])
                            detached_any = True
                            game._event('support_unattached', player_id=side.player_id,
                                        zone=zone, card_number=att.number)
            if detached_any:
                self._recompute_stage_hp(game)

            downed = []
            for side in sides:
                for zone, host in list(members(side).items()):
                    if host.damage >= host.hp + host.extra_hp:
                        downed.append((side, zone, host))
            if not downed:
                if not detached_any:
                    break
                continue

            # Rule 11.3.1.1: Fire pre-archive hooks while all Downed Holomems and attachments are still on stage.
            for side, zone, host in downed:
                key = (side.player_id, host.id)
                if key in self._down_hooks_fired:
                    continue
                self._down_hooks_fired.add(key)
                self._fire_down_hooks(game, side, zone, host)
                if self.frame:
                    return
            for side, zone, host in downed:
                if side.zones.get(zone) is not host:
                    continue
                key = (side.player_id, host.id)
                self._down_hooks_fired.discard(key)
                no_life = key in self.no_life_down_ids
                self.no_life_down_ids.discard(key)
                life_damage = 0 if no_life else (2 if host.buzz else 1)
                archived = side.down_member(zone)
                self.downed_in_cur_turn.add(side.player_id)
                game._event('member_down', player_id=side.player_id, zone=zone,
                            card_number=host.number, archived=[c.number for c in archived],
                            life_damage=life_damage)
                if life_damage > 0:
                    self.deferred_life.append((side.player_id, life_damage))
        game._check_basic_defeat()

    def on_pre_game(self, game):
        """Invoke Rule 6.2.1.12 pre-game setup hooks (between Life placement and flipping setup Holomems face-up)."""
        for side in game._ordered_players():
            for eid in getattr(side.oshi, 'effect_ids', ()):
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.pre_game:
                    spec.pre_game(self, game, side)

    def compute_baton_cost_mod(self, game, side, zone: str) -> int:
        """Sum Baton Pass cost modifiers from attached Supports, [Gift] auras, and Oshi Stage Skills (8.7.2/10.5.2)."""
        host = side.zones.get(zone)
        if host is None:
            return 0
        mod = 0
        for att in host.attached:
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.baton_cost_mod and zone_matches(spec.active_zones, zone):
                        mod += spec.baton_cost_mod(game, side, zone, host, att)
        for z, member in members(side).items():
            for eid in getattr(member, 'effect_ids', ()):
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'gift' and spec.baton_cost_mod and zone_matches(spec.active_zones, z):
                    mod += spec.baton_cost_mod(game, side, zone, host, member)
        for eid in getattr(side.oshi, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.trigger == 'stage_skill' and spec.baton_cost_mod:
                mod += spec.baton_cost_mod(game, side, zone, host, side.oshi)
        return mod

    def effective_bonus_for(self, side, zone: str) -> int:
        card = side.zones.get(zone) if side is not None else None
        if card is None:
            return 0
        total = self.bonuses.get(card.id, 0)
        for zb in self.zone_bonuses:
            if (
                zb['player_id'] == side.player_id
                and zone in zb['zones']
                and card.id in zb['eligible_ids']
                and (not zb.get('tag') or card.has_tag(zb['tag']))
            ):
                total += zb['amount']
        return total

    def outgoing_attack_bonus(self, game, attacker_side, source_zone: str, include_stage_auras: bool = True) -> int:
        """Sum outgoing positive/negative attack modifiers (turn buffs, attached Supports, and optional Gift/Stage auras)."""
        attacker = attacker_side.zones.get(source_zone)
        if attacker is None or getattr(attacker, 'faceDown', False):
            return 0
        opp_id = 'B' if attacker_side.player_id == 'A' else 'A'
        defender_side = game.players.get(opp_id)
        target_zone = 'Center' if (defender_side and defender_side.zones.get('Center') is not None) else 'Collab'
        mod = self.effective_bonus_for(attacker_side, source_zone) if attacker_side is game.active_player else 0
        for att in attacker.attached:
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.art_damage_mod and zone_matches(spec.active_zones, source_zone):
                        mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, 0, att)
        if include_stage_auras:
            for z, host in members(attacker_side).items():
                for eid in host.effect_ids:
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.trigger == 'gift' and spec.art_damage_mod and zone_matches(spec.active_zones, z):
                        mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, 0, host)
            for eid in getattr(attacker_side.oshi, 'effect_ids', ()):
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'stage_skill' and spec.art_damage_mod:
                    mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, 0, attacker_side.oshi)
        return mod

    def compute_attack_modifier(self, game, attacker_side, source_zone, defender_side, target_zone, art_index) -> int:
        """Sum temporary bonuses, attached Support modifiers, [Gift] auras, Oshi Stage Skills, and target shields."""
        attacker = attacker_side.zones[source_zone]
        target = defender_side.zones[target_zone]
        mod = self.effective_bonus_for(attacker_side, source_zone)
        # Outgoing attached Support, [Gift], and passive Oshi Stage Skill modifiers
        for att in attacker.attached:
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.art_damage_mod and zone_matches(spec.active_zones, source_zone):
                        mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, att)
        for z, host in members(attacker_side).items():
            for eid in host.effect_ids:
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'gift' and spec.art_damage_mod and zone_matches(spec.active_zones, z):
                    mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, host)
        for eid in getattr(attacker_side.oshi, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.trigger == 'stage_skill' and spec.art_damage_mod:
                mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, attacker_side.oshi)
        # Incoming target shields, attached Support, [Gift], and passive Oshi Stage Skill damage reduction
        shield_map = self.shields.get(defender_side.player_id, {})
        mod -= shield_map.get(target.id, 0) + shield_map.get('*', 0)
        for att in target.attached:
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.damage_taken_mod and zone_matches(spec.active_zones, target_zone):
                        mod += spec.damage_taken_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, att)
        for z, host in members(defender_side).items():
            for eid in host.effect_ids:
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'gift' and spec.damage_taken_mod and zone_matches(spec.active_zones, z):
                    mod += spec.damage_taken_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, host)
        for eid in getattr(defender_side.oshi, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.trigger == 'stage_skill' and spec.damage_taken_mod:
                mod += spec.damage_taken_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, defender_side.oshi)
        return mod

    def add_shield(self, player_id: str, amount: int, member_id: int | str = '*'):
        bucket = self.shields.setdefault(player_id, {})
        bucket[member_id] = bucket.get(member_id, 0) + amount

    def deal_effect_damage(self, game, target_side, zone: str, amount: int):
        """Apply special/effect damage (with damage reduction per Official Rule Book p.36) and defer Down to Check Timing."""
        target = target_side.zones.get(zone)
        if target is None or amount <= 0:
            return
        self._recompute_stage_hp(game)
        shield_map = self.shields.get(target_side.player_id, {})
        reduction = shield_map.get(target.id, 0) + shield_map.get('*', 0)
        mod_delta = 0
        for att in target.attached:
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.damage_taken_mod and zone_matches(spec.active_zones, zone):
                        mod_delta += spec.damage_taken_mod(game, game.active_player, '', target_side, zone, -1, att)
        for z, host in members(target_side).items():
            for eid in host.effect_ids:
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'gift' and spec.damage_taken_mod and zone_matches(spec.active_zones, z):
                    mod_delta += spec.damage_taken_mod(game, game.active_player, '', target_side, zone, -1, host)
        for eid in getattr(target_side.oshi, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.trigger == 'stage_skill' and spec.damage_taken_mod:
                mod_delta += spec.damage_taken_mod(game, game.active_player, '', target_side, zone, -1, target_side.oshi)
        dealt = max(0, amount - reduction + mod_delta)
        target.add_damage(dealt)
        game._event('effect_damage', player_id=game.active_player.player_id,
                    target_player=target_side.player_id, zone=zone,
                    target_card=target.number, damage=dealt, total_damage=target.damage,
                    hp=target.hp + target.extra_hp)
        if not self.frame:
            self.check_timing(game)
            if not game.pending_choice:
                self._flush_deferred_life(game)

    def _queue_card_triggers(self, game, card, trigger_kind: str, **context):
        for eid in getattr(card, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.trigger == trigger_kind and spec.resolve:
                if spec.can_activate and not spec.can_activate(self, game, card):
                    continue
                self.trigger_queue.append((eid, dict(context, host_id=card.id)))
        self._pump_triggers(game)

    def _pump_triggers(self, game):
        if not self.frame and not self.answers and not game.game_over and self.trigger_queue:
            eid, ctx = self.trigger_queue.pop(0)
            self.begin(game, eid, **ctx)

    def on_deploy(self, game, zone: str, card):
        self.sync_stage_hp(game)
        self._queue_card_triggers(game, card, 'debut', zone=zone)

    def on_bloom(self, game, zone: str, card, previous_card):
        # Card.bloom() copies previous_card.extra_hp onto card; transfer tracked managed delta so it isn't double-counted.
        owner = next((p for p in game.players.values() if p.zones.get(zone) is card), None)
        if owner is not None:
            prev_key = (owner.player_id, previous_card.id)
            if prev_key in self._managed_extra_hp:
                self._managed_extra_hp[(owner.player_id, card.id)] = self._managed_extra_hp.pop(prev_key)
            # Rule 5.14.3 / 10.10.2: Blooming preserves eligibility for existing stage-scoped continuous effects.
            for zb in self.zone_bonuses:
                if zb['player_id'] == owner.player_id and previous_card.id in zb['eligible_ids']:
                    zb['eligible_ids'].add(card.id)
        self.sync_stage_hp(game)
        self._queue_card_triggers(game, card, 'bloom', zone=zone, previous_card=previous_card.number)

    def on_support_attached(self, game, zone: str, card):
        self.sync_stage_hp(game)
        for eid in getattr(card, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.resolve and not spec.on_down:
                self.trigger_queue.append((eid, dict(zone=zone, attached_support=card.id)))
        self._pump_triggers(game)

    def begin(self, game, eid, **context):
        self.frame = dict(eid=eid, **context)
        actor_id = context.get('owner_id', game.active_player.player_id)
        game._event('effect_started', player_id=actor_id, effect_id=eid)
        self.resolve(game)

    def ask(self, game, step, choices, player_id=None):
        self.frame['step'] = step
        self.answers = [dict(type='effect_choice', step=step, **card) for card in choices]
        if not self.answers:
            raise RuntimeError(f'No answers for {step}')
        owner = player_id or self.frame.get('owner_id') or game.active_player.player_id
        game.pending_choice = dict(kind='effect', player_id=owner,
                                effect_id=self.frame['eid'], step=step)

    def pay_skill(self, game, eid):
        side = game.active_player
        skill = next((k for k in side.oshi.skills if k['effect_id'] == eid))
        spent_cards = self.archive_holopower(game, side, skill['cost'], emit_event=False)
        self.last_paid_holopower_cards = list(spent_cards)
        spent = [c.number for c in spent_cards]
        if skill.get('stageSkill'):
            self.stage_skill_used = True
        elif skill['sp']:
            self.sp_used.add(side.player_id)
        else:
            self.normal_used = True
        game._event('oshi_skill_used', player_id=side.player_id, effect_id=eid, archived=spent)

    def _flush_deferred_life(self, game):
        if game.game_over or not self.deferred_life:
            return
        if game.pending_choice and game.pending_choice.get('kind') == 'attach_life':
            remaining = []
            for pid, count in self.deferred_life:
                if pid == game.pending_choice['player_id']:
                    game.pending_choice['remaining'] += count
                else:
                    remaining.append((pid, count))
            self.deferred_life = remaining
            return
        # Rule 11.5.1.1: Resolve Turn Player's Life damage before Non-Turn Player's Life damage.
        active_pid = game.active_player.player_id if game.active_player else None
        if active_pid is not None and any(pid == active_pid for pid, _ in self.deferred_life):
            target_pid = active_pid
        else:
            target_pid = self.deferred_life[0][0]
        count = sum(c for pid, c in self.deferred_life if pid == target_pid)
        self.deferred_life = [(pid, c) for pid, c in self.deferred_life if pid != target_pid]
        if count > 0 and not game._check_basic_defeat():
            game.pending_choice = {'kind': 'attach_life', 'player_id': target_pid, 'remaining': count}
            game._reveal_life()

    @staticmethod
    def _find_member_zone(side, member_id: int | None, fallback_zone: str) -> str | None:
        if member_id is not None:
            for z, c in side.zones.items():
                if c is not None and c.id == member_id:
                    return z
            return None
        return fallback_zone if side.zones.get(fallback_zone) is not None else None

    def finish(self, game):
        side = game.players[self.frame['owner_id']] if 'owner_id' in self.frame else game.active_player
        frame = self.frame
        self.frame = {}
        self.answers = []
        if game.pending_choice and game.pending_choice.get('kind') == 'effect':
            game.pending_choice = None
        else:
            game.pending_choice = None
        if 'support' in frame:
            side.finish_support(frame['support'])
        game._event('effect_resolved', player_id=side.player_id, effect_id=frame['eid'])
        # Rules 12.3.4.2-12.3.4.5 & 10.1.1: Deal the declared Art's damage before Check Timing runs so
        # on-down hooks (e.g. GuyRyS) triggered by pre-damage special damage never drop the main Art attack.
        if 'attack' in frame and not game.game_over:
            atk_zone = self._find_member_zone(side, frame.get('attacker_id'), frame['attack']['source'])
            tgt_zone = self._find_member_zone(game.passive_player, frame.get('target_id'), frame['attack']['target'])
            if atk_zone is not None and tgt_zone is not None:
                resolved_attack = dict(frame['attack'], source=atk_zone, target=tgt_zone)
                self.damage(game, resolved_attack, frame.get('extra_damage', 0))
            else:
                attacker = side.zones.get(frame['attack']['source'])
                game.attacked_zones.add(frame['attack']['source'])
                if frame.get('attacker_id') is not None:
                    game.attacked_members.add(frame['attacker_id'])
                elif attacker is not None:
                    game.attacked_members.add(attacker.id)
        if not self.frame and not frame.get('skip_check_timing'):
            self.check_timing(game)
            if self.frame:
                return
        if not self.frame:
            self._flush_deferred_life(game)
        if not self.frame and not game.pending_choice and self.trigger_queue:
            self._pump_triggers(game)

    def damage(self, game, attack, extra=0):
        mod = self.compute_attack_modifier(
            game, game.active_player, attack['source'],
            game.passive_player, attack['target'], attack['art_index']
        )
        game._deal_attack(attack, extra + mod)

    def draw(self, game, count):
        side = game.active_player
        before = len(side.hand)
        side.draw_card(count)
        game._event('effect_draw', player_id=side.player_id, count=len(side.hand) - before)

    def bonus(self, game, amount, white=False):
        center = game.active_player.zones['Center']
        if center and (not white or 'White' in center.color):
            self.bonuses[center.id] = self.bonuses.get(center.id, 0) + amount
            game._event('arts_bonus', player_id=game.active_player.player_id, card_number=center.number, amount=amount)

    def send(self, game, source, card, zone):
        side = game.active_player
        side.send_cheer(source, card, zone)
        game._event('effect_cheer', player_id=side.player_id, card_number=card.number, zone=zone)

    def resolve(self, game):
        side = game.active_player
        eid = self.frame['eid']
        if eid == NODOKA:
            self.draw(game, 3)
        elif eid == MANAGER:
            side.shuffle_hand_into_deck()
            self.draw(game, 5)
        elif eid in (SUB_PC, FIRST_GRAVITY):
            return self.look(game, 5 if eid == SUB_PC else 4)
        elif eid == GREAT_PC:
            candidates = [card for card in side.deck if card.cardType == 'Holomem' and card.level in (1, 2) and not card.buzz]
            return self.ask(game, 'search', self.card_options(candidates) + [{'card_id': None}])
        elif eid == LISTENERS:
            return self.roll(game, None)
        elif eid == SORA_OSHI:
            moves = [dict(source=zone, cheer_id=card.id, zone=target) for zone, card in cheer_on_stage(side) for target in members(side)]
            if moves:
                return self.ask(game, 'reattach', moves)
        elif eid == SORA_SP:
            backs = [zone for zone, _ in game._backs(game.passive_player)]
            if backs and game.passive_player.zones['Center']:
                return self.ask(game, 'swap', options('zone', backs))
            self.bonus(game, 50, white=True)
        elif eid == AZKI_SP:
            zones = [zone for zone, card in members(side).items() if 'Green' in card.color]
            if zones and cheers_in_archive(side):
                return self.ask(game, 'green_target', options('zone', zones))
        elif eid == DANCE:
            self.bonus(game, 20)
        elif eid == HOPE:
            if side.holopower:
                return self.ask(game, 'look_power', self.card_options(side.holopower))
            if side.hand:
                return self.ask(game, 'replace_power', self.card_options(side.hand))
        elif eid == PAINT:
            cheers = [card for card in cheers_in_archive(side) if card.cheer_color in ('Green', 'White')]
            if side.zones['Center'] and cheers:
                return self.ask(game, 'paint', self.card_options(cheers) + [{'card_id': None}])
        elif eid == KOYORI:
            center = side.zones['Center']
            if center and center.has_name(SORA):
                self.draw(game, 1)
            if center and center.has_name(AZKI) and side.cheer_deck:
                # Rule 5.21.2: Reveal Cheer from Cheer Deck publicly before attaching.
                game._event('effect_cheer_revealed', player_id=side.player_id, card_number=side.cheer_deck[0].number)
                self.send(game, side.cheer_deck, side.cheer_deck[0], 'Center')
        elif eid in (MAP, DESTINY, FUTURE):
            choices = [{'roll': True}, {'roll': False}]
            if side.oshi.number == 'hSD01-002' and (not self.normal_used) and (len(side.holopower) >= side.oshi.skill_cost):
                choices.extend(({'roll': True, 'declare': n} for n in range(1, 7)))
            return self.ask(game, 'roll', choices)
        elif eid == SYMPATHY:
            if any((card.has_name(AZKI) for card in members(side).values())):
                self.frame['extra_damage'] = 50
        elif eid == GRAVITY:
            if side.cheer_deck and any((card.has_name(SORA) for card in members(side).values())):
                return self.offer_top_cheer(game, list(members(side)))
        elif eid in EFFECT_REGISTRY and EFFECT_REGISTRY[eid].resolve is not None:
            return EFFECT_REGISTRY[eid].resolve(self, game)
        else:
            raise ValueError(f'Unbound effect {eid}')
        self.finish(game)

    @staticmethod
    def card_options(cards):
        return [dict(card_id=card.id, card_number=card.number) for card in cards]

    def look(self, game, count):
        side = game.active_player
        looked = side.deck[:count]
        if self.frame['eid'] == SUB_PC:
            eligible = [card for card in looked if card.cardType == 'Support' and card.limited]
            max_take = 1
        else:
            eligible = [card for card in looked if card.cardType == 'Holomem' and (card.has_name(SORA) or card.has_name(AZKI))]
            max_take = len(eligible)
        self.frame.update(look_ids=[card.id for card in looked], eligible=[card.id for card in eligible], max_take=max_take)
        self.ask(game, 'look_and_order', [dict(looked=self.card_options(looked), eligible=self.frame['eligible'], max_take=max_take)])

    def validate(self, action):
        if self.frame.get('step') != 'look_and_order':
            if not any((same_action(action, option) for option in self.answers)):
                raise ValueError('Invalid effect choice')
            return
        if set(action) != {'type', 'step', 'take', 'bottom'} or action['type'] != 'effect_choice' or action['step'] != 'look_and_order':
            raise ValueError('Expected take and bottom lists')
        take, bottom = (action['take'], action['bottom'])
        if not all((type(x) is list for x in (take, bottom))) or any((type(i) is not int for i in take + bottom)):
            raise ValueError('Invalid selection IDs')
        if (len(take)>self.frame['max_take'] or not set(take)<=set(self.frame['eligible']) or
                sorted(take+bottom)!=sorted(self.frame['look_ids'])):
            raise ValueError('Partition all inspected cards exactly once')

    def offer_top_cheer(self, game, zones):
        cheer = game.active_player.cheer_deck[0]
        # Public reveal before choosing a destination (5.21.2).
        game._event('effect_cheer_revealed', player_id=game.active_player.player_id, card_number=cheer.number)
        self.ask(game, 'send_top', options('zone', zones))

    def after_map(self, game):
        if self.frame.get('die') == 1:
            empty = [zone for zone, card in game.active_player.zones.items() if zone.startswith('Back') and card is None]
            if empty:
                return self.ask(game, 'move_back', options('zone', empty + [None]))
        self.finish(game)

    def roll(self, game, declared):
        side = game.active_player
        eid = self.frame['eid']
        if declared is not None:
            self.pay_skill(game, AZKI_OSHI)
        natural = game.rng.randint(1, 6)  # 5.24.4 applies the declaration after rolling.
        face = natural if declared is None else declared
        self.frame['die'] = face
        game._event('die_roll', player_id=side.player_id, effect_id=eid, rolled=natural, result=face, declared=declared)
        if eid == LISTENERS and face >= 3:
            choices = [dict(card_id=card.id, card_number=card.number, zone=zone) for card in cheers_in_archive(side) for zone in members(side)]
            if choices:
                return self.ask(game, 'recover_cheer', choices)
        if eid == MAP:
            backs = [zone for zone, _ in game._backs(side)]
            if face <= 4 and side.cheer_deck and backs:
                return self.offer_top_cheer(game, backs)
            return self.after_map(game)
        if eid == DESTINY:
            self.frame['extra_damage'] = 50 * (face % 2) + 50 * (face == 1)
        if eid == FUTURE:
            if face % 2:
                if side.cheer_deck:
                    # Rule 5.21.2: Reveal Cheer from Cheer Deck publicly before attaching.
                    game._event('effect_cheer_revealed', player_id=side.player_id, card_number=side.cheer_deck[0].number)
                    self.send(game, side.cheer_deck, side.cheer_deck[0], self.frame['attack']['source'])
            else:
                self.draw(game, 1)
        self.finish(game)

    def choose(self, game, action):
        self.validate(action)  # includes all partitions before moving any card
        eid = self.frame.get('eid')
        if eid not in ACTIVE and eid in EFFECT_REGISTRY and EFFECT_REGISTRY[eid].choose is not None:
            return EFFECT_REGISTRY[eid].choose(self, game, action)
        side = game.active_player
        step = action['step']
        def selected_card(cards):
            return next((card for card in cards if card.id == action['card_id']))
        if step == 'roll' and action['roll']:
            return self.roll(game, action.get('declare'))
        if step == 'look_and_order':
            taken = side.resolve_look(self.frame['look_ids'], action['take'], action['bottom'])
            self.reveal(game, taken)
        elif step == 'search':
            if action['card_id'] is not None:
                card = selected_card(side.deck)
                side.take_into_hand(side.deck, card)
                self.reveal(game, [card])
            side.shuffle_deck()
        elif step == 'look_power':
            card = selected_card(side.holopower)
            side.take_into_hand(side.holopower, card)
            self.reveal(game, [card])
            return self.ask(game, 'replace_power', self.card_options(side.hand))
        elif step == 'replace_power':
            side.hand_to_power(selected_card(side.hand))
        elif step == 'reattach':
            host = side.zones[action['source']]
            card = next((card for card in host.attached if card.id == action['cheer_id']))
            if action['source'] != action['zone']:
                self.send(game, host.attached, card, action['zone'])
        elif step == 'swap':
            game.passive_player.move_member('Center', action['zone'])
            game._event('oshi_swap', player_id=side.player_id, back=action['zone'])
            self.bonus(game, 50, white=True)
        elif step == 'green_target':
            self.frame['zone'] = action['zone']
            return self.choose_archive(game)
        elif step == 'green_cheer' and action['card_id'] is not None:
            self.send(game, side.archive, selected_card(side.archive), self.frame['zone'])
            if cheers_in_archive(side):
                return self.choose_archive(game)
        elif step == 'paint' and action['card_id'] is not None:
            self.send(game, side.archive, selected_card(side.archive), 'Center')
        elif step == 'recover_cheer':
            self.send(game, side.archive, selected_card(side.archive), action['zone'])
        elif step == 'send_top':
            self.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
            if self.frame['eid'] == MAP:
                return self.after_map(game)
        elif step == 'move_back' and action['zone'] is not None:
            side.move_member('Collab', action['zone'])
            game._event('collab_moved_back', player_id=side.player_id, zone=action['zone'])
        elif self.frame.get('eid') in EFFECT_REGISTRY and EFFECT_REGISTRY[self.frame['eid']].choose is not None:
            return EFFECT_REGISTRY[self.frame['eid']].choose(self, game, action)
        self.finish(game)

    def choose_archive(self, game):
        self.ask(game, 'green_cheer', self.card_options(cheers_in_archive(game.active_player)) + [{'card_id': None}])

    @staticmethod
    def reveal(game, cards):
        for card in cards:
            game._event('revealed_to_hand', player_id=game.active_player.player_id, card_number=card.number)
