"""Modular hOCG expansion card effect handlers (FUWAMOCO & IRyS constructed decks).

Registers all non-Start01 cards in Simulator/data/expansion via engine.effect_registry
using only the existing HolobotNet-v2 ACTION_KINDS so network tensor shapes remain
100% constant and compatible with live PC2 training checkpoints.
"""
from __future__ import annotations

from engine.effect_registry import register_effect
from engine.enums import BloomCode
from engine.start01_effects import (
    Effects,
    cheers_in_archive,
    cheer_on_stage,
    members,
    options,
)

FUWAWA = 'フワワ・アビスガード'
MOCOCO = 'モココ・アビスガード'
IRYS = 'IRyS'
TAG_ADVENT = '#Advent'
TAG_PROMISE = '#Promise'


def _count_stage_cheers_of_color(side, color_name: str) -> int:
    total = 0
    for host in members(side).values():
        for c in host.attached:
            if c.cardType == 'Cheer' and color_name in Effects.effective_cheer_colors(side, host, c):
                total += 1
    return total


def _host_cheers_of_color(side, host, color_name: str) -> list:
    return [
        c for c in host.attached
        if c.cardType == 'Cheer' and color_name in Effects.effective_cheer_colors(side, host, c)
    ]


def _all_stage_have_tag(side, tag: str) -> bool:
    ms = list(members(side).values())
    return bool(ms) and all(m.has_tag(tag) for m in ms)


def _empty_back_zone(game, side) -> str | None:
    if game._stage_count(side) >= 6:
        return None
    return next((z for z, c in side.zones.items() if z.startswith('Back') and c is None), None)


def _add_zone_bonus(effects: Effects, game, side, zone: str, amount: int) -> None:
    host = side.zones.get(zone)
    if host is not None and amount > 0:
        effects.bonuses[host.id] = effects.bonuses.get(host.id, 0) + amount
        game._event(
            'arts_bonus',
            player_id=side.player_id,
            zone=zone,
            card_number=host.number,
            amount=amount,
            source_eid=effects.frame.get('eid', ''),
        )


def _return_back_debut_to_deck_bottom(game, side, zone: str) -> None:
    """Return a Back Debut holomem to bottom of main deck; archive all attached/underneath cards (Q562/Q563)."""
    host = side.zones[zone]
    side.zones[zone] = None
    archived = [*host.onTopOf, *host.attached]
    host.onTopOf = []
    host.attached = []
    if archived:
        side.archive_cards(archived)
    host.onstage = False
    host.unrest()
    host.attachedTo = host.id
    host.clear_damage()
    host.clear_extra_hp()
    host.bloomed_this_turn = False
    host.flipDown()
    side.deck.append(host)
    game._event('member_returned_to_deck', player_id=side.player_id, zone=zone, card_number=host.number)


def _deploy_from_deck(effects: Effects, game, side, card) -> str | None:
    zone = _empty_back_zone(game, side)
    if zone is None:
        return None
    side.deck.remove(card)
    card.flipUp()
    card.unrest()
    card.onstage = True
    side.zones[zone] = card
    game.entered_this_turn.add(card.id)
    game._event('member_deployed', player_id=side.player_id, zone=zone, card_number=card.number)
    effects.on_deploy(game, zone, card)
    return zone


def _top_deck_to_holopower(game, side, count: int) -> int:
    moved = 0
    for _ in range(count):
        if not side.deck:
            break
        card = side.deck.pop(0)
        card.trulyHide()
        side.holopower.append(card)
        moved += 1
    if moved:
        game._event('holopower_added', player_id=side.player_id, count=moved)
    return moved


# ---------------------------------------------------------------------------
# Core rules & Cheer cards
# ---------------------------------------------------------------------------
for _core_eid in (
    'hY03-001.ability.1',
    'hY05-001.ability.1',
    'hBP03-050.extra.1',
):
    register_effect(_core_eid, 'core', ())


# ---------------------------------------------------------------------------
# FUWAMOCO Oshi & Holomem & Support Effects
# ---------------------------------------------------------------------------

# hBP08-003 FUWAMOCO Oshi Stage Skill (passive: handled in Effects.effective_cheer_colors)
register_effect('hBP08-003.stage_skill', 'stage_skill', ('cheer_move',))


def _fwmc_oshi_step2(effects: Effects, game) -> None:
    side = game.active_player
    if _count_stage_cheers_of_color(side, 'Blue') > 0:
        cheers = cheers_in_archive(side)
        advent_zones = [z for z, m in members(side).items() if m.has_tag(TAG_ADVENT)]
        if cheers and advent_zones:
            choices = [
                dict(card_id=c.id, card_number=c.number, zone=z)
                for c in cheers for z in advent_zones
            ]
            effects.frame['phase'] = 'cheer'
            effects.ask(game, 'recover_cheer', choices)
            return
    effects.finish(game)


def _fwmc_oshi_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if _count_stage_cheers_of_color(side, 'Red') > 0:
        advent_arch = [c for c in side.archive if c.cardType == 'Holomem' and c.has_tag(TAG_ADVENT)]
        if advent_arch:
            effects.frame['phase'] = 'holomem'
            effects.ask(game, 'paint', effects.card_options(advent_arch))
            return
    _fwmc_oshi_step2(effects, game)


def _fwmc_oshi_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'holomem':
        card = next(c for c in side.archive if c.id == action['card_id'])
        side.take_into_hand(side.archive, card)
        effects.reveal(game, [card])
        _fwmc_oshi_step2(effects, game)
        return
    card = next(c for c in side.archive if c.id == action['card_id'])
    effects.send(game, side.archive, card, action['zone'])
    effects.finish(game)


register_effect(
    'hBP08-003.oshi',
    'oshi_skill',
    ('archive_recover', 'cheer_from_archive', 'holopower'),
    resolve=_fwmc_oshi_resolve,
    choose=_fwmc_oshi_choose,
)


# hSD14-010 holoAN (Support · Staff · LIMITED: Draw 3 cards)
def _holoan_can(effects: Effects, game, card) -> bool:
    return bool(game.active_player.deck)


def _holoan_resolve(effects: Effects, game) -> None:
    effects.draw(game, 3)
    effects.finish(game)


register_effect(
    'hSD14-010.ability.1',
    'support',
    ('draw',),
    can_activate=_holoan_can,
    resolve=_holoan_resolve,
)


# hSD12-014 Fuwawa Debut (Collab: return Back Debut -> top Cheer to a holomem)
def _sd12_fuwawa_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if _all_stage_have_tag(side, TAG_ADVENT):
        back_debuts = [z for z, m in game._backs(side) if m.level == 0]
        if back_debuts:
            effects.frame['phase'] = 'return_debut'
            effects.ask(game, 'green_target', options('zone', back_debuts) + [{'card_id': None}])
            return
    effects.finish(game)


def _sd12_fuwawa_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'return_debut':
        if action.get('card_id') is None and not action.get('zone'):
            effects.finish(game)
            return
        _return_back_debut_to_deck_bottom(game, side, action['zone'])
        effects.sync_stage_hp(game, check_downs=False)
        if side.cheer_deck and members(side):
            effects.frame['phase'] = 'send_top'
            effects.offer_top_cheer(game, list(members(side)))
            return
        effects.finish(game)
        return
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hSD12-014.collab',
    'collab',
    ('cheer_from_deck',),
    resolve=_sd12_fuwawa_resolve,
    choose=_sd12_fuwawa_choose,
)


# hSD12-013 Mococo Debut (Collab: return Back Debut -> draw 2)
def _sd12_mococo_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if _all_stage_have_tag(side, TAG_ADVENT):
        back_debuts = [z for z, m in game._backs(side) if m.level == 0]
        if back_debuts:
            effects.ask(game, 'green_target', options('zone', back_debuts) + [{'card_id': None}])
            return
    effects.finish(game)


def _sd12_mococo_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('zone'):
        _return_back_debut_to_deck_bottom(game, side, action['zone'])
        effects.sync_stage_hp(game, check_downs=False)
        effects.draw(game, 2)
    effects.finish(game)


register_effect(
    'hSD12-013.collab',
    'collab',
    ('draw',),
    resolve=_sd12_mococo_resolve,
    choose=_sd12_mococo_choose,
)


# hSD12-015 Jailbreak Accomplices (1/turn by name, all #Advent, 20 to opp Center, 1 archive Cheer -> holomem)
def _sd12_accomplices_can(effects: Effects, game, card) -> bool:
    side = game.active_player
    return (
        card.name[0] not in effects.used_card_names_this_turn
        and _all_stage_have_tag(side, TAG_ADVENT)
    )


def _sd12_accomplices_resolve(effects: Effects, game) -> None:
    side = game.active_player
    effects.used_card_names_this_turn.add('脱獄を果たした共犯者たち')
    if game.passive_player.zones.get('Center') is not None:
        effects.deal_effect_damage(game, game.passive_player, 'Center', 20)
    cheers = cheers_in_archive(side)
    zones = list(members(side))
    if cheers and zones:
        choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in cheers for z in zones]
        effects.ask(game, 'recover_cheer', choices)
        return
    effects.finish(game)


def _sd12_accomplices_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.archive if c.id == action['card_id'])
    effects.send(game, side.archive, card, action['zone'])
    effects.finish(game)


register_effect(
    'hSD12-015.ability.1',
    'support',
    ('bench_damage', 'cheer_from_archive'),
    can_activate=_sd12_accomplices_can,
    resolve=_sd12_accomplices_resolve,
    choose=_sd12_accomplices_choose,
)


# hBP07-094 Barely-Bad Robot (LIMITED: shuffle hand draw 4; if Life <= 3 both players shuffle hand draw 4)
def _giriwaru_resolve(effects: Effects, game) -> None:
    side = game.active_player
    opp = game.passive_player
    both = len(side.life) <= 3
    side.shuffle_hand_into_deck()
    game._event('deck_reset_shuffle', player_id=side.player_id, include_archive=False, both=both)
    effects.draw(game, 4)
    if both:
        opp.shuffle_hand_into_deck()
        before = len(opp.hand)
        opp.draw_card(4)
        game._event('effect_draw', player_id=opp.player_id, count=len(opp.hand) - before)
    effects.finish(game)


register_effect('hBP07-094.ability.1', 'support', ('draw',), resolve=_giriwaru_resolve)


# hBP01-108 So, That Makes You My Enemy (LIMITED: swap opposing Center & Back)
def _enemy_can(effects: Effects, game, card) -> bool:
    opp = game.passive_player
    return opp.zones.get('Center') is not None and bool(game._backs(opp))


def _enemy_resolve(effects: Effects, game) -> None:
    backs = [z for z, _ in game._backs(game.passive_player)]
    if backs and game.passive_player.zones.get('Center') is not None:
        effects.ask(game, 'swap', options('zone', backs))
        return
    effects.finish(game)


def _enemy_choose(effects: Effects, game, action: dict) -> None:
    game.passive_player.move_member('Center', action['zone'])
    game._event('oshi_swap', player_id=game.active_player.player_id, back=action['zone'])
    effects.finish(game)


register_effect(
    'hBP01-108.ability.1',
    'support',
    ('force_swap',),
    can_activate=_enemy_can,
    resolve=_enemy_resolve,
    choose=_enemy_choose,
)


# hBP03-038 Mococo 1st Bloom (from Debut: search deck for 1st Fuwawa)
def _mococo_038_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    prev_num = effects.frame.get('previous_card')
    zone = effects.frame.get('zone')
    host = side.zones.get(zone)
    from_debut = bool(host and host.onTopOf and host.onTopOf[0].level == 0)
    if from_debut:
        cands = [
            c for c in side.deck
            if c.cardType == 'Holomem' and c.level == 1 and c.has_name(FUWAWA)
        ]
        effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
        return
    effects.finish(game)


def _simple_search_to_hand_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.deck if c.id == action['card_id'])
        side.take_into_hand(side.deck, card)
        effects.reveal(game, [card])
    side.shuffle_deck()
    effects.finish(game)


register_effect(
    'hBP03-038.bloom',
    'bloom',
    ('search',),
    resolve=_mococo_038_bloom_resolve,
    choose=_simple_search_to_hand_choose,
)


# hBP03-037 Mococo Debut Art 1 (free cost handled in Effects.can_pay_art; no extra resolution)
register_effect('hBP03-037.art.1', 'art', (), resolve=lambda e, g: e.finish(g))


# hBP03-050 FUWAMOCO 1st Art 1 (search Cheer deck for Red or Blue Cheer -> #Advent holomem, shuffle Cheer deck)
def _fwmc_050_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cheers = [c for c in side.cheer_deck if c.cheer_color in ('Red', 'Blue')]
    advent_zones = [z for z, m in members(side).items() if m.has_tag(TAG_ADVENT)]
    if cheers and advent_zones:
        # Deduplicate by Cheer color since Cheer deck will be shuffled afterward
        seen_cols = set()
        rep_cheers = []
        for c in cheers:
            if c.cheer_color not in seen_cols:
                seen_cols.add(c.cheer_color)
                rep_cheers.append(c)
        choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in rep_cheers for z in advent_zones]
        effects.ask(game, 'recover_cheer', choices)
        return
    if side.cheer_deck:
        side.shuffle_cheer_deck()
    effects.finish(game)


def _fwmc_050_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.cheer_deck if c.id == action['card_id'])
    effects.send(game, side.cheer_deck, card, action['zone'])
    side.shuffle_cheer_deck()
    effects.finish(game)


register_effect(
    'hBP03-050.art.1',
    'art',
    ('cheer_from_deck',),
    resolve=_fwmc_050_art_resolve,
    choose=_fwmc_050_art_choose,
)


# hBP08-034 Mococo Debut Collab (2nd player first turn: deploy 1 Debut Fuwawa + 1 Debut Mococo from deck)
def _mococo_034_step2(effects: Effects, game) -> None:
    side = game.active_player
    if _empty_back_zone(game, side) is not None:
        cands = [c for c in side.deck if c.cardType == 'Holomem' and c.level == 0 and c.has_name(MOCOCO)]
        if cands:
            effects.frame['phase'] = 'mococo'
            effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
            return
    side.shuffle_deck()
    effects.finish(game)


def _mococo_034_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.player_id == game.second_player_id and side.first_turn and _empty_back_zone(game, side) is not None:
        cands = [c for c in side.deck if c.cardType == 'Holomem' and c.level == 0 and c.has_name(FUWAWA)]
        if cands:
            effects.frame['phase'] = 'fuwawa'
            effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
            return
        _mococo_034_step2(effects, game)
        return
    effects.finish(game)


def _mococo_034_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.deck if c.id == action['card_id'])
        _deploy_from_deck(effects, game, side, card)
    if effects.frame.get('phase') == 'fuwawa':
        _mococo_034_step2(effects, game)
        return
    side.shuffle_deck()
    effects.finish(game)


register_effect(
    'hBP08-034.collab',
    'collab',
    ('search',),
    resolve=_mococo_034_resolve,
    choose=_mococo_034_choose,
)


# hBP08-037 Mococo 1st Bloom (if Fuwawa on stage: 20 special dmg to opp Center or Collab)
def _mococo_037_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if any(m.has_name(FUWAWA) for m in members(side).values()):
        targets = [z for z in ('Center', 'Collab') if game.passive_player.zones.get(z) is not None]
        if targets:
            effects.ask(game, 'swap', options('zone', targets))
            return
    effects.finish(game)


def _mococo_037_bloom_choose(effects: Effects, game, action: dict) -> None:
    effects.deal_effect_damage(game, game.passive_player, action['zone'], 20)
    effects.finish(game)


register_effect(
    'hBP08-037.bloom',
    'bloom',
    ('bench_damage',),
    resolve=_mococo_037_bloom_resolve,
    choose=_mococo_037_bloom_choose,
)


# hBP08-037 Mococo 1st Art 1 (if 2+ Blue Cheer on this holomem: top Cheer -> 1 Fuwawa)
def _mococo_037_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    src = effects.frame['attack']['source']
    host = side.zones.get(src)
    if host and len(_host_cheers_of_color(side, host, 'Blue')) >= 2 and side.cheer_deck:
        fuwawas = [z for z, m in members(side).items() if m.has_name(FUWAWA)]
        if fuwawas:
            effects.offer_top_cheer(game, fuwawas)
            return
    effects.finish(game)


def _mococo_037_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hBP08-037.art.1',
    'art',
    ('cheer_from_deck',),
    resolve=_mococo_037_art_resolve,
    choose=_mococo_037_art_choose,
)


# hBP08-039 Mococo 2nd Bloom (if 6+ Blue Cheer on stage: unrest 1 rested Fuwawa)
def _mococo_039_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if _count_stage_cheers_of_color(side, 'Blue') >= 6:
        rested_f = [z for z, m in members(side).items() if m.has_name(FUWAWA) and m.rested]
        if rested_f:
            effects.ask(game, 'green_target', options('zone', rested_f))
            return
    effects.finish(game)


def _mococo_039_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    host = side.zones.get(action['zone'])
    if host is not None:
        host.unrest()
        game._event('member_unrested', player_id=side.player_id, zone=action['zone'], card_number=host.number)
    effects.finish(game)


register_effect(
    'hBP08-039.bloom',
    'bloom',
    ('baton_mod',),
    resolve=_mococo_039_bloom_resolve,
    choose=_mococo_039_bloom_choose,
)


# hBP08-039 Mococo 2nd Art 1 (+20 per Blue Cheer on self, then move any # Blue Cheer to 1 Fuwawa)
def _mococo_039_art_prompt(effects: Effects, game) -> None:
    side = game.active_player
    src = effects.frame['attack']['source']
    host = side.zones.get(src)
    if host is None:
        effects.finish(game)
        return
    blue_cheers = _host_cheers_of_color(side, host, 'Blue')
    locked_target = effects.frame.get('locked_target')
    if locked_target:
        targets = [locked_target] if side.zones.get(locked_target) is not None else []
    else:
        targets = [z for z, m in members(side).items() if z != src and m.has_name(FUWAWA)]
    if blue_cheers and targets:
        moves = [dict(source=src, cheer_id=c.id, zone=t) for c in blue_cheers for t in targets] + [{'card_id': None}]
        effects.ask(game, 'reattach', moves)
        return
    effects.finish(game)


def _mococo_039_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    src = effects.frame['attack']['source']
    host = side.zones.get(src)
    if host is not None:
        blue_cnt = len(_host_cheers_of_color(side, host, 'Blue'))
        effects.frame['extra_damage'] = effects.frame.get('extra_damage', 0) + 20 * blue_cnt
    _mococo_039_art_prompt(effects, game)


def _mococo_039_art_choose(effects: Effects, game, action: dict) -> None:
    if action.get('card_id') is None and not action.get('zone'):
        effects.finish(game)
        return
    side = game.active_player
    host = side.zones[action['source']]
    cheer = next(c for c in host.attached if c.id == action['cheer_id'])
    effects.send(game, host.attached, cheer, action['zone'])
    effects.frame['locked_target'] = action['zone']
    _mococo_039_art_prompt(effects, game)


register_effect(
    'hBP08-039.art.1',
    'art',
    ('dmg_buff', 'cheer_move'),
    resolve=_mococo_039_art_resolve,
    choose=_mococo_039_art_choose,
)


# hBP08-055 Fuwawa Debut (Collab: archive Cheer -> #Advent; Art: if Red Cheer on self -> draw 1)
def _fuwawa_055_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cheers = cheers_in_archive(side)
    zones = [z for z, m in members(side).items() if m.has_tag(TAG_ADVENT)]
    if cheers and zones:
        choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in cheers for z in zones]
        effects.ask(game, 'recover_cheer', choices)
        return
    effects.finish(game)


def _fuwawa_055_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.archive if c.id == action['card_id'])
    effects.send(game, side.archive, card, action['zone'])
    effects.finish(game)


register_effect(
    'hBP08-055.collab',
    'collab',
    ('cheer_from_archive',),
    resolve=_fuwawa_055_collab_resolve,
    choose=_fuwawa_055_collab_choose,
)


def _fuwawa_055_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get(effects.frame['attack']['source'])
    if host and _host_cheers_of_color(side, host, 'Red'):
        effects.draw(game, 1)
    effects.finish(game)


register_effect('hBP08-055.art.1', 'art', ('draw',), resolve=_fuwawa_055_art_resolve)


# hBP08-057 Fuwawa 1st (Collab: move any # stage Cheers to 1 Mococo; then if 8+ Cheers on stage, self +40 Arts; Art: +20 if Red Cheer)
def _fuwawa_057_collab_finish(effects: Effects, game) -> None:
    side = game.active_player
    total_cheers = len(cheer_on_stage(side))
    if total_cheers >= 8 and side.zones.get('Collab') is not None:
        _add_zone_bonus(effects, game, side, 'Collab', 40)
    effects.finish(game)


def _fuwawa_057_collab_prompt(effects: Effects, game) -> None:
    side = game.active_player
    locked_target = effects.frame.get('locked_target')
    moved_ids = effects.frame.setdefault('moved_ids', set())
    targets = [locked_target] if (locked_target and side.zones.get(locked_target)) else [
        z for z, m in members(side).items() if m.has_name(MOCOCO)
    ]
    moves = [
        dict(source=z, cheer_id=c.id, zone=t)
        for z, c in cheer_on_stage(side)
        if c.id not in moved_ids
        for t in targets
        if t != z
    ]
    if moves:
        effects.ask(game, 'reattach', moves + [{'card_id': None}])
        return
    _fuwawa_057_collab_finish(effects, game)


def _fuwawa_057_collab_choose(effects: Effects, game, action: dict) -> None:
    if action.get('card_id') is None and not action.get('zone'):
        _fuwawa_057_collab_finish(effects, game)
        return
    side = game.active_player
    host = side.zones[action['source']]
    cheer = next(c for c in host.attached if c.id == action['cheer_id'])
    effects.send(game, host.attached, cheer, action['zone'])
    effects.frame['locked_target'] = action['zone']
    effects.frame.setdefault('moved_ids', set()).add(cheer.id)
    _fuwawa_057_collab_prompt(effects, game)


register_effect(
    'hBP08-057.collab',
    'collab',
    ('cheer_move', 'dmg_buff'),
    resolve=_fuwawa_057_collab_prompt,
    choose=_fuwawa_057_collab_choose,
)


def _fuwawa_057_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get(effects.frame['attack']['source'])
    if host and _host_cheers_of_color(side, host, 'Red'):
        effects.frame['extra_damage'] = effects.frame.get('extra_damage', 0) + 20
    effects.finish(game)


register_effect('hBP08-057.art.1', 'art', ('dmg_buff',), resolve=_fuwawa_057_art_resolve)


# hBP08-059 Fuwawa 2nd (Gift: passive targeting in Effects.extra_attack_targets; Art: +50 if Mococo used Art, move Red Cheer to 1 Mococo)
register_effect('hBP08-059.gift', 'gift', ('bench_damage',))


def _fuwawa_059_art_prompt(effects: Effects, game) -> None:
    side = game.active_player
    src = effects.frame['attack']['source']
    host = side.zones.get(src)
    if host is None:
        effects.finish(game)
        return
    red_cheers = _host_cheers_of_color(side, host, 'Red')
    locked_target = effects.frame.get('locked_target')
    if locked_target:
        targets = [locked_target] if side.zones.get(locked_target) is not None else []
    else:
        targets = [z for z, m in members(side).items() if z != src and m.has_name(MOCOCO)]
    if red_cheers and targets:
        moves = [dict(source=src, cheer_id=c.id, zone=t) for c in red_cheers for t in targets] + [{'card_id': None}]
        effects.ask(game, 'reattach', moves)
        return
    effects.finish(game)


def _fuwawa_059_art_resolve(effects: Effects, game) -> None:
    if MOCOCO in effects.art_used_names:
        effects.frame['extra_damage'] = effects.frame.get('extra_damage', 0) + 50
    _fuwawa_059_art_prompt(effects, game)


def _fuwawa_059_art_choose(effects: Effects, game, action: dict) -> None:
    if action.get('card_id') is None and not action.get('zone'):
        effects.finish(game)
        return
    side = game.active_player
    host = side.zones[action['source']]
    cheer = next(c for c in host.attached if c.id == action['cheer_id'])
    effects.send(game, host.attached, cheer, action['zone'])
    effects.frame['locked_target'] = action['zone']
    _fuwawa_059_art_prompt(effects, game)


register_effect(
    'hBP08-059.art.1',
    'art',
    ('dmg_buff', 'cheer_move'),
    resolve=_fuwawa_059_art_resolve,
    choose=_fuwawa_059_art_choose,
)


# hBP01-104 Normal PC (search deck for 1 Debut -> deploy to stage, shuffle)
def _normal_pc_can(effects: Effects, game, card) -> bool:
    side = game.active_player
    return bool(side.deck) and _empty_back_zone(game, side) is not None


def _normal_pc_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cands = [c for c in side.deck if c.cardType == 'Holomem' and c.level == 0]
    effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])


def _normal_pc_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.deck if c.id == action['card_id'])
        _deploy_from_deck(effects, game, side, card)
    side.shuffle_deck()
    effects.finish(game)


register_effect(
    'hBP01-104.ability.1',
    'support',
    ('search',),
    can_activate=_normal_pc_can,
    resolve=_normal_pc_resolve,
    choose=_normal_pc_choose,
)


# hBP05-074 Friendly PC (search deck for 1-2 unlimited-copy Debut -> stage; if 2 deployed, put 1 hand card to deck bottom)
def _friendly_pc_can(effects: Effects, game, card) -> bool:
    side = game.active_player
    return bool(side.deck) and _empty_back_zone(game, side) is not None


def _friendly_pc_cands(side) -> list:
    return [c for c in side.deck if c.cardType == 'Holomem' and c.level == 0 and getattr(c, 'copy_limit', 4) >= 50]


def _friendly_pc_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cands = _friendly_pc_cands(side)
    effects.frame['phase'] = 'pick1'
    effects.frame['deployed'] = 0
    effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])


def _friendly_pc_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    phase = effects.frame.get('phase')
    if phase in ('pick1', 'pick2'):
        if action.get('card_id') is not None:
            card = next(c for c in side.deck if c.id == action['card_id'])
            _deploy_from_deck(effects, game, side, card)
            effects.frame['deployed'] += 1
            if phase == 'pick1' and _empty_back_zone(game, side) is not None:
                cands = _friendly_pc_cands(side)
                if cands:
                    effects.frame['phase'] = 'pick2'
                    effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
                    return
        side.shuffle_deck()
        if effects.frame['deployed'] >= 2 and side.hand:
            effects.frame['phase'] = 'bottom_hand'
            effects.ask(game, 'replace_power', effects.card_options(side.hand))
            return
        effects.finish(game)
        return
    # bottom_hand
    card = next(c for c in side.hand if c.id == action['card_id'])
    side.hand.remove(card)
    card.flipDown()
    side.deck.append(card)
    game._event('hand_returned_to_deck_bottom', player_id=side.player_id, count=1)
    effects.finish(game)


register_effect(
    'hBP05-074.ability.1',
    'support',
    ('search',),
    can_activate=_friendly_pc_can,
    resolve=_friendly_pc_resolve,
    choose=_friendly_pc_choose,
)


# hBP08-092 Memories Donut Shop (LIMITED: search 1 Fuwawa + 1 Mococo; if Life < opp Life, 20 special dmg to 1 opp holomem)
def _donut_step3(effects: Effects, game) -> None:
    side = game.active_player
    opp = game.passive_player
    if len(side.life) < len(opp.life):
        opp_zones = list(members(opp))
        if opp_zones:
            effects.frame['phase'] = 'ping'
            effects.ask(game, 'swap', options('zone', opp_zones))
            return
    effects.finish(game)


def _donut_step2(effects: Effects, game) -> None:
    side = game.active_player
    cands = [c for c in side.deck if c.cardType == 'Holomem' and c.has_name(MOCOCO)]
    if cands:
        effects.frame['phase'] = 'mococo'
        effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
        return
    side.shuffle_deck()
    _donut_step3(effects, game)


def _donut_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cands = [c for c in side.deck if c.cardType == 'Holomem' and c.has_name(FUWAWA)]
    if cands:
        effects.frame['phase'] = 'fuwawa'
        effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
        return
    _donut_step2(effects, game)


def _donut_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    phase = effects.frame.get('phase')
    if phase == 'fuwawa':
        if action.get('card_id') is not None:
            card = next(c for c in side.deck if c.id == action['card_id'])
            side.take_into_hand(side.deck, card)
            effects.reveal(game, [card])
        _donut_step2(effects, game)
        return
    if phase == 'mococo':
        if action.get('card_id') is not None:
            card = next(c for c in side.deck if c.id == action['card_id'])
            side.take_into_hand(side.deck, card)
            effects.reveal(game, [card])
        side.shuffle_deck()
        _donut_step3(effects, game)
        return
    effects.deal_effect_damage(game, game.passive_player, action['zone'], 20)
    effects.finish(game)


register_effect(
    'hBP08-092.ability.1',
    'support',
    ('search', 'bench_damage'),
    resolve=_donut_resolve,
    choose=_donut_choose,
)


# hBP06-090 Bloom Stage (LIMITED: draw 2; if Life <= 4 and not first_turn, optional extra Bloom on a Debut->1st host)
def _bloom_stage_resolve(effects: Effects, game) -> None:
    side = game.active_player
    effects.draw(game, 2)
    if len(side.life) <= 4 and not side.first_turn:
        choices = []
        for z, host in members(side).items():
            if host.id not in effects.debut_to_1st_this_turn or host.level != 1:
                continue
            for new in side.hand:
                if new.cardType == 'Holomem' and new.level in (1, 2):
                    code = new.can_bloom(host)
                    if code in (BloomCode.OK, BloomCode.Instant):
                        choices.append({'card_id': new.id, 'card_number': new.number, 'zone': z})
        if choices:
            effects.ask(game, 'bloom', choices + [{'card_id': None}])
            return
    effects.finish(game)


def _bloom_stage_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.hand if c.id == action['card_id'])
        zone = action['zone']
        old = side.zones[zone]
        side.bloom_member(card, zone)
        if old.id in effects.bonuses:
            effects.bonuses[card.id] = effects.bonuses.pop(old.id)
        if effects.chicken_venue_pending.get(side.player_id) == old.id:
            effects.chicken_venue_pending[side.player_id] = card.id
        game._event('member_bloomed', player_id=side.player_id, zone=zone,
                    previous_card=old.number, card_number=card.number, damage=card.damage)
        effects.on_bloom(game, zone, card, old)
    effects.finish(game)


register_effect(
    'hBP06-090.ability.1',
    'support',
    ('draw',),
    resolve=_bloom_stage_resolve,
    choose=_bloom_stage_choose,
)


# ---------------------------------------------------------------------------
# IRyS Oshi & Holomem & Support Effects
# ---------------------------------------------------------------------------

# hBP08-001 IRyS Oshi Skill (2 HP, 1/turn: choose 1 own holomem -> +20 Arts, or +50 if Purple Cheer attached)
def _irys_oshi_resolve(effects: Effects, game) -> None:
    side = game.active_player
    zones = list(members(side))
    if zones:
        effects.ask(game, 'green_target', options('zone', zones))
        return
    effects.finish(game)


def _irys_oshi_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    host = side.zones.get(action['zone'])
    if host is not None:
        amt = 50 if _host_cheers_of_color(side, host, 'Purple') else 20
        _add_zone_bonus(effects, game, side, action['zone'], amt)
    effects.finish(game)


register_effect(
    'hBP08-001.oshi',
    'oshi_skill',
    ('dmg_buff', 'holopower'),
    resolve=_irys_oshi_resolve,
    choose=_irys_oshi_choose,
)


# hBP08-001 IRyS SP Oshi Skill (2 HP, 1/game: draw 1 per Cheer on all IRyS, then deck->HP per Purple Cheer on all IRyS)
def _irys_sp_resolve(effects: Effects, game) -> None:
    side = game.active_player
    total_cheers = 0
    purple_cheers = 0
    for host in members(side).values():
        if host.has_name(IRYS):
            for c in host.attached:
                if c.cardType == 'Cheer':
                    total_cheers += 1
                    if c.cheer_color == 'Purple':
                        purple_cheers += 1
    if total_cheers:
        effects.draw(game, total_cheers)
    if purple_cheers:
        _top_deck_to_holopower(game, side, purple_cheers)
    effects.finish(game)


register_effect(
    'hBP08-001.sp_oshi',
    'sp_oshi_skill',
    ('draw', 'holopower'),
    resolve=_irys_sp_resolve,
)


# hBP08-008 IRyS Debut Collab (2nd player first turn: #Promise +30 Arts; if Purple Cheer on stage, draw 1)
def _irys_008_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.player_id == game.second_player_id and side.first_turn:
        zones = [z for z, m in members(side).items() if m.has_tag(TAG_PROMISE)]
        if zones:
            effects.ask(game, 'green_target', options('zone', zones))
            return
        if _count_stage_cheers_of_color(side, 'Purple') > 0:
            effects.draw(game, 1)
    effects.finish(game)


def _irys_008_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    _add_zone_bonus(effects, game, side, action['zone'], 30)
    if _count_stage_cheers_of_color(side, 'Purple') > 0:
        effects.draw(game, 1)
    effects.finish(game)


register_effect(
    'hBP08-008.collab',
    'collab',
    ('dmg_buff', 'draw'),
    resolve=_irys_008_resolve,
    choose=_irys_008_choose,
)


# hBP08-009 IRyS Debut Collab (look Holo Power, add 1 Support to hand, shuffle HP; if added, top deck -> HP)
def _irys_009_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.holopower:
        supports = [c for c in side.holopower if c.cardType == 'Support']
        if supports:
            effects.ask(game, 'look_power', effects.card_options(supports) + [{'card_id': None}])
            return
        side.rng.shuffle(side.holopower)
    effects.finish(game)


def _irys_009_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    took = False
    if action.get('card_id') is not None:
        card = next(c for c in side.holopower if c.id == action['card_id'])
        side.take_into_hand(side.holopower, card)
        effects.reveal(game, [card])
        took = True
    side.rng.shuffle(side.holopower)
    if took:
        _top_deck_to_holopower(game, side, 1)
    effects.finish(game)


register_effect(
    'hBP08-009.collab',
    'collab',
    ('holopower', 'search'),
    resolve=_irys_009_resolve,
    choose=_irys_009_choose,
)


# hBP01-030 IRyS 1st Bloom (this turn, #Promise Center & Collab get +30 Arts)
# Rules 10.10.2 & 10.10.3: Applies to holomem already on Stage (including stage-to-stage moves into
# Center/Collab like Collab or Baton Pass), while excluding holomem newly deployed from Hand/Deck later.
def _irys_030_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    eligible_ids = {c.id for c in side.zones.values() if c is not None}
    effects.zone_bonuses.append({
        'player_id': side.player_id,
        'zones': ('Center', 'Collab'),
        'tag': TAG_PROMISE,
        'amount': 30,
        'eligible_ids': eligible_ids,
    })
    src_card = side.zones.get(effects.frame.get('zone', ''))
    game._event(
        'arts_bonus',
        player_id=side.player_id,
        card_number=src_card.number if src_card is not None else 'hBP01-030',
        amount=30,
        target_desc='#Promise Center/Collab',
        source_eid='hBP01-030.bloom',
    )
    effects.finish(game)


register_effect('hBP01-030.bloom', 'bloom', ('dmg_buff',), resolve=_irys_030_bloom_resolve)


# hBP08-010 IRyS 1st Bloom (search deck for Bloom&Gloom or GuyRyS)
def _irys_010_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cands = [c for c in side.deck if c.has_name('Bloom＆Gloom') or c.has_name('GuyRyS')]
    effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])


register_effect(
    'hBP08-010.bloom',
    'bloom',
    ('search',),
    resolve=_irys_010_bloom_resolve,
    choose=_simple_search_to_hand_choose,
)


# hBP08-011 IRyS 1st (Collab: if White Cheer -> draw 1; Art: if Purple Cheer -> draw 1)
def _irys_011_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get('Collab')
    if host and _host_cheers_of_color(side, host, 'White'):
        effects.draw(game, 1)
    effects.finish(game)


def _irys_011_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get(effects.frame['attack']['source'])
    if host and _host_cheers_of_color(side, host, 'Purple'):
        effects.draw(game, 1)
    effects.finish(game)


register_effect('hBP08-011.collab', 'collab', ('draw',), resolve=_irys_011_collab_resolve)
register_effect('hBP08-011.art.1', 'art', ('draw',), resolve=_irys_011_art_resolve)


# hBP08-012 IRyS 1st (Bloom: optional return 1 stage Cheer to bottom of Cheer deck -> top Cheer to IRyS; Art: if Purple -> 20 to opp Center)
def _irys_012_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    st_cheers = cheer_on_stage(side)
    irys_zones = [z for z, m in members(side).items() if m.has_name(IRYS)]
    if st_cheers and irys_zones:
        effects.frame['phase'] = 'return_cheer'
        choices = [dict(source=z, cheer_id=c.id) for z, c in st_cheers] + [{'card_id': None}]
        effects.ask(game, 'reattach', choices)
        return
    effects.finish(game)


def _irys_012_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'return_cheer':
        if action.get('card_id') is None and not action.get('source'):
            effects.finish(game)
            return
        host = side.zones[action['source']]
        cheer = next(c for c in host.attached if c.id == action['cheer_id'])
        host.attached.remove(cheer)
        cheer.flipDown()
        cheer.attachedTo = cheer.id
        side.cheer_deck.append(cheer)
        game._event('cheer_returned_to_deck', player_id=side.player_id, source=action['source'], card_number=cheer.number)
        irys_zones = [z for z, m in members(side).items() if m.has_name(IRYS)]
        if side.cheer_deck and irys_zones:
            effects.frame['phase'] = 'send_top'
            effects.offer_top_cheer(game, irys_zones)
            return
        effects.finish(game)
        return
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


def _irys_012_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get(effects.frame['attack']['source'])
    if host and _host_cheers_of_color(side, host, 'Purple') and game.passive_player.zones.get('Center') is not None:
        effects.deal_effect_damage(game, game.passive_player, 'Center', 20)
    effects.finish(game)


register_effect(
    'hBP08-012.bloom',
    'bloom',
    ('cheer_from_deck', 'cheer_move'),
    resolve=_irys_012_bloom_resolve,
    choose=_irys_012_bloom_choose,
)
register_effect('hBP08-012.art.1', 'art', ('bench_damage',), resolve=_irys_012_art_resolve)


# hBP08-014 IRyS 2nd (Bloom: 30 to opp Center; if Purple on self, 30 to opp Collab; Art: all own stage +20 per Purple on self)
def _irys_014_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get(effects.frame.get('zone'))
    if game.passive_player.zones.get('Center') is not None:
        effects.deal_effect_damage(game, game.passive_player, 'Center', 30)
    if host and _host_cheers_of_color(side, host, 'Purple') and game.passive_player.zones.get('Collab') is not None:
        effects.deal_effect_damage(game, game.passive_player, 'Collab', 30)
    effects.finish(game)


def _irys_014_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get(effects.frame['attack']['source'])
    if host is not None:
        p_cnt = len(_host_cheers_of_color(side, host, 'Purple'))
        if p_cnt > 0:
            bonus = 20 * p_cnt
            for z in members(side):
                _add_zone_bonus(effects, game, side, z, bonus)
    effects.finish(game)


register_effect('hBP08-014.bloom', 'bloom', ('bench_damage',), resolve=_irys_014_bloom_resolve)
register_effect('hBP08-014.art.1', 'art', ('dmg_buff',), resolve=_irys_014_art_resolve)


# hBP10-018 IRyS 2nd (Collab: if Oshi IRyS -> deck 2 to HP, look HP add 2 to hand, shuffle HP; Art: attach up to 2 Mascot/Fan from Archive to IRyS)
def _irys_10_collab_prompt(effects: Effects, game) -> None:
    side = game.active_player
    left = effects.frame.get('picks_left', 0)
    if left > 0 and side.holopower:
        effects.ask(game, 'look_power', effects.card_options(side.holopower))
        return
    side.rng.shuffle(side.holopower)
    effects.finish(game)


def _irys_10_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.oshi.has_name(IRYS):
        _top_deck_to_holopower(game, side, 2)
        effects.frame['picks_left'] = min(2, len(side.holopower))
        _irys_10_collab_prompt(effects, game)
        return
    effects.finish(game)


def _irys_10_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.holopower if c.id == action['card_id'])
    side.take_into_hand(side.holopower, card)
    # hBP10-018 text does NOT say 公開 ("reveal"): picked Holo Power cards stay hidden from opponent.
    game._event('holopower_to_hand', player_id=side.player_id, count=1)
    effects.frame['picks_left'] -= 1
    _irys_10_collab_prompt(effects, game)


def _irys_10_art_prompt(effects: Effects, game) -> None:
    side = game.active_player
    left = effects.frame.get('attach_left', 0)
    if left <= 0:
        effects.finish(game)
        return
    irys_hosts = [(z, m) for z, m in members(side).items() if m.has_name(IRYS)]
    arch_mf = [c for c in side.archive if c.cardType == 'Support' and getattr(c, 'supportType', '') in ('Mascot', 'Fan')]
    choices = []
    for c in arch_mf:
        for z, host in irys_hosts:
            if effects.can_attach_support(c, host):
                choices.append(dict(card_id=c.id, card_number=c.number, zone=z))
    if choices:
        effects.ask(game, 'recover_cheer', choices + [{'card_id': None}])
        return
    effects.finish(game)


def _irys_10_art_resolve(effects: Effects, game) -> None:
    effects.frame['attach_left'] = 2
    _irys_10_art_prompt(effects, game)


def _irys_10_art_choose(effects: Effects, game, action: dict) -> None:
    if action.get('card_id') is None:
        effects.finish(game)
        return
    side = game.active_player
    card = next(c for c in side.archive if c.id == action['card_id'])
    side.archive.remove(card)
    card.flipUp()
    side.zones[action['zone']].attach(card)
    game._event('support_attached', player_id=side.player_id, zone=action['zone'],
                card_number=card.number, support_type=getattr(card, 'supportType', 'Support'))
    effects.sync_stage_hp(game, check_downs=False)
    effects.frame['attach_left'] -= 1
    _irys_10_art_prompt(effects, game)


register_effect(
    'hBP10-018.collab',
    'collab',
    ('holopower', 'draw'),
    resolve=_irys_10_collab_resolve,
    choose=_irys_10_collab_choose,
)
register_effect(
    'hBP10-018.art.1',
    'art',
    ('archive_recover', 'attach_tool'),
    resolve=_irys_10_art_resolve,
    choose=_irys_10_art_choose,
)


# hBP01-092 Ouro Kronii Debut Art 1 (move 1 Cheer on self -> another #Promise holomem)
def _kronii_092_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    src = effects.frame['attack']['source']
    host = side.zones.get(src)
    cheers = [c for c in host.attached if c.cardType == 'Cheer'] if host else []
    targets = [z for z, m in members(side).items() if z != src and m.has_tag(TAG_PROMISE)]
    if cheers and targets:
        moves = [dict(source=src, cheer_id=c.id, zone=t) for c in cheers for t in targets] + [{'card_id': None}]
        effects.ask(game, 'reattach', moves)
        return
    effects.finish(game)


def _kronii_092_art_choose(effects: Effects, game, action: dict) -> None:
    if action.get('card_id') is None and not action.get('zone'):
        effects.finish(game)
        return
    side = game.active_player
    host = side.zones[action['source']]
    cheer = next(c for c in host.attached if c.id == action['cheer_id'])
    effects.send(game, host.attached, cheer, action['zone'])
    effects.finish(game)


register_effect(
    'hBP01-092.art.1',
    'art',
    ('cheer_move',),
    resolve=_kronii_092_art_resolve,
    choose=_kronii_092_art_choose,
)


# hBP01-094 Ouro Kronii 1st Bloom (choose 1 #Promise -> attach 1 Cheer of its color from Cheer deck to any #Promise, shuffle)
def _kronii_094_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    p_zones = [z for z, m in members(side).items() if m.has_tag(TAG_PROMISE)]
    if p_zones and side.cheer_deck:
        effects.frame['phase'] = 'pick_color_source'
        effects.ask(game, 'green_target', options('zone', p_zones))
        return
    effects.finish(game)


def _kronii_094_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'pick_color_source':
        chosen_host = side.zones.get(action['zone'])
        host_cols = set(chosen_host.color) if chosen_host else set()
        matching = [c for c in side.cheer_deck if c.cheer_color in host_cols]
        p_zones = [z for z, m in members(side).items() if m.has_tag(TAG_PROMISE)]
        if matching and p_zones:
            seen_cols = set()
            reps = []
            for c in matching:
                if c.cheer_color not in seen_cols:
                    seen_cols.add(c.cheer_color)
                    reps.append(c)
            choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in reps for z in p_zones]
            effects.frame['phase'] = 'attach_cheer'
            effects.ask(game, 'recover_cheer', choices)
            return
        side.shuffle_cheer_deck()
        effects.finish(game)
        return
    card = next(c for c in side.cheer_deck if c.id == action['card_id'])
    effects.send(game, side.cheer_deck, card, action['zone'])
    side.shuffle_cheer_deck()
    effects.finish(game)


register_effect(
    'hBP01-094.bloom',
    'bloom',
    ('cheer_from_deck',),
    resolve=_kronii_094_bloom_resolve,
    choose=_kronii_094_bloom_choose,
)


# hBP07-055 Ouro Kronii 2nd Bloom (choose 1 #Promise -> +50 Arts this turn)
def _kronii_055_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    p_zones = [z for z, m in members(side).items() if m.has_tag(TAG_PROMISE)]
    if p_zones:
        effects.ask(game, 'green_target', options('zone', p_zones))
        return
    effects.finish(game)


def _kronii_055_bloom_choose(effects: Effects, game, action: dict) -> None:
    _add_zone_bonus(effects, game, game.active_player, action['zone'], 50)
    effects.finish(game)


register_effect(
    'hBP07-055.bloom',
    'bloom',
    ('dmg_buff',),
    resolve=_kronii_055_bloom_resolve,
    choose=_kronii_055_bloom_choose,
)


# hBP07-097 Ruler of Time -Promise- (LIMITED, all #Promise: search up to 2 #Promise; if Life < opp Life, +20 Arts to 1 own holomem)
def _promise_event_can(effects: Effects, game, card) -> bool:
    return _all_stage_have_tag(game.active_player, TAG_PROMISE)


def _promise_event_step3(effects: Effects, game) -> None:
    side = game.active_player
    if len(side.life) < len(game.passive_player.life):
        zones = list(members(side))
        if zones:
            effects.frame['phase'] = 'buff'
            effects.ask(game, 'green_target', options('zone', zones))
            return
    effects.finish(game)


def _promise_event_search_prompt(effects: Effects, game) -> None:
    side = game.active_player
    if effects.frame['picks_left'] > 0:
        cands = [c for c in side.deck if c.cardType == 'Holomem' and c.has_tag(TAG_PROMISE)]
        if cands:
            effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
            return
    side.shuffle_deck()
    _promise_event_step3(effects, game)


def _promise_event_resolve(effects: Effects, game) -> None:
    effects.frame['phase'] = 'search'
    effects.frame['picks_left'] = 2
    _promise_event_search_prompt(effects, game)


def _promise_event_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'search':
        if action.get('card_id') is not None:
            card = next(c for c in side.deck if c.id == action['card_id'])
            side.take_into_hand(side.deck, card)
            effects.reveal(game, [card])
            effects.frame['picks_left'] -= 1
            _promise_event_search_prompt(effects, game)
            return
        side.shuffle_deck()
        _promise_event_step3(effects, game)
        return
    _add_zone_bonus(effects, game, side, action['zone'], 20)
    effects.finish(game)


register_effect(
    'hBP07-097.ability.1',
    'support',
    ('search', 'dmg_buff'),
    can_activate=_promise_event_can,
    resolve=_promise_event_resolve,
    choose=_promise_event_choose,
)


# hBP07-091 Live Staff (Cost: archive 1 stage Cheer -> attach 1 Fan from Archive to holomem; if attached, return 1 Holomem from Archive to hand)
def _live_staff_build_actions(effects: Effects, game, card) -> list[dict]:
    side = game.active_player
    return [
        {'type': 'play_support', 'card_id': card.id, 'source': zone, 'cheer_id': cheer.id}
        for zone, cheer in cheer_on_stage(side)
    ]


def _live_staff_resolve(effects: Effects, game) -> None:
    side = game.active_player
    fans = [c for c in side.archive if c.cardType == 'Support' and getattr(c, 'supportType', '') == 'Fan']
    choices = []
    for f in fans:
        for z, host in members(side).items():
            if not effects.can_attach_support(f, host):
                continue
            spec = None
            if f.effect_ids:
                from engine.effect_registry import EFFECT_REGISTRY
                spec = EFFECT_REGISTRY.get(f.effect_ids[0])
            if spec and spec.can_stay_attached and not spec.can_stay_attached(game, side, z, host, f):
                continue
            choices.append(dict(card_id=f.id, card_number=f.number, zone=z))
    if choices:
        effects.frame['phase'] = 'attach_fan'
        effects.ask(game, 'recover_cheer', choices)
        return
    effects.finish(game)


def _live_staff_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'attach_fan':
        card = next(c for c in side.archive if c.id == action['card_id'])
        side.archive.remove(card)
        card.flipUp()
        side.zones[action['zone']].attach(card)
        game._event('support_attached', player_id=side.player_id, zone=action['zone'],
                    card_number=card.number, support_type='Fan')
        effects.sync_stage_hp(game, check_downs=False)
        holos = [c for c in side.archive if c.cardType == 'Holomem']
        if holos:
            effects.frame['phase'] = 'return_holo'
            effects.ask(game, 'paint', effects.card_options(holos))
            return
        effects.finish(game)
        return
    card = next(c for c in side.archive if c.id == action['card_id'])
    side.take_into_hand(side.archive, card)
    effects.reveal(game, [card])
    effects.finish(game)


register_effect(
    'hBP07-091.ability.1',
    'support',
    ('archive_recover', 'attach_tool'),
    build_actions=_live_staff_build_actions,
    resolve=_live_staff_resolve,
    choose=_live_staff_choose,
)


# hBP08-105 Bloom&Gloom (Mascot: +20 HP; if on IRyS with White+Purple Cheer -> +20 Arts)
def _bloom_gloom_hp(game, zone: str, host, att) -> int:
    return 20


def _bloom_gloom_art_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, att) -> int:
    host = attacker_side.zones.get(source_zone)
    if host and host.has_name(IRYS):
        if _host_cheers_of_color(attacker_side, host, 'White') and _host_cheers_of_color(attacker_side, host, 'Purple'):
            return 20
    return 0


register_effect(
    'hBP08-105.ability.1',
    'attach_support',
    ('hp_buff', 'dmg_buff', 'attach_tool'),
    hp_mod=_bloom_gloom_hp,
    art_damage_mod=_bloom_gloom_art_mod,
)


# hBP08-106 GuyRyS (Fan: IRyS only, stackable; on opponent's turn when Downed, move 1 Cheer per GuyRyS to another own holomem)
def _guyrys_stay(game, side, zone: str, host, att) -> bool:
    return host is not None and host.has_name(IRYS)


def _guyrys_prompt(effects: Effects, game) -> None:
    if 'down_zone' not in effects.frame:
        effects.finish(game)
        return
    owner_side = game.players[effects.frame['owner_id']]
    zone = effects.frame['down_zone']
    host = owner_side.zones.get(zone)
    left = effects.frame.get('moves_left', 0)
    if host is None or left <= 0:
        effects.finish(game)
        return
    cheers = [c for c in host.attached if c.cardType == 'Cheer']
    targets = [z for z in members(owner_side) if z != zone]
    if cheers and targets:
        moves = [dict(source=zone, cheer_id=c.id, zone=t) for c in cheers for t in targets]
        effects.ask(game, 'reattach', moves, player_id=owner_side.player_id)
        return
    effects.finish(game)


def _guyrys_on_down(effects: Effects, game, owner_side, zone: str, host) -> None:
    if effects.frame:
        return
    if owner_side is game.active_player:
        return
    guyrys_cnt = sum(1 for a in host.attached if a.number == 'hBP08-106')
    cheers = [c for c in host.attached if c.cardType == 'Cheer']
    targets = [z for z in members(owner_side) if z != zone]
    if guyrys_cnt > 0 and cheers and targets:
        effects.begin(
            game,
            'hBP08-106.ability.1',
            owner_id=owner_side.player_id,
            down_zone=zone,
            moves_left=guyrys_cnt,
        )


def _guyrys_choose(effects: Effects, game, action: dict) -> None:
    owner_side = game.players[effects.frame['owner_id']]
    host = owner_side.zones[action['source']]
    cheer = next(c for c in host.attached if c.id == action['cheer_id'])
    host.attached.remove(cheer)
    cheer.flipUp()
    owner_side.zones[action['zone']].attach(cheer)
    game._event('effect_cheer', player_id=owner_side.player_id, card_number=cheer.number, zone=action['zone'])
    effects.frame['moves_left'] -= 1
    _guyrys_prompt(effects, game)


register_effect(
    'hBP08-106.ability.1',
    'attach_support',
    ('cheer_move', 'attach_tool'),
    can_stay_attached=_guyrys_stay,
    on_down=_guyrys_on_down,
    resolve=_guyrys_prompt,
    choose=_guyrys_choose,
)

# Register Batch-2 expansion handlers (Lamy, Raden, Vivi, Mio)
import engine.expansion_effects_batch2  # noqa: E402, F401
