"""Modular hOCG expansion card effect handlers — Batch 2 (Lamy, Raden, Vivi, Mio).

Registers all cards introduced for Yukihana Lamy (hBP09-007), Juufuutei Raden (hBP10-004),
Kikirara Vivi (hBP09-006), and Ookami Mio (hBP07-003) using only existing HolobotNet-v2
ACTION_KINDS so network tensor shapes remain 100% unchanged.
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
from engine.expansion_effects import (
    _add_zone_bonus,
    _all_stage_have_tag,
    _deploy_from_deck,
    _empty_back_zone,
    _simple_search_to_hand_choose,
    _top_deck_to_holopower,
)

# Canonical Japanese names & tags
LAMY = '雪花ラミィ'
SUBARU = '大空スバル'
NOEL = '白銀ノエル'
RADEN = '儒烏風亭らでん'
VIVI = '綺々羅々ヴィヴィ'
MIO = '大神ミオ'
MAKEUP = 'メイクアップ'
KANPAI = '君に乾杯'
STELLA = 'ステラ'
ART_MUSEUM = '儒烏風亭らでんの美術館巡り'

TAG_SAKE_LAMY = '#ラミィのお酒'
TAG_ALCOHOL = '#お酒'
TAG_REGLOSS = '#ReGLOSS'
TAG_CULTURE = '#文化'
TAG_FLOW_GLOW = '#FLOW GLOW'
TAG_GAMERS = '#ゲーマーズ'
TAG_JP = '#JP'
TAG_ADVENT = '#Advent'


def _opp_draw(game, count: int) -> int:
    opp = game.passive_player
    before = len(opp.hand)
    opp.draw_card(count)
    drawn = len(opp.hand) - before
    if drawn:
        game._event('effect_draw', player_id=opp.player_id, count=drawn)
    return drawn


def _archive_support_tag_count(side, tag: str) -> int:
    return sum(1 for c in side.archive if c.cardType == 'Support' and c.has_tag(tag))


def _start_look_take_top(effects: Effects, game, look_n: int, take_n: int, post_hook: str | None = None) -> None:
    """Look top `look_n` of deck, mandatorily take `min(take_n, k)` into hand, return rest to TOP in chosen order."""
    side = game.active_player
    k = min(look_n, len(side.deck))
    if k == 0:
        _finish_look_take_top(effects, game, post_hook)
        return
    look_ids = [c.id for c in side.deck[:k]]
    effects.frame['ltt_rem_ids'] = list(look_ids)
    effects.frame['ltt_picks_left'] = min(take_n, k)
    effects.frame['ltt_post'] = post_hook
    _prompt_look_take_top(effects, game)


def _prompt_look_take_top(effects: Effects, game) -> None:
    side = game.active_player
    rem_ids = effects.frame['ltt_rem_ids']
    picks_left = effects.frame['ltt_picks_left']
    if picks_left > 0 and rem_ids:
        rem_cards = [c for c in side.deck[:len(rem_ids)] if c.id in rem_ids]
        effects.frame['phase'] = 'ltt_pick'
        effects.ask(game, 'paint', effects.card_options(rem_cards))
        return
    if len(rem_ids) >= 2:
        rem_cards = [c for c in side.deck[:len(rem_ids)] if c.id in rem_ids]
        effects.frame['phase'] = 'ltt_order'
        effects.frame.update(look_ids=list(rem_ids), eligible=[], max_take=0)
        effects.ask(
            game,
            'look_and_order',
            [dict(looked=effects.card_options(rem_cards), eligible=[], max_take=0)],
        )
        return
    _finish_look_take_top(effects, game, effects.frame.get('ltt_post'))


def _choose_look_take_top(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'ltt_pick':
        cid = action['card_id']
        card = next(c for c in side.deck if c.id == cid)
        side.take_into_hand(side.deck, card)
        game._event('deck_to_hand_hidden', player_id=side.player_id, count=1)
        effects.frame['ltt_rem_ids'].remove(cid)
        effects.frame['ltt_picks_left'] -= 1
        _prompt_look_take_top(effects, game)
        return
    # phase == 'ltt_order': place remaining cards back on TOP of deck in chosen order
    order_ids = action['bottom']
    by_id = {c.id: c for c in side.deck[:len(order_ids)]}
    del side.deck[:len(order_ids)]
    side.deck[:0] = [by_id[i] for i in order_ids]
    _finish_look_take_top(effects, game, effects.frame.get('ltt_post'))


def _finish_look_take_top(effects: Effects, game, post_hook: str | None) -> None:
    if post_hook == 'mio_sp_heal':
        side = game.active_player
        for zone, host in members(side).items():
            if host.damage > 0:
                healed = min(50, host.damage)
                host.damage -= healed
                game._event('hp_healed', player_id=side.player_id, zone=zone,
                            card_number=host.number, amount=healed, total_damage=host.damage)
    effects.finish(game)


def _start_look_bottom_filtered(effects: Effects, game, count: int, pred, max_take: int = 1) -> None:
    side = game.active_player
    looked = side.deck[:count]
    if not looked:
        effects.finish(game)
        return
    eligible = [c for c in looked if pred(c)]
    effects.frame.update(
        look_ids=[c.id for c in looked],
        eligible=[c.id for c in eligible],
        max_take=min(max_take, len(eligible)),
    )
    effects.ask(
        game,
        'look_and_order',
        [dict(looked=effects.card_options(looked), eligible=effects.frame['eligible'], max_take=effects.frame['max_take'])],
    )


def _choose_look_bottom(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    taken = side.resolve_look(effects.frame['look_ids'], action['take'], action['bottom'])
    effects.reveal(game, taken)
    effects.finish(game)


# ---------------------------------------------------------------------------
# Core rules & Cheer cards
# ---------------------------------------------------------------------------
for _core_eid in (
    'hY04-001.ability.1',
    'hY06-001.ability.1',
    'hBP04-043.extra.1',
    'hBP04-020.extra.1',
    'hSD10-007.extra.1',
    'hBP10-068.extra.1',
    'hBP02-024.extra.1',
    'hBP04-050.extra.1',
):
    register_effect(_core_eid, 'core', ())


# ===========================================================================
# DECK 3: YUKIHANA LAMY (Yellow, hBP09-007)
# ===========================================================================

# hBP09-007 Lamy Oshi Stage Skill (passive: <雪花ラミィ> Arts +20; if >=5 #ラミィのお酒 Supports in Archive, +50 instead)
def _lamy_oshi_stage_dmg_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, oshi) -> int:
    attacker = attacker_side.zones.get(source_zone)
    if attacker is not None and attacker.has_name(LAMY):
        return 50 if _archive_support_tag_count(attacker_side, TAG_SAKE_LAMY) >= 5 else 20
    return 0


register_effect(
    'hBP09-007.stage_skill',
    'stage_skill',
    ('dmg_buff',),
    art_damage_mod=_lamy_oshi_stage_dmg_mod,
)


# hBP09-007 Lamy Oshi Skill (HP -2, 1/turn: search 1-2 #ラミィのお酒 Supports to hand, shuffle)
def _lamy_oshi_prompt(effects: Effects, game) -> None:
    side = game.active_player
    if effects.frame['picks_left'] > 0:
        cands = [c for c in side.deck if c.cardType == 'Support' and c.has_tag(TAG_SAKE_LAMY)]
        if cands:
            effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
            return
    side.shuffle_deck()
    effects.finish(game)


def _lamy_oshi_resolve(effects: Effects, game) -> None:
    effects.frame['picks_left'] = 2
    _lamy_oshi_prompt(effects, game)


def _lamy_oshi_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.deck if c.id == action['card_id'])
        side.take_into_hand(side.deck, card)
        effects.reveal(game, [card])
        effects.frame['picks_left'] -= 1
        _lamy_oshi_prompt(effects, game)
        return
    side.shuffle_deck()
    effects.finish(game)


register_effect(
    'hBP09-007.oshi',
    'oshi_skill',
    ('search', 'holopower'),
    resolve=_lamy_oshi_resolve,
    choose=_lamy_oshi_choose,
)


# hBP04-043 Lamy Debut Art 1 (deal 10 special dmg to 1 opp holomem; Down does NOT reduce opp Life)
def _lamy_043_art_resolve(effects: Effects, game) -> None:
    opp_zones = list(members(game.passive_player))
    if opp_zones:
        effects.ask(game, 'swap', options('zone', opp_zones))
        return
    effects.finish(game)


def _lamy_043_art_choose(effects: Effects, game, action: dict) -> None:
    opp = game.passive_player
    target = opp.zones.get(action['zone'])
    if target is not None:
        was_down = target.damage >= target.hp + target.extra_hp
        effects.deal_effect_damage(game, opp, action['zone'], 10)
        if not was_down and target.damage >= target.hp + target.extra_hp:
            effects.no_life_down_ids.add((opp.player_id, target.id))
    effects.finish(game)


register_effect(
    'hBP04-043.art.1',
    'art',
    ('bench_damage',),
    resolve=_lamy_043_art_resolve,
    choose=_lamy_043_art_choose,
)


# hBP09-077 Lamy Debut Collab (roll 1 die: 6 -> +20 Arts this turn; 1 -> rest this holomem)
def _lamy_077_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    face = game.rng.randint(1, 6)
    game._event('die_roll', player_id=side.player_id, effect_id='hBP09-077.collab',
                rolled=face, result=face, declared=None)
    host = side.zones.get('Collab')
    if host is not None:
        if face == 6:
            _add_zone_bonus(effects, game, side, 'Collab', 20)
        elif face == 1:
            host.rest()
            game._event('member_rested', player_id=side.player_id, zone='Collab', card_number=host.number)
    effects.finish(game)


register_effect('hBP09-077.collab', 'collab', ('dice', 'dmg_buff'), resolve=_lamy_077_collab_resolve)


# hBP09-078 Lamy Debut Collab (2nd player T1: draw 3, archive 1 from hand; if not #ラミィのお酒, archive 1 more)
def _lamy_078_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.player_id == game.second_player_id and side.first_turn:
        effects.draw(game, 3)
        if side.hand:
            effects.frame['phase'] = 'disc1'
            effects.ask(game, 'replace_power', effects.card_options(side.hand))
            return
    effects.finish(game)


def _lamy_078_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.hand if c.id == action['card_id'])
    side.hand.remove(card)
    side.archive_cards([card])
    game._event('hand_archived', player_id=side.player_id, card_number=card.number)
    if effects.frame.get('phase') == 'disc1' and not card.has_tag(TAG_SAKE_LAMY) and side.hand:
        effects.frame['phase'] = 'disc2'
        effects.ask(game, 'replace_power', effects.card_options(side.hand))
        return
    effects.finish(game)


register_effect(
    'hBP09-078.collab',
    'collab',
    ('draw',),
    resolve=_lamy_078_collab_resolve,
    choose=_lamy_078_collab_choose,
)


# hBP09-079 Lamy 1st Bloom (look top 5, up to 1 #ラミィのお酒 Support to hand, rest bottom)
def _lamy_079_bloom_resolve(effects: Effects, game) -> None:
    _start_look_bottom_filtered(
        effects, game, 5,
        lambda c: c.cardType == 'Support' and c.has_tag(TAG_SAKE_LAMY),
        max_take=1,
    )


register_effect(
    'hBP09-079.bloom',
    'bloom',
    ('look_top',),
    resolve=_lamy_079_bloom_resolve,
    choose=_choose_look_bottom,
)


# hBP09-079 Lamy 1st Art 1 (if you have any holomem with a Support attached, draw 1)
def _lamy_079_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if any(any(a.cardType == 'Support' for a in m.attached) for m in members(side).values()):
        effects.draw(game, 1)
    effects.finish(game)


register_effect('hBP09-079.art.1', 'art', ('draw',), resolve=_lamy_079_art_resolve)


# hBP09-080 Lamy 1st Collab (attach 1 Cheer from Archive to an own #お酒 holomem)
def _lamy_080_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cheers = cheers_in_archive(side)
    zones = [z for z, m in members(side).items() if m.has_tag(TAG_ALCOHOL)]
    if cheers and zones:
        choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in cheers for z in zones]
        effects.ask(game, 'recover_cheer', choices)
        return
    effects.finish(game)


def _lamy_080_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.archive if c.id == action['card_id'])
    effects.send(game, side.archive, card, action['zone'])
    effects.finish(game)


register_effect(
    'hBP09-080.collab',
    'collab',
    ('cheer_from_archive',),
    resolve=_lamy_080_collab_resolve,
    choose=_lamy_080_collab_choose,
)


# hBP09-081 Lamy 1st Gift (cost +1 N if <=1 #ラミィのお酒 in Archive: handled in effective_art_cost)
register_effect('hBP09-081.gift', 'gift', ())


# hBP09-081 Lamy 1st Art 1 (may archive 2 Cheer from this holomem: 40 special dmg to 1 opp non-Debut)
def _lamy_081_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    host = side.zones.get(atk_zone)
    cheers = [c for c in host.attached if c.cardType == 'Cheer'] if host else []
    opp_non_debut = [z for z, m in members(game.passive_player).items() if getattr(m, 'level', 0) != 0]
    if len(cheers) >= 2 and opp_non_debut:
        effects.frame['phase'] = 'c1'
        effects.ask(game, 'paint', effects.card_options(cheers) + [{'card_id': None}])
        return
    effects.finish(game)


def _lamy_081_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    host = side.zones.get(atk_zone)
    phase = effects.frame.get('phase')
    if phase == 'c1':
        if action.get('card_id') is None or host is None:
            effects.finish(game)
            return
        c1 = next(c for c in host.attached if c.id == action['card_id'])
        host.attached.remove(c1)
        side.archive_cards([c1])
        game._event('cheer_archived', player_id=side.player_id, zone=atk_zone, card_number=c1.number)
        rem_cheers = [c for c in host.attached if c.cardType == 'Cheer']
        effects.frame['phase'] = 'c2'
        effects.ask(game, 'paint', effects.card_options(rem_cheers))
        return
    if phase == 'c2':
        c2 = next(c for c in host.attached if c.id == action['card_id'])
        host.attached.remove(c2)
        side.archive_cards([c2])
        game._event('cheer_archived', player_id=side.player_id, zone=atk_zone, card_number=c2.number)
        opp_non_debut = [z for z, m in members(game.passive_player).items() if getattr(m, 'level', 0) != 0]
        if opp_non_debut:
            effects.frame['phase'] = 'ping'
            effects.ask(game, 'swap', options('zone', opp_non_debut))
            return
        effects.finish(game)
        return
    effects.deal_effect_damage(game, game.passive_player, action['zone'], 40)
    effects.finish(game)


register_effect(
    'hBP09-081.art.1',
    'art',
    ('bench_damage',),
    resolve=_lamy_081_art_resolve,
    choose=_lamy_081_art_choose,
)


# hBP09-082 Lamy 2nd Bloom (if Archive has #ラミィのお酒 Support, top Cheer to an own <雪花ラミィ>)
def _lamy_082_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if _archive_support_tag_count(side, TAG_SAKE_LAMY) >= 1 and side.cheer_deck:
        lamys = [z for z, m in members(side).items() if m.has_name(LAMY)]
        if lamys:
            effects.offer_top_cheer(game, lamys)
            return
    effects.finish(game)


def _lamy_082_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hBP09-082.bloom',
    'bloom',
    ('cheer_from_deck',),
    resolve=_lamy_082_bloom_resolve,
    choose=_lamy_082_bloom_choose,
)


# hBP09-083 Lamy 2nd Gift (cost +2 N if <=4 #ラミィのお酒 in Archive: handled in effective_art_cost)
register_effect('hBP09-083.gift', 'gift', ())


# hBP09-083 Lamy 2nd Art 1 (roll 1 die: 6 -> +100; 1 -> -100)
def _lamy_083_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    face = game.rng.randint(1, 6)
    game._event('die_roll', player_id=side.player_id, effect_id='hBP09-083.art.1',
                rolled=face, result=face, declared=None)
    if face == 6:
        effects.frame['extra_damage'] = 100
    elif face == 1:
        effects.frame['extra_damage'] = -100
    effects.finish(game)


register_effect('hBP09-083.art.1', 'art', ('dice', 'dmg_buff'), resolve=_lamy_083_art_resolve)


# hBP09-110 Yukiyozuki (Tool, #ラミィのお酒; end-of-Performance trigger handled in Effects.on_performance_end)
register_effect('hBP09-110.ability.1', 'attach_support', ('draw', 'attach_tool'))


# hBP09-095 Cheers to You (1/turn by name, Oshi <雪花ラミィ>: 10 special dmg to opp Center/Collab, 40 if >=2 in Archive)
def _kanpai_can(effects: Effects, game, card) -> bool:
    side = game.active_player
    opp = game.passive_player
    has_front = opp.zones.get('Center') is not None or opp.zones.get('Collab') is not None
    return (
        KANPAI not in effects.used_card_names_this_turn
        and side.oshi.has_name(LAMY)
        and has_front
    )


def _kanpai_resolve(effects: Effects, game) -> None:
    effects.used_card_names_this_turn.add(KANPAI)
    opp = game.passive_player
    fronts = [z for z in ('Center', 'Collab') if opp.zones.get(z) is not None]
    if fronts:
        effects.ask(game, 'swap', options('zone', fronts))
        return
    effects.finish(game)


def _kanpai_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    cnt = sum(1 for c in side.archive if c.has_name(KANPAI))
    dmg = 40 if cnt >= 2 else 10
    effects.deal_effect_damage(game, game.passive_player, action['zone'], dmg)
    effects.finish(game)


register_effect(
    'hBP09-095.ability.1',
    'support',
    ('bench_damage',),
    can_activate=_kanpai_can,
    resolve=_kanpai_resolve,
    choose=_kanpai_choose,
)


# hBP09-105 BIG3 (LIMITED, Oshi Subaru/Noel/Lamy: draw 2, look top 3, up to 1 holomem matching Oshi name to hand, rest bottom)
def _big3_can(effects: Effects, game, card) -> bool:
    oshi = game.active_player.oshi
    return oshi.has_name(SUBARU) or oshi.has_name(NOEL) or oshi.has_name(LAMY)


def _big3_resolve(effects: Effects, game) -> None:
    side = game.active_player
    effects.draw(game, 2)
    oshi = side.oshi
    _start_look_bottom_filtered(
        effects, game, 3,
        lambda c: c.cardType == 'Holomem' and c.has_name_in_common(oshi),
        max_take=1,
    )


register_effect(
    'hBP09-105.ability.1',
    'support',
    ('draw', 'look_top'),
    can_activate=_big3_can,
    resolve=_big3_resolve,
    choose=_choose_look_bottom,
)


# hBP03-088 Totsumachi (LIMITED, own Life < opp Life: if opp has no Collab, opp moves 1 Back to Collab; Q369 opp chooses!)
def _totsumachi_can(effects: Effects, game, card) -> bool:
    side = game.active_player
    opp = game.passive_player
    return len(side.life) < len(opp.life) and opp.zones.get('Collab') is None and bool(game._backs(opp))


def _totsumachi_resolve(effects: Effects, game) -> None:
    opp = game.passive_player
    backs = [z for z, _ in game._backs(opp)]
    if opp.zones.get('Collab') is None and backs:
        effects.ask(game, 'green_target', options('zone', backs), player_id=opp.player_id)
        return
    effects.finish(game)


def _totsumachi_choose(effects: Effects, game, action: dict) -> None:
    opp = game.passive_player
    opp.move_member(action['zone'], 'Collab')
    game._event('forced_collab_move', player_id=opp.player_id, source=action['zone'],
                card_number=opp.zones['Collab'].number)
    effects.sync_stage_hp(game, check_downs=False)
    effects.finish(game)


register_effect(
    'hBP03-088.ability.1',
    'support',
    ('force_swap',),
    can_activate=_totsumachi_can,
    resolve=_totsumachi_resolve,
    choose=_totsumachi_choose,
)


# ===========================================================================
# DECK 4: JUUFOUTEI RADEN (Blue, hBP10-004)
# ===========================================================================

# hBP10-004 Raden Oshi Stage Skill (pre_game: put top 10 cards of deck into Holo Power one by one)
def _raden_pre_game(effects: Effects, game, side) -> None:
    _top_deck_to_holopower(game, side, 10)


register_effect(
    'hBP10-004.stage_skill',
    'stage_skill',
    ('holopower',),
    pre_game=_raden_pre_game,
)


# hBP10-004 Raden Oshi Skill (HP -3, 1/turn: if #ReGLOSS Collab exists, add 1 of the 3 archived HP cards to hand; Q778)
def _raden_oshi_can(effects: Effects, game, skill) -> bool:
    collab = game.active_player.zones.get('Collab')
    return collab is not None and collab.has_tag(TAG_REGLOSS)


def _raden_oshi_resolve(effects: Effects, game) -> None:
    side = game.active_player
    collab = side.zones.get('Collab')
    if collab is not None and collab.has_tag(TAG_REGLOSS):
        paid = [c for c in effects.last_paid_holopower_cards if c in side.archive]
        if paid:
            effects.ask(game, 'paint', effects.card_options(paid))
            return
    effects.finish(game)


def _raden_oshi_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.archive if c.id == action['card_id'])
    side.take_into_hand(side.archive, card)
    effects.reveal(game, [card])
    effects.finish(game)


register_effect(
    'hBP10-004.oshi',
    'oshi_skill',
    ('archive_recover', 'holopower'),
    can_activate=_raden_oshi_can,
    resolve=_raden_oshi_resolve,
    choose=_raden_oshi_choose,
)


# hBP10-046 Raden Debut Art 1 (may archive 1 HP: search deck for up to 2 #ReGLOSS Debut and deploy to stage)
def _raden_046_art_prompt(effects: Effects, game) -> None:
    side = game.active_player
    if effects.frame['picks_left'] > 0 and _empty_back_zone(game, side) is not None:
        cands = [c for c in side.deck if c.cardType == 'Holomem' and c.level == 0 and c.has_tag(TAG_REGLOSS)]
        if cands:
            effects.frame['phase'] = 'deploy'
            effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
            return
    side.shuffle_deck()
    effects.finish(game)


def _raden_046_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    if len(side.holopower) >= 1 and _empty_back_zone(game, side) is not None:
        effects.frame['phase'] = 'pay'
        effects.ask(game, 'green_target', [{'zone': atk_zone}, {'card_id': None}])
        return
    effects.finish(game)


def _raden_046_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'pay':
        if not action.get('zone'):
            effects.finish(game)
            return
        effects.archive_holopower(game, side, 1)
        effects.frame['picks_left'] = 2
        _raden_046_art_prompt(effects, game)
        return
    if action.get('card_id') is not None:
        card = next(c for c in side.deck if c.id == action['card_id'])
        _deploy_from_deck(effects, game, side, card)
        effects.frame['picks_left'] -= 1
        _raden_046_art_prompt(effects, game)
        return
    side.shuffle_deck()
    effects.finish(game)


register_effect(
    'hBP10-046.art.1',
    'art',
    ('search', 'holopower'),
    resolve=_raden_046_art_resolve,
    choose=_raden_046_art_choose,
)


# hBP10-047 Raden Debut Collab (look at HP, take up to 1 #文化 Support to hand, shuffle HP; if 2nd player T1, draw 1; Q793)
def _raden_047_collab_finish(effects: Effects, game) -> None:
    side = game.active_player
    if side.player_id == game.second_player_id and side.first_turn:
        effects.draw(game, 1)
    effects.finish(game)


def _raden_047_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.holopower:
        cands = [c for c in side.holopower if c.cardType == 'Support' and c.has_tag(TAG_CULTURE)]
        if cands:
            effects.ask(game, 'look_power', effects.card_options(cands) + [{'card_id': None}])
            return
        side.rng.shuffle(side.holopower)
    _raden_047_collab_finish(effects, game)


def _raden_047_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.holopower if c.id == action['card_id'])
        side.take_into_hand(side.holopower, card)
        effects.reveal(game, [card])
    side.rng.shuffle(side.holopower)
    _raden_047_collab_finish(effects, game)


register_effect(
    'hBP10-047.collab',
    'collab',
    ('holopower', 'draw'),
    resolve=_raden_047_collab_resolve,
    choose=_raden_047_collab_choose,
)


# hBP10-048 Raden 1st Collab (may archive 1 HP: top Cheer to an own #ReGLOSS holomem)
def _raden_048_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    regloss_zones = [z for z, m in members(side).items() if m.has_tag(TAG_REGLOSS)]
    if len(side.holopower) >= 1 and side.cheer_deck and regloss_zones:
        effects.frame['phase'] = 'pay'
        effects.ask(game, 'green_target', [{'zone': 'Collab'}, {'card_id': None}])
        return
    effects.finish(game)


def _raden_048_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'pay':
        if not action.get('zone'):
            effects.finish(game)
            return
        effects.archive_holopower(game, side, 1)
        regloss_zones = [z for z, m in members(side).items() if m.has_tag(TAG_REGLOSS)]
        if side.cheer_deck and regloss_zones:
            effects.frame['phase'] = 'send_top'
            effects.offer_top_cheer(game, regloss_zones)
            return
        effects.finish(game)
        return
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hBP10-048.collab',
    'collab',
    ('holopower', 'cheer_from_deck'),
    resolve=_raden_048_collab_resolve,
    choose=_raden_048_collab_choose,
)


# hBP10-048 Raden 1st Art 1 (may attach 1 Cheer from Archive to an own #ReGLOSS holomem)
def _raden_048_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cheers = cheers_in_archive(side)
    zones = [z for z, m in members(side).items() if m.has_tag(TAG_REGLOSS)]
    if cheers and zones:
        choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in cheers for z in zones]
        effects.ask(game, 'recover_cheer', choices + [{'card_id': None}])
        return
    effects.finish(game)


def _raden_048_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.archive if c.id == action['card_id'])
        effects.send(game, side.archive, card, action['zone'])
    effects.finish(game)


register_effect(
    'hBP10-048.art.1',
    'art',
    ('cheer_from_archive',),
    resolve=_raden_048_art_resolve,
    choose=_raden_048_art_choose,
)


# hBP10-049 Raden 1st Gift (+30 HP while >=3 #文化 Supports in own Archive)
def _raden_049_hp_mod(game, zone: str, host, g_host) -> int:
    if host is not g_host:
        return 0
    owner = next((p for p in game.players.values() if p.zones.get(zone) is host), None)
    if owner is not None and _archive_support_tag_count(owner, TAG_CULTURE) >= 3:
        return 30
    return 0


register_effect('hBP10-049.gift', 'gift', ('hp_buff',), hp_mod=_raden_049_hp_mod)


# hBP10-049 Raden 1st Art 1 (if >=3 #文化 Supports in Archive, 30 special dmg to 1 opp holomem)
def _raden_049_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    opp_zones = list(members(game.passive_player))
    if _archive_support_tag_count(side, TAG_CULTURE) >= 3 and opp_zones:
        effects.ask(game, 'swap', options('zone', opp_zones))
        return
    effects.finish(game)


def _raden_049_art_choose(effects: Effects, game, action: dict) -> None:
    effects.deal_effect_damage(game, game.passive_player, action['zone'], 30)
    effects.finish(game)


register_effect(
    'hBP10-049.art.1',
    'art',
    ('bench_damage',),
    resolve=_raden_049_art_resolve,
    choose=_raden_049_art_choose,
)


# hBP10-050 Raden 1st Bloom (1/turn by skill name: if HP >= 5, draw 2 and put 1 hand card into HP)
def _raden_050_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if '湧き出る知識' not in effects.used_skill_names_this_turn and len(side.holopower) >= 5:
        effects.used_skill_names_this_turn.add('湧き出る知識')
        effects.draw(game, 2)
        if side.hand:
            effects.ask(game, 'replace_power', effects.card_options(side.hand))
            return
    effects.finish(game)


def _raden_050_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.hand if c.id == action['card_id'])
    side.hand_to_power(card)
    effects.finish(game)


register_effect(
    'hBP10-050.bloom',
    'bloom',
    ('draw', 'holopower'),
    resolve=_raden_050_bloom_resolve,
    choose=_raden_050_bloom_choose,
)


# hBP10-051 Raden 2nd Collab (search deck for 1 #文化 Support to hand, shuffle)
def _raden_051_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cands = [c for c in side.deck if c.cardType == 'Support' and c.has_tag(TAG_CULTURE)]
    effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])


register_effect(
    'hBP10-051.collab',
    'collab',
    ('search',),
    resolve=_raden_051_collab_resolve,
    choose=_simple_search_to_hand_choose,
)


# hBP10-051 Raden 2nd Art 1 (may archive 1-2 HP: +50 Arts per HP archived)
def _raden_051_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    effects.frame['hp_archived'] = 0
    if len(side.holopower) >= 1:
        effects.ask(game, 'green_target', [{'zone': atk_zone}, {'card_id': None}])
        return
    effects.finish(game)


def _raden_051_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    if not action.get('zone'):
        effects.finish(game)
        return
    effects.archive_holopower(game, side, 1)
    effects.frame['hp_archived'] += 1
    effects.frame['extra_damage'] = effects.frame.get('extra_damage', 0) + 50
    if effects.frame['hp_archived'] < 2 and len(side.holopower) >= 1:
        effects.ask(game, 'green_target', [{'zone': atk_zone}, {'card_id': None}])
        return
    effects.finish(game)


register_effect(
    'hBP10-051.art.1',
    'art',
    ('dmg_buff', 'holopower'),
    resolve=_raden_051_art_resolve,
    choose=_raden_051_art_choose,
)


# hBP10-052 Raden 2nd Gift (when placed into Archive from HP on own turn -> add to hand; handled in Effects.archive_holopower)
register_effect('hBP10-052.gift', 'gift', ('archive_recover', 'holopower'))


# hBP10-052 Raden 2nd Art 1 (Oshi Raden: may archive 3 HP; if >=5 #文化 in Archive [incl. Q794], 100 dmg to 2 opp non-Debut)
def _raden_052_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    if side.oshi.has_name(RADEN) and len(side.holopower) >= 3:
        effects.frame['phase'] = 'pay'
        effects.ask(game, 'green_target', [{'zone': atk_zone}, {'card_id': None}])
        return
    effects.finish(game)


def _raden_052_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    opp = game.passive_player
    phase = effects.frame.get('phase')
    if phase == 'pay':
        if not action.get('zone'):
            effects.finish(game)
            return
        effects.archive_holopower(game, side, 3)
        # Q794: count #文化 Supports AFTER archiving the 3 Holo Power!
        if _archive_support_tag_count(side, TAG_CULTURE) >= 5:
            opp_non_debut = [z for z, m in members(opp).items() if getattr(m, 'level', 0) != 0]
            if len(opp_non_debut) == 0:
                effects.finish(game)
                return
            if len(opp_non_debut) <= 2:
                for z in opp_non_debut:
                    effects.deal_effect_damage(game, opp, z, 100)
                effects.finish(game)
                return
            effects.frame['phase'] = 't1'
            effects.frame['picked_zones'] = []
            effects.ask(game, 'swap', options('zone', opp_non_debut))
            return
        effects.finish(game)
        return
    if phase == 't1':
        effects.frame['picked_zones'].append(action['zone'])
        rem = [
            z for z, m in members(opp).items()
            if getattr(m, 'level', 0) != 0 and z not in effects.frame['picked_zones']
        ]
        effects.frame['phase'] = 't2'
        effects.ask(game, 'swap', options('zone', rem))
        return
    effects.frame['picked_zones'].append(action['zone'])
    for z in effects.frame['picked_zones']:
        effects.deal_effect_damage(game, opp, z, 100)
    effects.finish(game)


register_effect(
    'hBP10-052.art.1',
    'art',
    ('bench_damage', 'holopower'),
    resolve=_raden_052_art_resolve,
    choose=_raden_052_art_choose,
)


# hBP09-090 Collab PC (Item; cost: archive 1 HP -> search 1 holomem with Collab Effect sharing Oshi name)
def _collab_pc_can(effects: Effects, game, card) -> bool:
    return len(game.active_player.holopower) >= 1


def _collab_pc_resolve(effects: Effects, game) -> None:
    side = game.active_player
    effects.archive_holopower(game, side, 1)
    oshi = side.oshi
    cands = [
        c for c in side.deck
        if c.cardType == 'Holomem'
        and c.has_name_in_common(oshi)
        and any(eid.endswith('.collab') for eid in getattr(c, 'effect_ids', ()))
    ]
    effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])


register_effect(
    'hBP09-090.ability.1',
    'support',
    ('search', 'holopower'),
    can_activate=_collab_pc_can,
    resolve=_collab_pc_resolve,
    choose=_simple_search_to_hand_choose,
)


# hBP06-087 Shimeji Dance (Event, Oshi Raden: archive top 1 of Cheer deck, return 1 <儒烏風亭らでん> from Archive to hand)
def _shimeji_can(effects: Effects, game, card) -> bool:
    return game.active_player.oshi.has_name(RADEN)


def _shimeji_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.cheer_deck:
        cheer = side.cheer_deck.pop(0)
        side.archive_cards([cheer])
        game._event('cheer_archived_from_deck', player_id=side.player_id, card_number=cheer.number)
    radens = [c for c in side.archive if c.cardType == 'Holomem' and c.has_name(RADEN)]
    if radens:
        effects.ask(game, 'paint', effects.card_options(radens))
        return
    effects.finish(game)


def _shimeji_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.archive if c.id == action['card_id'])
    side.take_into_hand(side.archive, card)
    effects.reveal(game, [card])
    effects.finish(game)


register_effect(
    'hBP06-087.ability.1',
    'support',
    ('archive_recover',),
    can_activate=_shimeji_can,
    resolve=_shimeji_resolve,
    choose=_shimeji_choose,
)


# hBP10-094 Raden's Art Museum Tour (Event, #文化, 1/turn by name, Oshi Raden: top 1 of deck -> HP)
def _art_museum_can(effects: Effects, game, card) -> bool:
    return ART_MUSEUM not in effects.used_card_names_this_turn and game.active_player.oshi.has_name(RADEN)


def _art_museum_resolve(effects: Effects, game) -> None:
    effects.used_card_names_this_turn.add(ART_MUSEUM)
    _top_deck_to_holopower(game, game.active_player, 1)
    effects.finish(game)


register_effect(
    'hBP10-094.ability.1',
    'support',
    ('holopower',),
    can_activate=_art_museum_can,
    resolve=_art_museum_resolve,
)


# hBP10-093 Raden's Museum Tour (LIMITED, #文化, Oshi Raden: draw 2, hand 1 -> HP; if >=3 #文化 in Archive, top Cheer -> #ReGLOSS)
def _museum_tour_can(effects: Effects, game, card) -> bool:
    return game.active_player.oshi.has_name(RADEN)


def _museum_tour_step2(effects: Effects, game) -> None:
    side = game.active_player
    if _archive_support_tag_count(side, TAG_CULTURE) >= 3 and side.cheer_deck:
        regloss_zones = [z for z, m in members(side).items() if m.has_tag(TAG_REGLOSS)]
        if regloss_zones:
            effects.frame['phase'] = 'send_top'
            effects.offer_top_cheer(game, regloss_zones)
            return
    effects.finish(game)


def _museum_tour_resolve(effects: Effects, game) -> None:
    side = game.active_player
    effects.draw(game, 2)
    if side.hand:
        effects.frame['phase'] = 'to_hp'
        effects.ask(game, 'replace_power', effects.card_options(side.hand))
        return
    _museum_tour_step2(effects, game)


def _museum_tour_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'to_hp':
        card = next(c for c in side.hand if c.id == action['card_id'])
        side.hand_to_power(card)
        _museum_tour_step2(effects, game)
        return
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hBP10-093.ability.1',
    'support',
    ('draw', 'holopower', 'cheer_from_deck'),
    can_activate=_museum_tour_can,
    resolve=_museum_tour_resolve,
    choose=_museum_tour_choose,
)


# hBP08-101 We are ReGLOSS (LIMITED, all stage #ReGLOSS: search 2 #ReGLOSS to hand; if own stage < opp stage, draw 1 & archive 1)
def _regloss_event_can(effects: Effects, game, card) -> bool:
    return _all_stage_have_tag(game.active_player, TAG_REGLOSS)


def _regloss_event_step2(effects: Effects, game) -> None:
    side = game.active_player
    if game._stage_count(side) < game._stage_count(game.passive_player):
        effects.draw(game, 1)
        if side.hand:
            effects.frame['phase'] = 'discard'
            effects.ask(game, 'replace_power', effects.card_options(side.hand))
            return
    effects.finish(game)


def _regloss_event_prompt(effects: Effects, game) -> None:
    side = game.active_player
    if effects.frame['picks_left'] > 0:
        cands = [c for c in side.deck if c.cardType == 'Holomem' and c.has_tag(TAG_REGLOSS)]
        if cands:
            effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
            return
    side.shuffle_deck()
    _regloss_event_step2(effects, game)


def _regloss_event_resolve(effects: Effects, game) -> None:
    effects.frame['phase'] = 'search'
    effects.frame['picks_left'] = 2
    _regloss_event_prompt(effects, game)


def _regloss_event_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'search':
        if action.get('card_id') is not None:
            card = next(c for c in side.deck if c.id == action['card_id'])
            side.take_into_hand(side.deck, card)
            effects.reveal(game, [card])
            effects.frame['picks_left'] -= 1
            _regloss_event_prompt(effects, game)
            return
        side.shuffle_deck()
        _regloss_event_step2(effects, game)
        return
    card = next(c for c in side.hand if c.id == action['card_id'])
    side.hand.remove(card)
    side.archive_cards([card])
    game._event('hand_archived', player_id=side.player_id, card_number=card.number)
    effects.finish(game)


register_effect(
    'hBP08-101.ability.1',
    'support',
    ('search', 'draw'),
    can_activate=_regloss_event_can,
    resolve=_regloss_event_resolve,
    choose=_regloss_event_choose,
)


# hSD17-010 Stella (Event, 1/turn by name: 20 special dmg to 1 opp non-Debut Back holomem)
def _stella_can(effects: Effects, game, card) -> bool:
    opp = game.passive_player
    targets = [z for z, m in game._backs(opp) if getattr(m, 'level', 0) != 0]
    return STELLA not in effects.used_card_names_this_turn and bool(targets)


def _stella_resolve(effects: Effects, game) -> None:
    effects.used_card_names_this_turn.add(STELLA)
    opp = game.passive_player
    targets = [z for z, m in game._backs(opp) if getattr(m, 'level', 0) != 0]
    if targets:
        effects.ask(game, 'swap', options('zone', targets))
        return
    effects.finish(game)


def _stella_choose(effects: Effects, game, action: dict) -> None:
    effects.deal_effect_damage(game, game.passive_player, action['zone'], 20)
    effects.finish(game)


register_effect(
    'hSD17-010.ability.1',
    'support',
    ('bench_damage',),
    can_activate=_stella_can,
    resolve=_stella_resolve,
    choose=_stella_choose,
)


# ===========================================================================
# DECK 5: KIKIRARA VIVI (Purple, hBP09-006)
# ===========================================================================

# hBP09-006 Vivi Oshi Skill (HP -2, 1/turn: you draw 3, opp draws 2)
def _vivi_oshi_resolve(effects: Effects, game) -> None:
    effects.draw(game, 3)
    _opp_draw(game, 2)
    effects.finish(game)


register_effect('hBP09-006.oshi', 'oshi_skill', ('draw', 'holopower'), resolve=_vivi_oshi_resolve)


# hBP09-006 Vivi SP Oshi Skill (HP -3, 1/game: if Center is 2nd Vivi, both shuffle hand + Archive Holomem/Supports into deck & draw 7)
def _vivi_sp_can(effects: Effects, game, skill) -> bool:
    center = game.active_player.zones.get('Center')
    return center is not None and center.level == 2 and center.has_name(VIVI)


def _vivi_sp_resolve(effects: Effects, game) -> None:
    side = game.active_player
    center = side.zones.get('Center')
    if center is not None and center.level == 2 and center.has_name(VIVI):
        game._event('deck_reset_shuffle', player_id=side.player_id, include_archive=True, both=True)
        for p in (side, game.passive_player):
            to_deck = list(p.hand)
            p.hand.clear()
            keep_arch = []
            for c in p.archive:
                if c.cardType in ('Holomem', 'Support'):
                    to_deck.append(c)
                else:
                    keep_arch.append(c)
            p.archive[:] = keep_arch
            for c in to_deck:
                c.flipDown()
            p.deck.extend(to_deck)
            p.shuffle_deck()
            before = len(p.hand)
            p.draw_card(7)
            game._event('effect_draw', player_id=p.player_id, count=len(p.hand) - before)
    effects.finish(game)


register_effect(
    'hBP09-006.sp_oshi',
    'sp_oshi_skill',
    ('draw', 'holopower'),
    can_activate=_vivi_sp_can,
    resolve=_vivi_sp_resolve,
)


# hBP09-064 Vivi Debut Art 1 (+20 if opp hand >= 4)
def _vivi_064_art_resolve(effects: Effects, game) -> None:
    if len(game.passive_player.hand) >= 4:
        effects.frame['extra_damage'] = 20
    effects.finish(game)


register_effect('hBP09-064.art.1', 'art', ('dmg_buff',), resolve=_vivi_064_art_resolve)


# hBP09-065 Vivi Debut Collab (2nd player T1: search 2 <綺々羅々ヴィヴィ> to hand, shuffle; opp draws 1)
def _vivi_065_prompt(effects: Effects, game) -> None:
    side = game.active_player
    if effects.frame['picks_left'] > 0:
        cands = [c for c in side.deck if c.cardType == 'Holomem' and c.has_name(VIVI)]
        if cands:
            effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
            return
    side.shuffle_deck()
    _opp_draw(game, 1)
    effects.finish(game)


def _vivi_065_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.player_id == game.second_player_id and side.first_turn:
        effects.frame['picks_left'] = 2
        _vivi_065_prompt(effects, game)
        return
    effects.finish(game)


def _vivi_065_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        card = next(c for c in side.deck if c.id == action['card_id'])
        side.take_into_hand(side.deck, card)
        effects.reveal(game, [card])
        effects.frame['picks_left'] -= 1
        _vivi_065_prompt(effects, game)
        return
    side.shuffle_deck()
    _opp_draw(game, 1)
    effects.finish(game)


register_effect(
    'hBP09-065.collab',
    'collab',
    ('search',),
    resolve=_vivi_065_collab_resolve,
    choose=_vivi_065_collab_choose,
)


# hBP09-066 Vivi 1st Collab (+20 to this holomem; if opp hand >= 7, +20 to ALL own <綺々羅々ヴィヴィ> instead)
def _vivi_066_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if len(game.passive_player.hand) >= 7:
        for z, m in members(side).items():
            if m.has_name(VIVI):
                _add_zone_bonus(effects, game, side, z, 20)
    else:
        _add_zone_bonus(effects, game, side, 'Collab', 20)
    effects.finish(game)


register_effect('hBP09-066.collab', 'collab', ('dmg_buff',), resolve=_vivi_066_collab_resolve)


# hBP09-067 Vivi 1st Bloom (1/turn by skill name: if Oshi Vivi, draw 2 and opp draws 1)
def _vivi_067_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if 'あまあまヴィヴィ' not in effects.used_skill_names_this_turn and side.oshi.has_name(VIVI):
        effects.used_skill_names_this_turn.add('あまあまヴィヴィ')
        effects.draw(game, 2)
        _opp_draw(game, 1)
    effects.finish(game)


register_effect('hBP09-067.bloom', 'bloom', ('draw',), resolve=_vivi_067_bloom_resolve)


# hBP09-068 Vivi 1st Art 2 (if Make-up attached, search 1 #FLOW GLOW holomem to hand, shuffle)
def _vivi_068_art2_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get(effects.frame['attack']['source'])
    if host is not None and any(a.has_name(MAKEUP) for a in host.attached):
        cands = [c for c in side.deck if c.cardType == 'Holomem' and c.has_tag(TAG_FLOW_GLOW)]
        effects.ask(game, 'search', effects.card_options(cands) + [{'card_id': None}])
        return
    effects.finish(game)


register_effect(
    'hBP09-068.art.2',
    'art',
    ('search',),
    resolve=_vivi_068_art2_resolve,
    choose=_simple_search_to_hand_choose,
)


# hBP10-068 Vivi 1st Buzz Bloom (1/turn by skill name: may return 1 #FLOW GLOW holomem from Archive -> opp draws 1)
def _vivi_buzz_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if 'お金取るで？' not in effects.used_skill_names_this_turn:
        cands = [c for c in side.archive if c.cardType == 'Holomem' and c.has_tag(TAG_FLOW_GLOW)]
        if cands:
            effects.ask(game, 'paint', effects.card_options(cands) + [{'card_id': None}])
            return
    effects.finish(game)


def _vivi_buzz_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('card_id') is not None:
        effects.used_skill_names_this_turn.add('お金取るで？')
        card = next(c for c in side.archive if c.id == action['card_id'])
        side.take_into_hand(side.archive, card)
        effects.reveal(game, [card])
        _opp_draw(game, 1)
    effects.finish(game)


register_effect(
    'hBP10-068.bloom',
    'bloom',
    ('archive_recover',),
    resolve=_vivi_buzz_bloom_resolve,
    choose=_vivi_buzz_bloom_choose,
)


# hBP10-068 Vivi 1st Buzz Art 1 (+50 if opp hand >= 7)
def _vivi_buzz_art_resolve(effects: Effects, game) -> None:
    if len(game.passive_player.hand) >= 7:
        effects.frame['extra_damage'] = 50
    effects.finish(game)


register_effect('hBP10-068.art.1', 'art', ('dmg_buff',), resolve=_vivi_buzz_art_resolve)


# hBP09-070 Vivi 2nd Gift (Center only: opp hand >= 7 -> Colorless -2; handled in effective_art_cost)
register_effect('hBP09-070.gift', 'gift', (), active_zones=('Center',))


# hBP09-070 Vivi 2nd Art 1 (+70 if opp hand >= 7; +100 instead if >= 10)
def _vivi_070_art_resolve(effects: Effects, game) -> None:
    n = len(game.passive_player.hand)
    if n >= 10:
        effects.frame['extra_damage'] = 100
    elif n >= 7:
        effects.frame['extra_damage'] = 70
    effects.finish(game)


register_effect('hBP09-070.art.1', 'art', ('dmg_buff',), resolve=_vivi_070_art_resolve)


# hSD10-009 Vivi 2nd Collab (look top X = opp hand size, add 1 to hand, shuffle remaining into deck)
def _vivi_sd10_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    k = min(len(game.passive_player.hand), len(side.deck))
    if k > 0:
        looked = side.deck[:k]
        effects.ask(game, 'paint', effects.card_options(looked))
        return
    effects.finish(game)


def _vivi_sd10_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.deck if c.id == action['card_id'])
    side.take_into_hand(side.deck, card)
    game._event('deck_to_hand_hidden', player_id=side.player_id, count=1)
    side.shuffle_deck()
    effects.finish(game)


register_effect(
    'hSD10-009.collab',
    'collab',
    ('look_top',),
    resolve=_vivi_sd10_collab_resolve,
    choose=_vivi_sd10_collab_choose,
)


# hSD10-009 Vivi 2nd Art 1 (+10 per card in opp hand)
def _vivi_sd10_art_resolve(effects: Effects, game) -> None:
    effects.frame['extra_damage'] = 10 * len(game.passive_player.hand)
    effects.finish(game)


register_effect('hSD10-009.art.1', 'art', ('dmg_buff',), resolve=_vivi_sd10_art_resolve)


# hBP09-092 Rainy Day Vivi (LIMITED, Oshi Vivi: both draw 2; if opp hand >= 7, all own Vivi +30 Arts)
def _rainy_vivi_can(effects: Effects, game, card) -> bool:
    return game.active_player.oshi.has_name(VIVI)


def _rainy_vivi_resolve(effects: Effects, game) -> None:
    side = game.active_player
    effects.draw(game, 2)
    _opp_draw(game, 2)
    if len(game.passive_player.hand) >= 7:
        for z, m in members(side).items():
            if m.has_name(VIVI):
                _add_zone_bonus(effects, game, side, z, 30)
    effects.finish(game)


register_effect(
    'hBP09-092.ability.1',
    'support',
    ('draw', 'dmg_buff'),
    can_activate=_rainy_vivi_can,
    resolve=_rainy_vivi_resolve,
)


# hBP09-093 Cheering Hololis (Event: move 1-2 stage Cheers among own holomem [Q737 mandatory >=1 if possible]; if >=4 hosts have Cheer, attach 1 Archive Cheer)
def _cheering_hololis_can(effects: Effects, game, card) -> bool:
    side = game.active_player
    return bool(cheer_on_stage(side)) and len(members(side)) >= 2


def _cheering_hololis_step2(effects: Effects, game) -> None:
    side = game.active_player
    hosts_with_cheer = sum(
        1 for m in members(side).values() if any(a.cardType == 'Cheer' for a in m.attached)
    )
    cheers = cheers_in_archive(side)
    zones = list(members(side))
    if hosts_with_cheer >= 4 and cheers and zones:
        choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in cheers for z in zones]
        effects.frame['phase'] = 'recover'
        effects.ask(game, 'recover_cheer', choices)
        return
    effects.finish(game)


def _cheering_hololis_moves(side, exclude_ids: set[int]) -> list[dict]:
    zones = list(members(side))
    return [
        dict(source=z, cheer_id=c.id, zone=dst)
        for z, c in cheer_on_stage(side)
        if c.id not in exclude_ids
        for dst in zones if dst != z
    ]


def _cheering_hololis_resolve(effects: Effects, game) -> None:
    side = game.active_player
    moves = _cheering_hololis_moves(side, set())
    if moves:
        effects.frame['phase'] = 'move1'
        effects.frame['moved_ids'] = []
        effects.ask(game, 'reattach', moves)
        return
    _cheering_hololis_step2(effects, game)


def _cheering_hololis_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    phase = effects.frame.get('phase')
    if phase in ('move1', 'move2'):
        if action.get('cheer_id') is None:
            _cheering_hololis_step2(effects, game)
            return
        host = side.zones[action['source']]
        cheer = next(c for c in host.attached if c.id == action['cheer_id'])
        effects.send(game, host.attached, cheer, action['zone'])
        effects.frame['moved_ids'].append(cheer.id)
        if phase == 'move1':
            moves2 = _cheering_hololis_moves(side, set(effects.frame['moved_ids']))
            if moves2:
                effects.frame['phase'] = 'move2'
                effects.ask(game, 'reattach', moves2 + [{'card_id': None}])
                return
        _cheering_hololis_step2(effects, game)
        return
    card = next(c for c in side.archive if c.id == action['card_id'])
    effects.send(game, side.archive, card, action['zone'])
    effects.finish(game)


register_effect(
    'hBP09-093.ability.1',
    'support',
    ('cheer_move', 'cheer_from_archive'),
    can_activate=_cheering_hololis_can,
    resolve=_cheering_hololis_resolve,
    choose=_cheering_hololis_choose,
)


# hBP05-080 SorAZ Celebration (LIMITED: draw 2, look top 5, up to 1 1st holomem to hand, rest bottom)
def _soraz_celeb_resolve(effects: Effects, game) -> None:
    effects.draw(game, 2)
    _start_look_bottom_filtered(
        effects, game, 5,
        lambda c: c.cardType == 'Holomem' and c.level == 1,
        max_take=1,
    )


register_effect(
    'hBP05-080.ability.1',
    'support',
    ('draw', 'look_top'),
    resolve=_soraz_celeb_resolve,
    choose=_choose_look_bottom,
)


# hBP10-095 Chicken Warming Venue (LIMITED: usable only if own holomem Downed on opp's prev turn; track Center for opp Perf start)
def _chicken_venue_can(effects: Effects, game, card) -> bool:
    side = game.active_player
    return side.player_id in effects.downed_in_prev_turn and side.zones.get('Center') is not None


def _chicken_venue_resolve(effects: Effects, game) -> None:
    side = game.active_player
    center = side.zones.get('Center')
    if center is not None:
        effects.chicken_venue_pending[side.player_id] = center.id
        game._event('chicken_venue_armed', player_id=side.player_id, card_number=center.number)
    effects.finish(game)


register_effect(
    'hBP10-095.ability.1',
    'support',
    ('dmg_shield',),
    can_activate=_chicken_venue_can,
    resolve=_chicken_venue_resolve,
)


# hBP09-109 Make-up (Tool: +20 Arts on <綺々羅々ヴィヴィ>; Center 1st+ Vivi perf-end extra Bloom on a #FLOW GLOW)
def _makeup_art_mod(game, attacker_side, source_zone, defender_side, target_zone, art_index, att) -> int:
    host = attacker_side.zones.get(source_zone)
    return 20 if (host is not None and host.has_name(VIVI)) else 0


register_effect(
    'hBP09-109.ability.1',
    'attach_support',
    ('dmg_buff', 'attach_tool'),
    art_damage_mod=_makeup_art_mod,
)


def _makeup_perf_end_resolve(effects: Effects, game) -> None:
    side = game.active_player
    choices = []
    for z, host in members(side).items():
        if not host.bloomed_this_turn or not host.has_tag(TAG_FLOW_GLOW):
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


def _makeup_perf_end_choose(effects: Effects, game, action: dict) -> None:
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
    'hBP09-109.perf_end',
    'attach_support',
    ('attach_tool',),
    resolve=_makeup_perf_end_resolve,
    choose=_makeup_perf_end_choose,
)


# ===========================================================================
# DECK 6: OOKAMI MIO (Green, hBP07-003)
# ===========================================================================

# hBP07-003 Mio Oshi Skill (HP -1, 1/turn: look top 2, take 1 to hand, rest to TOP)
register_effect(
    'hBP07-003.oshi',
    'oshi_skill',
    ('look_top', 'holopower'),
    resolve=lambda e, g: _start_look_take_top(e, g, 2, 1),
    choose=_choose_look_take_top,
)


# hBP07-003 Mio SP Oshi Skill (HP -2, 1/game: look top 6, take 3 [Q583 mandatory], rest to TOP in order; heal 50 all own holomem)
register_effect(
    'hBP07-003.sp_oshi',
    'sp_oshi_skill',
    ('look_top', 'hp_buff', 'holopower'),
    resolve=lambda e, g: _start_look_take_top(e, g, 6, 3, post_hook='mio_sp_heal'),
    choose=_choose_look_take_top,
)


# hBP02-024 Mio Debut Art 1 (may move 1 stage Cheer to an own #JP holomem)
def _mio_024_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    jp_zones = [z for z, m in members(side).items() if m.has_tag(TAG_JP)]
    moves = [
        dict(source=z, cheer_id=c.id, zone=dst)
        for z, c in cheer_on_stage(side)
        for dst in jp_zones if dst != z
    ]
    if moves:
        effects.ask(game, 'reattach', moves + [{'card_id': None}])
        return
    effects.finish(game)


def _mio_024_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('cheer_id') is not None:
        host = side.zones[action['source']]
        cheer = next(c for c in host.attached if c.id == action['cheer_id'])
        effects.send(game, host.attached, cheer, action['zone'])
    effects.finish(game)


register_effect(
    'hBP02-024.art.1',
    'art',
    ('cheer_move',),
    resolve=_mio_024_art_resolve,
    choose=_mio_024_art_choose,
)


# hBP07-023 Mio Debut Collab (2nd player T1: look top 3, take 1 to hand, rest to TOP in order)
def _mio_023_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.player_id == game.second_player_id and side.first_turn:
        _start_look_take_top(effects, game, 3, 1)
        return
    effects.finish(game)


register_effect(
    'hBP07-023.collab',
    'collab',
    ('look_top',),
    resolve=_mio_023_collab_resolve,
    choose=_choose_look_take_top,
)


# hBP09-032 Mio Debut Collab (may reveal 1 Mascot/Fan from hand and put on TOP of deck: top Cheer -> #ゲーマーズ)
def _mio_032_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    cands = [
        c for c in side.hand
        if c.cardType == 'Support' and getattr(c, 'supportType', '') in ('Mascot', 'Fan')
    ]
    if cands:
        effects.frame['phase'] = 'pick_card'
        effects.ask(game, 'replace_power', effects.card_options(cands) + [{'card_id': None}])
        return
    effects.finish(game)


def _mio_032_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'pick_card':
        if action.get('card_id') is None:
            effects.finish(game)
            return
        card = next(c for c in side.hand if c.id == action['card_id'])
        side.hand.remove(card)
        card.flipDown()
        side.deck.insert(0, card)
        game._event('hand_returned_to_deck_top', player_id=side.player_id, card_number=card.number)
        gamers = [z for z, m in members(side).items() if m.has_tag(TAG_GAMERS)]
        if side.cheer_deck and gamers:
            effects.frame['phase'] = 'send_top'
            effects.offer_top_cheer(game, gamers)
            return
        effects.finish(game)
        return
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hBP09-032.collab',
    'collab',
    ('cheer_from_deck',),
    resolve=_mio_032_collab_resolve,
    choose=_mio_032_collab_choose,
)


# hBP02-026 Mio 1st Bloom (choose #ゲーマーズ on stage -> search Cheer deck for matching color Cheer -> ANY own holomem; Q241)
def _mio_026_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    gamer_colors = {
        col for m in members(side).values() if m.has_tag(TAG_GAMERS) for col in getattr(m, 'color', ())
    }
    matching = [c for c in side.cheer_deck if c.cheer_color in gamer_colors]
    zones = list(members(side))
    if matching and zones:
        seen = set()
        rep = []
        for c in matching:
            if c.cheer_color not in seen:
                seen.add(c.cheer_color)
                rep.append(c)
        choices = [dict(card_id=c.id, card_number=c.number, zone=z) for c in rep for z in zones]
        effects.ask(game, 'recover_cheer', choices)
        return
    if side.cheer_deck:
        side.shuffle_cheer_deck()
    effects.finish(game)


def _mio_026_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.cheer_deck if c.id == action['card_id'])
    effects.send(game, side.cheer_deck, card, action['zone'])
    side.shuffle_cheer_deck()
    effects.finish(game)


register_effect(
    'hBP02-026.bloom',
    'bloom',
    ('cheer_from_deck',),
    resolve=_mio_026_bloom_resolve,
    choose=_mio_026_bloom_choose,
)


# hBP07-027 Mio 1st Bloom (choose 1 OTHER Back holomem -> +30 Arts this turn)
def _mio_027_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    bloom_zone = effects.frame.get('zone')
    backs = [z for z, _ in game._backs(side) if z != bloom_zone]
    if backs:
        effects.ask(game, 'green_target', options('zone', backs))
        return
    effects.finish(game)


def _mio_027_bloom_choose(effects: Effects, game, action: dict) -> None:
    _add_zone_bonus(effects, game, game.active_player, action['zone'], 30)
    effects.finish(game)


register_effect(
    'hBP07-027.bloom',
    'bloom',
    ('dmg_buff',),
    resolve=_mio_027_bloom_resolve,
    choose=_mio_027_bloom_choose,
)


# hBP07-027 Mio 1st Art 1 (Center only: draw 1 when this Art Downs an opposing holomem; handled in game._deal_attack)
register_effect('hBP07-027.art.1', 'art', ('draw',), resolve=lambda e, g: e.finish(g))


# hBP09-033 Mio 1st Bloom (may archive top 1 of deck: if Support, top Cheer to an own holomem)
def _mio_033_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    bloom_zone = effects.frame.get('zone', 'Center')
    if side.deck:
        effects.frame['phase'] = 'mill'
        effects.ask(game, 'green_target', [{'zone': bloom_zone}, {'card_id': None}])
        return
    effects.finish(game)


def _mio_033_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'mill':
        if not action.get('zone') or not side.deck:
            effects.finish(game)
            return
        milled = side.deck.pop(0)
        side.archive_cards([milled])
        game._event('deck_milled', player_id=side.player_id, card_number=milled.number)
        if milled.cardType == 'Support' and side.cheer_deck and members(side):
            effects.frame['phase'] = 'send_top'
            effects.offer_top_cheer(game, list(members(side)))
            return
        effects.finish(game)
        return
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hBP09-033.bloom',
    'bloom',
    ('cheer_from_deck',),
    resolve=_mio_033_bloom_resolve,
    choose=_mio_033_bloom_choose,
)


# hBP07-028 Mio 2nd Collab (look top 2, take 1 to hand, rest to TOP)
register_effect(
    'hBP07-028.collab',
    'collab',
    ('look_top',),
    resolve=lambda e, g: _start_look_take_top(e, g, 2, 1),
    choose=_choose_look_take_top,
)


# hBP07-028 Mio 2nd Art 1 (may archive top 1 of deck; if Support, +50 Arts)
def _mio_028_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    if side.deck:
        effects.ask(game, 'green_target', [{'zone': atk_zone}, {'card_id': None}])
        return
    effects.finish(game)


def _mio_028_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if action.get('zone') and side.deck:
        milled = side.deck.pop(0)
        side.archive_cards([milled])
        game._event('deck_milled', player_id=side.player_id, card_number=milled.number)
        if milled.cardType == 'Support':
            effects.frame['extra_damage'] = 50
    effects.finish(game)


register_effect(
    'hBP07-028.art.1',
    'art',
    ('dmg_buff',),
    resolve=_mio_028_art_resolve,
    choose=_mio_028_art_choose,
)


# hBP09-035 Mio 2nd Bloom (if Oshi Mio: draw 3, put 2 cards from hand on TOP of deck in chosen order)
def _mio_035_bloom_resolve(effects: Effects, game) -> None:
    side = game.active_player
    if side.oshi.has_name(MIO):
        effects.draw(game, 3)
        to_put = min(2, len(side.hand))
        if to_put > 0:
            effects.frame['put_idx'] = 0
            effects.frame['put_total'] = to_put
            effects.ask(game, 'replace_power', effects.card_options(side.hand))
            return
    effects.finish(game)


def _mio_035_bloom_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    card = next(c for c in side.hand if c.id == action['card_id'])
    side.hand.remove(card)
    card.flipDown()
    pos = effects.frame['put_idx']
    side.deck.insert(pos, card)
    effects.frame['put_idx'] += 1
    if effects.frame['put_idx'] < effects.frame['put_total'] and side.hand:
        effects.ask(game, 'replace_power', effects.card_options(side.hand))
        return
    game._event('hand_to_deck_top', player_id=side.player_id, count=effects.frame['put_idx'])
    effects.finish(game)


register_effect(
    'hBP09-035.bloom',
    'bloom',
    ('draw',),
    resolve=_mio_035_bloom_resolve,
    choose=_mio_035_bloom_choose,
)


# hBP09-035 Mio 2nd Art 1 (may archive top 2 of deck: choose 1 own holomem for +30 Arts per Support archived)
def _mio_035_art_resolve(effects: Effects, game) -> None:
    side = game.active_player
    atk_zone = effects.frame['attack']['source']
    if len(side.deck) >= 2:
        effects.frame['phase'] = 'mill'
        effects.ask(game, 'green_target', [{'zone': atk_zone}, {'card_id': None}])
        return
    effects.finish(game)


def _mio_035_art_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'mill':
        if not action.get('zone') or len(side.deck) < 2:
            effects.finish(game)
            return
        milled = [side.deck.pop(0), side.deck.pop(0)]
        side.archive_cards(milled)
        for m in milled:
            game._event('deck_milled', player_id=side.player_id, card_number=m.number)
        supp_cnt = sum(1 for m in milled if m.cardType == 'Support')
        if supp_cnt > 0 and members(side):
            effects.frame['phase'] = 'buff'
            effects.frame['buff_amt'] = 30 * supp_cnt
            effects.ask(game, 'green_target', options('zone', list(members(side))))
            return
        effects.finish(game)
        return
    _add_zone_bonus(effects, game, side, action['zone'], effects.frame['buff_amt'])
    effects.finish(game)


register_effect(
    'hBP09-035.art.1',
    'art',
    ('dmg_buff',),
    resolve=_mio_035_art_resolve,
    choose=_mio_035_art_choose,
)


# hSD12-004 Shiori Novella 1st Art 1 (can target opposing Back holomem; handled in Effects.extra_attack_targets)
register_effect('hSD12-004.art.1', 'art', ('bench_damage',), resolve=lambda e, g: e.finish(g))


# hSD12-004 Shiori Novella 1st Art 2 (if >=4 Supports in Archive, top Cheer -> own #Advent holomem)
def _shiori_art2_resolve(effects: Effects, game) -> None:
    side = game.active_player
    supp_cnt = sum(1 for c in side.archive if c.cardType == 'Support')
    advents = [z for z, m in members(side).items() if m.has_tag(TAG_ADVENT)]
    if supp_cnt >= 4 and side.cheer_deck and advents:
        effects.offer_top_cheer(game, advents)
        return
    effects.finish(game)


def _shiori_art2_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    effects.send(game, side.cheer_deck, side.cheer_deck[0], action['zone'])
    effects.finish(game)


register_effect(
    'hSD12-004.art.2',
    'art',
    ('cheer_from_deck',),
    resolve=_shiori_art2_resolve,
    choose=_shiori_art2_choose,
)


# hBP07-098 Big God Mion's Fortune Telling (LIMITED, Oshi Mio: reveal top 3, +20 all own stage per Support, return to TOP in order)
def _mion_fortune_can(effects: Effects, game, card) -> bool:
    return game.active_player.oshi.has_name(MIO)


def _mion_fortune_resolve(effects: Effects, game) -> None:
    side = game.active_player
    k = min(3, len(side.deck))
    if k == 0:
        effects.finish(game)
        return
    looked = side.deck[:k]
    game._event('cards_revealed', player_id=side.player_id, cards=[c.number for c in looked])
    supp_cnt = sum(1 for c in looked if c.cardType == 'Support')
    if supp_cnt > 0:
        amt = 20 * supp_cnt
        for z in list(members(side)):
            _add_zone_bonus(effects, game, side, z, amt)
    if k >= 2:
        look_ids = [c.id for c in looked]
        effects.frame.update(look_ids=look_ids, eligible=[], max_take=0)
        effects.ask(
            game,
            'look_and_order',
            [dict(looked=effects.card_options(looked), eligible=[], max_take=0)],
        )
        return
    effects.finish(game)


def _mion_fortune_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    order_ids = action['bottom']
    by_id = {c.id: c for c in side.deck[:len(order_ids)]}
    del side.deck[:len(order_ids)]
    side.deck[:0] = [by_id[i] for i in order_ids]
    effects.finish(game)


register_effect(
    'hBP07-098.ability.1',
    'support',
    ('look_top', 'dmg_buff'),
    can_activate=_mion_fortune_can,
    resolve=_mion_fortune_resolve,
    choose=_mion_fortune_choose,
)


# hBP07-106 Hatotaurus (Mascot: +20 HP; on <大神ミオ> Collab, may return Hatotaurus to TOP of deck -> return 1 Archive Holomem; Q614/Q615)
register_effect(
    'hBP07-106.ability.1',
    'attach_support',
    ('hp_buff', 'archive_recover', 'attach_tool'),
    hp_mod=lambda game, zone, host, att: 20,
)


def _hatotaurus_collab_resolve(effects: Effects, game) -> None:
    side = game.active_player
    host = side.zones.get('Collab')
    att_id = effects.frame.get('att_id')
    if (
        host is not None
        and host.has_name(MIO)
        and any(a.id == att_id for a in host.attached)
    ):
        effects.frame['phase'] = 'bounce'
        effects.ask(game, 'green_target', [{'zone': 'Collab'}, {'card_id': None}])
        return
    effects.finish(game)


def _hatotaurus_collab_choose(effects: Effects, game, action: dict) -> None:
    side = game.active_player
    if effects.frame.get('phase') == 'bounce':
        if not action.get('zone'):
            effects.finish(game)
            return
        host = side.zones.get('Collab')
        att_id = effects.frame.get('att_id')
        hato = next((a for a in host.attached if a.id == att_id), None) if host else None
        if hato is None:
            effects.finish(game)
            return
        host.attached.remove(hato)
        hato.flipDown()
        side.deck.insert(0, hato)
        game._event('support_returned_to_deck_top', player_id=side.player_id, zone='Collab', card_number=hato.number)
        # Q615: return 1 Holomem from Archive to hand BEFORE Check Timing Downs Mio if HP dropped below damage!
        holos = [c for c in side.archive if c.cardType == 'Holomem']
        if holos:
            effects.frame['phase'] = 'recover'
            effects.ask(game, 'paint', effects.card_options(holos))
            return
        effects.finish(game)
        return
    card = next(c for c in side.archive if c.id == action['card_id'])
    side.take_into_hand(side.archive, card)
    effects.reveal(game, [card])
    effects.finish(game)


register_effect(
    'hBP07-106.collab',
    'collab',
    ('archive_recover',),
    resolve=_hatotaurus_collab_resolve,
    choose=_hatotaurus_collab_choose,
)
