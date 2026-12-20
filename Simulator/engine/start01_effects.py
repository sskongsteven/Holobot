"""Executable rules for the Start01 card pool and modular v2 expansion hooks.

Game owns timing and pending choices. Start01 cards execute identically to M3b,
while expansion cards (hBP01..hBP10+) dispatch through engine.effect_registry.
"""
from dataclasses import dataclass, field
from .basic_rules import same_action
from .effect_registry import EFFECT_REGISTRY, register_effect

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
    shields: dict = field(default_factory=dict)
    # Private continuation. Only legal response options go to the decision owner.
    frame: dict = field(default_factory=dict)
    answers: list = field(default_factory=list)
    trigger_queue: list = field(default_factory=list)
    deferred_life: list = field(default_factory=list)

    def reset_turn(self):
        self.limited = self.normal_used = self.stage_skill_used = False
        self.bonuses.clear()
        # Expire shields that lasted until the start/end of this active player's turn.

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

    def sync_stage_hp(self, game):
        """Recompute dynamic extra_hp from attached Tools/Mascots/Fans and [Gift] passives."""
        for side in game.players.values():
            gift_specs = [
                (z, m, EFFECT_REGISTRY[eid])
                for z, m in members(side).items()
                for eid in m.effect_ids
                if eid in EFFECT_REGISTRY and EFFECT_REGISTRY[eid].trigger == 'gift' and EFFECT_REGISTRY[eid].hp_mod
            ]
            for zone, host in members(side).items():
                bonus_hp = 0
                for att in host.attached:
                    if att.cardType == 'Support':
                        for eid in getattr(att, 'effect_ids', ()):
                            spec = EFFECT_REGISTRY.get(eid)
                            if spec and spec.hp_mod:
                                bonus_hp += spec.hp_mod(game, zone, host, att)
                for g_zone, g_host, g_spec in gift_specs:
                    bonus_hp += g_spec.hp_mod(game, zone, host, g_host)
                host.extra_hp = max(0, bonus_hp)

    def compute_attack_modifier(self, game, attacker_side, source_zone, defender_side, target_zone, art_index) -> int:
        """Sum temporary bonuses, attached Support modifiers, [Gift] auras, and target shields."""
        attacker = attacker_side.zones[source_zone]
        target = defender_side.zones[target_zone]
        mod = self.bonuses.get(attacker.id, 0)
        # Outgoing attached Support & [Gift] modifiers
        for att in attacker.attached:
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.art_damage_mod:
                        mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, att)
        for z, host in members(attacker_side).items():
            for eid in host.effect_ids:
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'gift' and spec.art_damage_mod:
                    mod += spec.art_damage_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, host)
        # Incoming target shields & [Gift] damage reduction
        shield_map = self.shields.get(defender_side.player_id, {})
        mod -= shield_map.get(target.id, 0) + shield_map.get('*', 0)
        for att in target.attached:
            if att.cardType == 'Support':
                for eid in getattr(att, 'effect_ids', ()):
                    spec = EFFECT_REGISTRY.get(eid)
                    if spec and spec.damage_taken_mod:
                        mod += spec.damage_taken_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, att)
        for z, host in members(defender_side).items():
            for eid in host.effect_ids:
                spec = EFFECT_REGISTRY.get(eid)
                if spec and spec.trigger == 'gift' and spec.damage_taken_mod:
                    mod += spec.damage_taken_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, host)
        return mod

    def add_shield(self, player_id: str, amount: int, member_id: int | str = '*'):
        bucket = self.shields.setdefault(player_id, {})
        bucket[member_id] = bucket.get(member_id, 0) + amount

    def deal_effect_damage(self, game, target_side, zone: str, amount: int):
        """Apply non-Art effect damage (including bench snipes) and queue Down / Life transfer."""
        target = target_side.zones.get(zone)
        if target is None or amount <= 0:
            return
        self.sync_stage_hp(game)
        shield_map = self.shields.get(target_side.player_id, {})
        reduction = shield_map.get(target.id, 0) + shield_map.get('*', 0)
        dealt = max(0, amount - reduction)
        target.add_damage(dealt)
        game._event('effect_damage', player_id=game.active_player.player_id,
                    target_player=target_side.player_id, zone=zone,
                    target_card=target.number, damage=dealt, total_damage=target.damage,
                    hp=target.hp + target.extra_hp)
        if target.damage >= target.hp + target.extra_hp:
            life_damage = 2 if target.buzz else 1
            archived = target_side.down_member(zone)
            game._event('member_down', player_id=target_side.player_id, zone=zone,
                        card_number=target.number, archived=[c.number for c in archived],
                        life_damage=life_damage)
            self.sync_stage_hp(game)
            if not game._check_basic_defeat():
                self.deferred_life.append((target_side.player_id, life_damage))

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
        self.sync_stage_hp(game)
        self._queue_card_triggers(game, card, 'bloom', zone=zone, previous_card=previous_card.number)

    def on_support_attached(self, game, zone: str, card):
        self.sync_stage_hp(game)
        for eid in getattr(card, 'effect_ids', ()):
            spec = EFFECT_REGISTRY.get(eid)
            if spec and spec.resolve:
                self.trigger_queue.append((eid, dict(zone=zone, attached_support=card.id)))
        self._pump_triggers(game)

    def begin(self, game, eid, **context):
        self.frame = dict(eid=eid, **context)
        game._event('effect_started', player_id=game.active_player.player_id, effect_id=eid)
        self.resolve(game)

    def ask(self, game, step, choices):
        self.frame['step'] = step
        self.answers = [dict(type='effect_choice', step=step, **card) for card in choices]
        if not self.answers:
            raise RuntimeError(f'No answers for {step}')
        game.pending_choice = dict(kind='effect',player_id=game.active_player.player_id,
                                effect_id=self.frame['eid'], step=step)

    def pay_skill(self, game, eid):
        side = game.active_player
        skill = next((k for k in side.oshi.skills if k['effect_id'] == eid))
        spent = side.pay_holopower(skill['cost'])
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
            for pid, count in self.deferred_life:
                if pid == game.pending_choice['player_id']:
                    game.pending_choice['remaining'] += count
            self.deferred_life.clear()
            return
        pid, count = self.deferred_life.pop(0)
        while self.deferred_life and self.deferred_life[0][0] == pid:
            count += self.deferred_life.pop(0)[1]
        if not game._check_basic_defeat():
            game.pending_choice = {'kind': 'attach_life', 'player_id': pid, 'remaining': count}
            game._reveal_life()

    def finish(self, game):
        side = game.active_player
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
        if 'attack' in frame and not game.game_over:
            if game.passive_player.zones.get(frame['attack']['target']) is not None:
                self.damage(game, frame['attack'], frame.get('extra_damage', 0))
            else:
                attacker = side.zones.get(frame['attack']['source'])
                game.attacked_zones.add(frame['attack']['source'])
                if attacker is not None:
                    game.attacked_members.add(attacker.id)
        self._flush_deferred_life(game)
        if not game.pending_choice and self.trigger_queue:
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
                    self.send(game, side.cheer_deck, side.cheer_deck[0], self.frame['attack']['source'])
            else:
                self.draw(game, 1)
        self.finish(game)

    def choose(self, game, action):
        self.validate(action)  # includes all partitions before moving any card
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
