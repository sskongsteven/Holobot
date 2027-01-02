"""Private local stdio session used by the Unity table. No network or server setup."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))  # also needed with the isolated Windows interpreter
from examples.cheer_policy import CheerPolicy
from examples.collab_policy import CollabPolicy
from examples.coordinated_policy import CoordinatedPolicy
from examples.life_policy import LifePolicy
from examples.defensive_policy import DefensivePolicy
from examples.bloom_policy import BloomPolicy
from examples.limited_policy import LimitedPolicy
from examples.sora_transfer_policy import SoraTransferPolicy
from examples.sp_policy import SPPolicy
from examples.azki_policy import AzkiPolicy
from examples.ppo_policy import PPOPolicy
from examples.ppo_v2_policy import PPOV2Policy
from examples.demo_start01_setup import make_game
from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.basic_rules import art_damage
from engine.deck_validator import validate_and_prepare_deck
import engine.expansion_effects  # noqa: F401
from engine.game import Game
from engine.i18n import (
    LABELS_BY_LANG,
    format_ability_slot,
    format_art_self_label,
    format_bot_resolving,
    format_cheer_transfer_attack_subtitle,
    format_cheer_transfer_hololis_subtitle,
    format_cheer_transfer_title,
    format_cost_code,
    format_damage_breakdown,
    format_default_prompt,
    format_draft_strings,
    format_effect_banner_localized,
    format_end_reason,
    format_event_line,
    format_result,
    format_special_action_label,
    format_zone_owner_label,
    full_deck_name,
    load_card_names_by_lang,
    mirror_suffix,
    normalize_lang,
    short_deck_name,
)
from engine.player_side import PlayerSide
from rl_v2.heuristic_bot import GenericHeuristicPolicy

EXPANSION_DATA_DIR = ROOT / 'data' / 'expansion'
DECK_NAMES = {'A': 'Sora', 'B': 'AZKi'}
SHORT_DECK_NAMES = {
    'start01_sora': 'Sora',
    'start01_azki': 'AZKi',
    'fuwamoco': 'FUWAMOCO',
    'irys': 'IRyS',
    'lamy': 'Lamy',
    'raden': 'Raden',
    'vivi': 'Vivi',
    'mio': 'Mio',
}
LABELS = {
    'end_main': 'Finish Main', 'end_performance': 'Finish Performance',
    'finish_back': 'Finish placing Back holomem', 'choose_first': 'Go first',
    'choose_center': 'Set Center', 'place_back': 'Set', 'deploy': 'Deploy',
    'bloom': 'Bloom', 'promote_center': 'Promote to Center', 'collab': 'Collab',
    'attach_life': 'Attach Life Cheer', 'attach_cheer': 'Attach Cheer',
    'attach_support': 'Attach', 'play_support': 'Play',
    'oshi_skill': 'Use Oshi skill', 'sp_oshi_skill': 'Use SP Oshi skill', 'stage_skill': 'Use Stage skill',
    'baton_pass': 'Baton Pass', 'roll': 'Roll the die', 'green_target': 'Choose holomem',
    'search': 'Search', 'look_power': 'Take from Holo Power', 'replace_power': 'Choose card',
    'recover_cheer': 'Choose card', 'green_cheer': 'Recover Cheer', 'paint': 'Choose from Archive',
    'send_top': 'Send Cheer', 'reattach': 'Move Cheer', 'swap': 'Choose opposing target',
    'move_back': 'Move to Back', 'look_and_order': 'Inspect cards and choose their order',
    'choose_penalty': 'Choose cards to return', 'attack': 'Attack',
}

_DECK_CACHE = None


def load_all_decks():
    """Load all validated decks from Start01 and Expansion datasets for Unity."""
    global _DECK_CACHE
    if _DECK_CACHE is not None:
        return _DECK_CACHE
    s01_cat = CardCatalog.load(DEFAULT_DATA_DIR, effects_enabled=True)
    catalogs = [s01_cat]
    decks = {}
    for slug in ('start01_sora', 'start01_azki'):
        dpath = DEFAULT_DATA_DIR / 'decks' / f'{slug}.json'
        if dpath.is_file():
            decks[slug] = (s01_cat, s01_cat.load_deck(dpath))
    if (EXPANSION_DATA_DIR / 'cards.json').is_file():
        exp_cat = CardCatalog.load(EXPANSION_DATA_DIR, effects_enabled=False)
        catalogs.append(exp_cat)
        d_folder = EXPANSION_DATA_DIR / 'decks'
        if d_folder.is_dir():
            for dpath in sorted(d_folder.glob('*.json')):
                decks[dpath.stem] = (exp_cat, exp_cat.load_deck(dpath))
    _DECK_CACHE = (s01_cat, catalogs, decks)
    return _DECK_CACHE


def serialize_deck_summaries(names, lang='en'):
    """Build Unity-friendly deck list summaries for the Deck List Viewer."""
    _, _, decks = load_all_decks()
    out = []
    for slug, (cat, doc) in decks.items():
        if slug in ('start01_sora', 'start01_azki'):
            continue
        oshi_id = doc['oshi']['card_id']
        cheer_colors = []
        for row in doc['cheer_deck']:
            cdef = cat.definition(row['card_id'])
            for col in cdef.get('colors') or ():
                if col not in cheer_colors:
                    cheer_colors.append(col)
        out.append(dict(
            slug=slug,
            name=short_deck_name(slug, doc.get('name', slug), lang),
            fullName=full_deck_name(slug, doc.get('name', slug), lang),
            oshi=oshi_id,
            cheerColors=cheer_colors,
            main=[dict(card_id=r['card_id'], quantity=int(r['quantity'])) for r in doc['main_deck']],
            cheer=[dict(card_id=r['card_id'], quantity=int(r['quantity'])) for r in doc['cheer_deck']],
        ))
    return out
def words(value):
    return str(value or '').replace('_', ' ').strip().capitalize()

def _format_cost_code(cost_str, lang='en'):
    return format_cost_code(cost_str, lang)


def side_view(side, engine_side=None, names=None, game=None, preview_fn=None, lang='en'):
    fx = getattr(game, 'effects', None) if game is not None else None
    opp_side = None
    if game is not None and engine_side is not None:
        opp_side = next((p for p in game.players.values() if p is not engine_side), None)
    slots = []
    for zone, c in side['zones'].items():
        item = dict(zone=zone)
        if c:
            sup_atts = []
            atk_bonus = 0
            locked_rest = False
            chicken_armed = False
            live_arts = []
            if engine_side is not None:
                host = engine_side.zones.get(zone)
                if host is not None:
                    for att in host.attached:
                        if att.cardType == 'Support':
                            stype = getattr(att, 'supportType', None) or 'Support'
                            sup_atts.append(dict(
                                number=att.number,
                                subtype=str(stype),
                                name=(names or {}).get(att.number, att.number),
                            ))
                    if fx is not None:
                        if not c.get('face_down', False):
                            atk_bonus = int(fx.outgoing_attack_bonus(
                                game, engine_side, zone, include_stage_auras=(zone in ('Center', 'Collab'))
                            ))
                        locked_rest = host.id in fx.skip_unrest_next_reset.get(engine_side.player_id, set())
                        chicken_armed = fx.chicken_venue_pending.get(engine_side.player_id) == host.id
                        if not c.get('face_down', False):
                            opp_tgt = 'Center' if (opp_side and opp_side.zones.get('Center') is not None) else (
                                'Collab' if (opp_side and opp_side.zones.get('Collab') is not None) else None
                            )
                            for art_i in sorted(host.arts.keys()):
                                eff_cost_code = fx.effective_art_cost(game, engine_side, zone, art_i)
                                eff_cost_lbl = _format_cost_code(eff_cost_code, lang)
                                printed_cost_code = host.arts[art_i].get('cost', '')
                                base_d = int(host.arts[art_i].get('damage', 0) or 0)
                                prev_d = base_d
                                weak_d = 0
                                rand_d = False
                                bdown = ''
                                if preview_fn is not None and opp_tgt is not None:
                                    base_d, prev_d, weak_d, rand_d, bdown = preview_fn(
                                        engine_side, opp_side, zone, opp_tgt, art_i
                                    )
                                live_arts.append(dict(
                                    artIndex=art_i,
                                    baseDamage=base_d,
                                    previewDamage=prev_d,
                                    weaknessBonus=weak_d,
                                    hasRandomBonus=rand_d,
                                    damageBreakdown=bdown,
                                    effectiveCost=eff_cost_lbl,
                                    costModified=(eff_cost_code != printed_cost_code),
                                    costDelta=(len(eff_cost_code) - len(printed_cost_code)),
                                ))
            item.update(number=c.get('card_number',''), hidden=c.get('face_down',False),
                        rested=c.get('rested',False), hp=c.get('hp',0), damage=c.get('damage',0),
                        attackBonus=atk_bonus, lockedRest=locked_rest, chickenArmed=chicken_armed,
                        attachments=[a.get('card_number','') for a in c.get('attached',[])],
                        supportAttachments=sup_atts, liveArts=live_arts)
        slots.append(item)
    oshi_used = bool(fx and engine_side is not None and engine_side is game.active_player and fx.normal_used)
    sp_used = bool(fx and engine_side is not None and engine_side.player_id in fx.sp_used)
    limited_used = bool(fx and engine_side is not None and engine_side is game.active_player and fx.limited)
    return dict(oshi=side['oshi'], hand=[c['card_number'] for c in side['hand'] or []],
                count=side['hand_count'], deck=side['deck_count'], cheer=side['cheer_deck_count'],
                life=side['life_count'], power=side['holopower_count'], archive=side['archive'],
                oshiUsed=oshi_used, spUsed=sp_used, limitedUsed=limited_used, slots=slots)


def _format_ability_slot(ability, lang='en'):
    return format_ability_slot(ability, lang)


def event_line(e, names, deck_names=DECK_NAMES, lang='en'):
    return format_event_line(e, names, deck_names, lang)

class Match:
    def __init__(self, seed, names, paced=False, human='A', policy='cheer', human_deck=None, bot_deck=None, lang='en', names_by_lang=None):
        if human not in DECK_NAMES:
            raise ValueError('Choose seat A or seat B.')
        self.lang = normalize_lang(lang)
        self.names_by_lang = names_by_lang or {'en': names}
        self.human=human
        self.bot='B' if human=='A' else 'A'
        self.paced=paced
        self.bot_message=""
        self.board_events = []
        self.names = self.names_by_lang.get(self.lang) or names
        self.seed=seed

        s01_cat, all_cats, all_decks = load_all_decks()
        extra_cats = [c for c in all_cats if c is not s01_cat]
        if human_deck is None and bot_deck is None:
            deck_a = 'start01_sora'
            deck_b = 'start01_azki'
            self.human_deck = deck_a if human == 'A' else deck_b
            self.bot_deck = deck_b if human == 'A' else deck_a
            self.game, catalog = make_game(seed, rules_mode='start01')
            self.deck_names = dict(DECK_NAMES)
            is_start01_pair = True
        else:
            self.human_deck = human_deck or ('start01_sora' if human == 'A' else 'start01_azki')
            self.bot_deck = bot_deck or ('start01_azki' if human == 'A' else 'start01_sora')
            if self.human_deck not in all_decks:
                raise ValueError(f'Unknown human deck: {self.human_deck}')
            if self.bot_deck not in all_decks:
                raise ValueError(f'Unknown bot deck: {self.bot_deck}')
            deck_a = self.human_deck if human == 'A' else self.bot_deck
            deck_b = self.bot_deck if human == 'A' else self.human_deck
            is_start01_pair = (deck_a == 'start01_sora' and deck_b == 'start01_azki')
            if is_start01_pair:
                self.game, catalog = make_game(seed, rules_mode='start01')
                self.deck_names = dict(DECK_NAMES)
            else:
                def _build_side(pid, slug):
                    cat, doc = all_decks[slug]
                    oshi, main, cheers, valid, errs = validate_and_prepare_deck(doc, catalog=cat)
                    if not valid:
                        raise ValueError(f'Invalid deck {slug}: {errs}')
                    return PlayerSide(pid, SHORT_DECK_NAMES.get(slug, doc.get('name', slug)), oshi, main, cheers)
                side_a = _build_side('A', deck_a)
                side_b = _build_side('B', deck_b)
                name_a = side_a.name
                name_b = side_b.name
                if name_a == name_b:
                    name_a = f'{name_a} (You)' if human == 'A' else f'{name_a} (Bot)'
                    name_b = f'{name_b} (You)' if human == 'B' else f'{name_b} (Bot)'
                self.deck_names = {'A': name_a, 'B': name_b}
                rules_mode = 'start01' if (deck_a.startswith('start01_') and deck_b.startswith('start01_')) else 'full'
                self.game = Game(side_a, side_b, seed=seed, rules_mode=rules_mode)
                catalog = s01_cat

        self.deck_slugs = {'A': deck_a, 'B': deck_b}
        self._refresh_localized_names()

        policies = {
            'cheer': CheerPolicy, 'collab': CollabPolicy, 'coordinated': CoordinatedPolicy,
            'life': LifePolicy, 'defense': DefensivePolicy, 'bloom': BloomPolicy,
            'limited': LimitedPolicy, 'transfer': SoraTransferPolicy, 'sp': SPPolicy,
            'azki': AzkiPolicy, 'ppo': PPOPolicy, 'ppo_v2': PPOV2Policy, 'heuristic': GenericHeuristicPolicy,
        }
        if policy not in policies:
            raise ValueError('Unknown bot policy')
        if policy == 'ppo_v2':
            try:
                self.policy = PPOV2Policy(catalog, extra_catalogs=extra_cats)
            except FileNotFoundError:
                self.policy = GenericHeuristicPolicy(catalog, extra_catalogs=extra_cats)
        elif policy == 'heuristic' or not is_start01_pair:
            # Non-Start01 decks use either HolobotNet-v2 Transformer (above) or GenericHeuristicPolicy
            self.policy = GenericHeuristicPolicy(catalog, extra_catalogs=extra_cats)
        else:
            self.policy = policies[policy](catalog)
        self.scores = getattr(self.policy, 'scores', {})
        self.bot_reasons = {}
        self.version = 0
        self.draft = None
        self.bot_steps = 0
        self.ai_win_rate = -1.0
        self.game.start()
        self.advance()

    def _refresh_localized_names(self):
        self.names = self.names_by_lang.get(self.lang) or self.names_by_lang.get('en') or self.names
        slug_a = self.deck_slugs['A']
        slug_b = self.deck_slugs['B']
        name_a = short_deck_name(slug_a, slug_a, self.lang)
        name_b = short_deck_name(slug_b, slug_b, self.lang)
        if name_a == name_b:
            name_a = name_a + mirror_suffix(self.human == 'A', self.lang)
            name_b = name_b + mirror_suffix(self.human == 'B', self.lang)
        self.deck_names = {'A': name_a, 'B': name_b}

    def set_lang(self, lang):
        self.lang = normalize_lang(lang)
        self._refresh_localized_names()
        self.board_events = []
        return self.snapshot()

    def apply_table_action(self, pid, action):
        start = len(self.game.public_events)
        # Capture pre-action card numbers & pile counts for accurate movement animations
        pre_zones = {
            p_id: {z: (c.number if c else '') for z, c in side.zones.items()}
            for p_id, side in self.game.players.items()
        }
        pre_cheer_len = {p_id: len(side.cheer_deck) for p_id, side in self.game.players.items()}
        pre_hp_len = {p_id: len(side.holopower) for p_id, side in self.game.players.items()}
        pre_deck_len = {p_id: len(side.deck) for p_id, side in self.game.players.items()}
        played_support_num = ''
        if action.get('type') == 'play_support' and action.get('card_id') is not None:
            s_card = next((c for c in self.game.players[pid].hand if c.id == action['card_id']), None)
            if s_card is not None:
                played_support_num = s_card.number

        self.game.apply_action(pid, action)
        if not self.paced:
            return
        for event in self.game.public_events[start:]:
            kind = event['type']
            actor_id = event.get('player_id', pid)
            actor = 'own/' if actor_id == self.human else 'opponent/'
            opp = 'opponent/' if actor_id == self.human else 'own/'

            if kind == 'attack':
                defender = 'own/' if event['target_player'] == self.human else 'opponent/'
                self.board_events.append(dict(kind='attack', source=actor + event['source'],
                    target=defender + event['target'], damage=event['damage'], art=event['art_index'] + 1))
            elif kind in ('life_attached', 'cheer_attached', 'effect_cheer'):
                origin = 'Life' if kind == 'life_attached' else 'Cheer'
                if kind == 'effect_cheer':
                    step = action.get('step')
                    if step == 'reattach':
                        origin = action['source']
                    elif step in ('green_cheer', 'paint', 'recover_cheer'):
                        if len(self.game.players[actor_id].cheer_deck) < pre_cheer_len.get(actor_id, 0):
                            origin = 'Cheer'
                        else:
                            origin = 'Archive'
                self.board_events.append(dict(kind='cheer', source=actor + origin,
                    target=actor + event['zone'], number=event['card_number']))
            elif kind in ('hand_step_draw', 'effect_draw', 'deck_to_hand_hidden', 'holopower_to_hand'):
                cnt = int(event.get('count', 1) or 1)
                if cnt > 0:
                    num = ''
                    if actor_id == self.human:
                        h_cards = self.game.players[self.human].hand
                        if h_cards:
                            num = h_cards[-1].number
                    src_pile = 'Power' if kind == 'holopower_to_hand' else 'Deck'
                    self.board_events.append(dict(kind='draw', source=actor + src_pile,
                        target=actor + 'Hand', number=num, damage=cnt))
            elif kind == 'holopower_added':
                cnt = int(event.get('count', 1) or 1)
                if cnt > 0:
                    self.board_events.append(dict(kind='holopower', source=actor + 'Deck',
                        target=actor + 'Power', number='', damage=cnt))
            elif kind == 'revealed_to_hand':
                step = action.get('step', '')
                if step == 'look_power':
                    origin = 'Power'
                elif step == 'paint':
                    origin = 'Archive'
                elif len(self.game.players[actor_id].deck) < pre_deck_len.get(actor_id, 0):
                    origin = 'Deck'
                elif len(self.game.players[actor_id].holopower) < pre_hp_len.get(actor_id, 0):
                    origin = 'Power'
                else:
                    origin = 'Archive'
                self.board_events.append(dict(kind='reveal', source=actor + origin,
                    target=actor + 'Hand', number=event.get('card_number', ''), damage=1))
            elif kind == 'cards_revealed':
                for cnum in event.get('cards', ()):
                    self.board_events.append(dict(kind='reveal', source=actor + 'Deck',
                        target=actor + 'Deck', number=cnum, damage=1))
            elif kind == 'hand_returned_to_deck_top':
                self.board_events.append(dict(kind='reveal', source=actor + 'Hand',
                    target=actor + 'Deck', number=event.get('card_number', ''), damage=1))
            elif kind == 'member_deployed':
                src_zone = 'Deck' if action.get('type') == 'effect_choice' else 'Hand'
                self.board_events.append(dict(kind='deploy', source=actor + src_zone,
                    target=actor + event['zone'], number=event.get('card_number', '')))
            elif kind == 'member_bloomed':
                self.board_events.append(dict(kind='bloom', source=actor + 'Hand',
                    target=actor + event['zone'], number=event.get('card_number', '')))
            elif kind == 'support_attached':
                src_zone = 'Archive' if action.get('step') == 'recover_cheer' else 'Hand'
                self.board_events.append(dict(kind='deploy', source=actor + src_zone,
                    target=actor + event['zone'], number=event.get('card_number', '')))
            elif kind == 'effect_started' and action.get('type') == 'play_support':
                num = played_support_num or str(event.get('effect_id', '')).split('.')[0]
                self.board_events.append(dict(kind='support', source=actor + 'Hand',
                    target=actor + 'Archive', number=num))
            elif kind == 'collab':
                src_z = event.get('source', '')
                num = event.get('card_number') or pre_zones.get(actor_id, {}).get(src_z, '')
                if src_z:
                    self.board_events.append(dict(kind='move', source=actor + src_z,
                        target=actor + 'Collab', number=num))
            elif kind in ('collab_returned_rested', 'collab_moved_back'):
                dst_z = event.get('zone', '')
                num = pre_zones.get(actor_id, {}).get('Collab', '')
                if dst_z:
                    self.board_events.append(dict(kind='move', source=actor + 'Collab',
                        target=actor + dst_z, number=num))
            elif kind == 'center_promoted':
                src_z = event.get('source', '')
                num = event.get('card_number') or pre_zones.get(actor_id, {}).get(src_z, '')
                if src_z:
                    self.board_events.append(dict(kind='move', source=actor + src_z,
                        target=actor + 'Center', number=num))
            elif kind == 'baton_pass':
                dst_z = event.get('zone', '')
                num = pre_zones.get(actor_id, {}).get(dst_z, '')
                if dst_z:
                    self.board_events.append(dict(kind='swap', source=actor + dst_z,
                        target=actor + 'Center', number=num))
            elif kind == 'oshi_swap':
                back_z = event.get('back', '')
                opp_id = 'B' if actor_id == 'A' else 'A'
                num = pre_zones.get(opp_id, {}).get(back_z, '')
                if back_z:
                    self.board_events.append(dict(kind='swap', source=opp + back_z,
                        target=opp + 'Center', number=num))
            elif kind == 'member_down':
                down_z = event.get('zone', '')
                num = event.get('card_number') or pre_zones.get(actor_id, {}).get(down_z, '')
                if down_z:
                    self.board_events.append(dict(kind='down', source=actor + down_z,
                        target=actor + 'Archive', number=num))
            elif kind == 'effect_damage':
                defender = 'own/' if event.get('target_player') == self.human else 'opponent/'
                tgt_z = event.get('zone', '')
                if tgt_z:
                    self.board_events.append(dict(kind='effect_damage', source=actor + 'Center',
                        target=defender + tgt_z, number=event.get('target_card', ''),
                        damage=int(event.get('damage', 0) or 0)))
            elif kind == 'hp_healed':
                heal_z = event.get('zone', '')
                amt = int(event.get('amount', 0) or 0)
                if heal_z and amt > 0:
                    self.board_events.append(dict(kind='heal', source=actor + heal_z,
                        target=actor + heal_z, number=event.get('card_number', ''), damage=amt))
            elif kind == 'die_roll':
                self.board_events.append(dict(kind='die_roll', source=actor + 'Oshi',
                    target=actor + 'Center', number='', damage=int(event.get('rolled', 0) or 0),
                    art=int(event.get('result', 0) or 0)))
            elif kind == 'deck_milled':
                self.board_events.append(dict(kind='mill', source=actor + 'Deck',
                    target=actor + 'Archive', number=event.get('card_number', ''), damage=1))
            elif kind == 'forced_mulligan_redraw':
                cnt = int(event.get('forced_redraws', event.get('mulligan_count', 1)) or 1)
                self.board_events.append(dict(kind='forced_mulligan', source=actor + 'Hand',
                    target=actor + 'Deck', number='', damage=cnt, art=1))
            elif kind == 'voluntary_mulligan_decision' and event.get('redraw'):
                self.board_events.append(dict(kind='forced_mulligan', source=actor + 'Hand',
                    target=actor + 'Deck', number='', damage=1, art=0))
            elif kind in ('mulligan_penalty', 'hand_returned_to_deck_bottom'):
                rcnt = int(event.get('count', len(event.get('cards', ())) or 1) or 1)
                if rcnt > 0:
                    self.board_events.append(dict(kind='return_to_deck', source=actor + 'Hand',
                        target=actor + 'Deck', number='', damage=rcnt))
            elif kind == 'holopower_archived':
                cards_list = event.get('cards') or ()
                if cards_list:
                    self.board_events.append(dict(kind='mill', source=actor + 'Power',
                        target=actor + 'Archive', number=cards_list[-1], damage=len(cards_list)))

    def apply_bot_choice(self, options):
        action, reason = self.policy.choose(self.game.observation_for(self.bot), options)
        wr = getattr(self.policy, 'last_win_rate', None)
        if wr is not None:
            self.ai_win_rate = round(float(wr), 1)
        start = len(self.game.public_events)
        self.apply_table_action(self.bot, action)
        self.bot_steps += 1
        if reason:
            # Attach the public rationale to this exact event, including in an unpaced match.
            trigger = {'attach_cheer':('cheer_attached',), 'collab':('collab',),
                       'attack':('attack','effect_started'), 'sp_oshi_skill':('oshi_skill_used',),
                       'oshi_skill':('oshi_skill_used',), 'reattach':('effect_cheer',), 'play_support':('effect_started',), 'search':('revealed_to_hand',), 'bloom':('member_bloomed',), 'baton_pass':('baton_pass',), 'roll':('die_roll',), 'swap':('oshi_swap',)}.get(action.get('step',action['type']), ())
            for i in range(start, len(self.game.public_events)):
                if self.game.public_events[i]['type'] in trigger:
                    self.bot_reasons[i] = reason
                    break

    def public_lines(self, events, start=0):
        lines = []
        for i in range(start, len(events)):
            ev = events[i]
            if ev['type'] == 'effect_resolved':
                continue
            if ev['type'] == 'mulligan_penalty' and int(ev.get('count', 0) or 0) == 0:
                continue
            lines.append(event_line(ev, self.names, self.deck_names, self.lang))
            if i in self.bot_reasons:
                lines.append(self.bot_reasons[i])
        return lines

    def advance(self):
        while not self.game.game_over:
            pid=self.game.current_player_id
            options=self.game.legal_actions(pid)
            if pid==self.bot:
                if self.paced:
                    break
                self.apply_bot_choice(options)
                continue
            elif len(options)==1 and options[0]['type'] in ('draw_step','reset_step','reveal_cheer','end_turn'):
                action=options[0]
            elif options[0]['type']=='choose_penalty' and options[0]['count']==0:
                action=dict(type='choose_penalty',ordered_card_ids=[])
            else:
                break
            self.apply_table_action(pid,action)

    def tick(self, version):
        if version != self.version or self.game.game_over or self.game.current_player_id != self.bot:
            raise ValueError('Stale bot step')
        start=len(self.game.public_events)
        options=self.game.legal_actions(self.bot)
        self.board_events = []
        self.apply_bot_choice(options)
        # Only describe public events. Private card numbers and private selections stay in Python.
        lines=self.public_lines(self.game.public_events, start)
        self.bot_message='  •  '.join(lines) or format_bot_resolving(self.deck_names[self.bot], self.lang)
        self.advance()
        self.version+=1
        return self.snapshot()

    def zone_label(self, zone, owner):
        return format_zone_owner_label(zone, self.view['players'][owner]['zones'], self.names, self.lang)

    def prepare(self):
        self.view=self.game.observation_for(self.human)
        side=self.view['players'][self.human]
        self.hand_keys = {c['card_id']: f'hand/{i}' for i, c in enumerate(side['hand'])}
        self.ids={c['card_id']:c['card_number'] for c in side['hand']}
        for c in side['zones'].values():
            if c:
                self.ids.update({a['card_id']:a['card_number'] for a in c.get('attached',[]) if a.get('card_id') is not None})
        self.legal=self.game.legal_actions(self.human)
        self.commands=[]
        self.buttons=[]

    def table_cards(self, action):
        # Keys describe locations in the human observation for this decision only.
        kind = action.get('step', action['type'])
        zone = action.get('zone')
        if kind == 'attack':
            return ['own/' + action['source'], 'opponent/' + action['target']]
        if kind == 'reattach':
            out_k = []
            if action.get('source'):
                out_k.append('own/' + action['source'])
            if zone:
                out_k.append('own/' + zone)
            return list(dict.fromkeys(out_k))
        if kind == 'baton_pass':
            return ['own/Center', 'own/' + zone]
        if kind == 'swap':
            return ['opponent/' + zone] if zone else []
        if kind in ('oshi_skill', 'sp_oshi_skill', 'stage_skill'):
            return ['own/Oshi']
        if kind == 'move_back':
            return ['own/Collab']
        keys = []
        hand_key = self.hand_keys.get(action.get('card_id'))
        if hand_key:
            keys.append(hand_key)
        if action.get('source'):
            keys.append('own/' + action['source'])
        if zone and self.view['players'][self.human]['zones'].get(zone):
            keys.append('own/' + zone)
        return keys

    def _preview_art_for_sides(self, side, opp, src, tgt, art_idx):
        """Read-only expected Art damage preview (base + buffs + deterministic Art self-buffs + Color Weakness - shields)."""
        attacker = side.zones.get(src)
        defender = opp.zones.get(tgt)
        if attacker is None or defender is None or art_idx >= len(attacker.arts):
            return 0, 0, 0, False, ''

        art = attacker.arts[art_idx]
        base = int(art.get('damage', 0) or 0)
        with_adv = art_damage(art, defender)
        weak_bonus = with_adv - base

        stage_mod = 0
        art_self_bonus = 0
        art_self_label = ''
        has_random = False

        fx = self.game.effects
        if fx is not None:
            stage_mod = fx.compute_attack_modifier(self.game, side, src, opp, tgt, art_idx)
            eids = list(art.get('effect_ids') or ())
            eid = eids[0] if eids else ''
            if eid == 'hSD01-011.art.2':  # Sympathy: +50 if AZKi on stage
                if any(m and m.has_name('AZKi') for m in side.zones.values()):
                    art_self_bonus += 50
                    art_self_label = format_art_self_label('sympathy', 0, self.lang)
            elif eid == 'hBP08-039.art.1':  # Mococo 2nd: +20 per Blue Cheer on self
                blue_cnt = sum(1 for c in attacker.attached if c.cardType == 'Cheer' and 'Blue' in fx.effective_cheer_colors(side, attacker, c))
                if blue_cnt > 0:
                    art_self_bonus += 20 * blue_cnt
                    art_self_label = format_art_self_label('blue_cheer', blue_cnt, self.lang)
            elif eid == 'hBP08-057.art.1':  # Fuwawa 1st: +20 if Red Cheer on self
                if any(c.cardType == 'Cheer' and 'Red' in fx.effective_cheer_colors(side, attacker, c) for c in attacker.attached):
                    art_self_bonus += 20
                    art_self_label = format_art_self_label('red_cheer', 0, self.lang)
            elif eid == 'hBP08-059.art.1':  # Fuwawa 2nd: +50 if Mococo used Art this turn
                if 'モココ・アビスガード' in fx.art_used_names or 'Mococo Abyssgard' in fx.art_used_names:
                    art_self_bonus += 50
                    art_self_label = format_art_self_label('mococo_art', 0, self.lang)
            elif eid == 'hBP08-014.art.1':  # IRyS 2nd: +20 per Purple Cheer on self
                p_cnt = sum(1 for c in attacker.attached if c.cardType == 'Cheer' and 'Purple' in fx.effective_cheer_colors(side, attacker, c))
                if p_cnt > 0:
                    art_self_bonus += 20 * p_cnt
                    art_self_label = format_art_self_label('purple_cheer', p_cnt, self.lang)
            elif eid == 'hBP09-064.art.1':  # Vivi Debut: +20 if opp hand >= 4
                if len(opp.hand) >= 4:
                    art_self_bonus += 20
                    art_self_label = format_art_self_label('opp_hand_ge', 4, self.lang)
            elif eid == 'hBP10-068.art.1':  # Vivi Buzz: +50 if opp hand >= 7
                if len(opp.hand) >= 7:
                    art_self_bonus += 50
                    art_self_label = format_art_self_label('opp_hand_ge', 7, self.lang)
            elif eid == 'hBP09-070.art.1':  # Vivi 2nd: +70 / +100 if opp hand >= 7 / 10
                if len(opp.hand) >= 10:
                    art_self_bonus += 100
                    art_self_label = format_art_self_label('opp_hand_ge', 10, self.lang)
                elif len(opp.hand) >= 7:
                    art_self_bonus += 70
                    art_self_label = format_art_self_label('opp_hand_ge', 7, self.lang)
            elif eid == 'hSD10-009.art.1':  # Vivi 2nd SD10: +10 per opp hand
                if opp.hand:
                    art_self_bonus += 10 * len(opp.hand)
                    art_self_label = format_art_self_label('opp_hand_cnt', len(opp.hand), self.lang)
            elif eid in ('hSD01-013.art.1', 'hSD01-011.art.1', 'hBP09-083.art.1', 'hBP07-028.art.1', 'hBP09-035.art.1', 'hBP10-051.art.1'):
                has_random = True

        total = max(0, base + weak_bonus + stage_mod + art_self_bonus)
        if art_self_bonus == 0 and stage_mod == 0 and weak_bonus == 0 and not has_random:
            return base, total, weak_bonus, has_random, ''
        breakdown = format_damage_breakdown(
            base, art_self_bonus, art_self_label, stage_mod, weak_bonus, total, has_random, self.lang
        )
        return base, total, weak_bonus, has_random, breakdown

    def preview_attack_damage(self, action):
        side = self.game.players[self.human]
        opp_id = 'B' if self.human == 'A' else 'A'
        opp = self.game.players[opp_id]
        return self._preview_art_for_sides(side, opp, action.get('source'), action.get('target'), action.get('art_index', 0))

    def button(self,label,cmd,number='',cards=()):
        akind = cmd[1].get('step', cmd[1]['type']) if cmd[0] == 'action' else cmd[0]
        option = dict(label=label, number=number, cards=list(cards), actionKind=akind)
        if cmd[0] == "cancel":
            option["cancelSelection"] = True
        if cmd[0] == 'action' and cmd[1]['type'] == 'sp_oshi_skill':
            option['spSkill'] = True
        if cmd[0] == 'action' and cmd[1]['type'] == 'attack':
            option['art'] = cmd[1]['art_index'] + 1
            base_d, prev_d, weak_d, rand_d, bdown = self.preview_attack_damage(cmd[1])
            option['baseDamage'] = base_d
            option['previewDamage'] = prev_d
            option['weaknessBonus'] = weak_d
            option['hasRandomBonus'] = rand_d
            option['damageBreakdown'] = bdown
        if cmd[0] == 'action':
            action=cmd[1]
            if action['type'] in ('end_main','end_performance'):
                option['phaseEnd']=action['type']
            if action.get('step')=='look_and_order':
                option['inspect']=True
        self.buttons.append(option)
        self.commands.append(cmd)

    def label(self,a):
        kind=a.get('step',a['type'])
        number=a.get('card_number') or self.ids.get(a.get('card_id'),'') or self.ids.get(a.get('cheer_id'),'')
        name=self.names.get(number,number)
        special = format_special_action_label(kind, a, self.human, self.deck_names[self.bot], self.lang)
        if special is not None:
            return special, ''
        lang_labels = LABELS_BY_LANG.get(self.lang, LABELS)
        label=lang_labels.get(kind,words(kind))
        if number:
            label+=f' {name} ({number})'
        if 'source' in a:
            label+=' · '+self.zone_label(a['source'],self.human)
        if 'cheer_id' in a:
            cheer_word = {'en': 'Cheer', 'ja': 'エール', 'zh_tw': '應援'}.get(self.lang, 'Cheer')
            label+=' · '+self.names.get(self.ids.get(a['cheer_id']),cheer_word)+' #'+str(a['cheer_id'])
        if 'art_index' in a:
            art_word = {'en': 'Art', 'ja': 'アーツ', 'zh_tw': '藝能'}.get(self.lang, 'Art')
            label+=f" {art_word} {a['art_index']+1} → {self.zone_label(a['target'], self.bot)}"
        if a.get('zone'):
            label+=' → '+self.zone_label(a['zone'],self.bot if kind=='swap' else self.human)
        return label,number

    def draft_options(self):
        d=self.draft
        a=d['action']
        mode=d['mode']
        def offer_id(cid,verb):
            num=self.ids[cid]
            key = pick_keys.get(cid)
            self.button(f'{verb} {self.names.get(num,num)} ({num}) · #{cid}', ('pick',cid), num,
                        [key] if key else [])
        pick_keys = self.hand_keys if mode == 'choose_penalty' else {}
        top_order_eids = ('hBP07-003.sp_oshi', 'hBP07-023.collab', 'hBP07-098.ability.1')
        cur_eid = (self.view.get('pending_choice') or {}).get('effect_id', '')
        is_top = cur_eid in top_order_eids
        if mode in ('take','bottom'):
            looked=[c['card_id'] for c in a['looked']]
            pick_keys = {cid: f'inspected/{i}' for i, cid in enumerate(looked)}
            self.ids.update({c['card_id']:c['card_number'] for c in a['looked']})
            left=[cid for cid in looked if cid not in d['take']+d['bottom']]
            ds = format_draft_strings(mode, a, d, is_top, len(left), self.lang)
            if mode=='take':
                for cid in left:
                    if cid in a['eligible'] and len(d['take'])<a['max_take']:
                        offer_id(cid, ds['verb'])
                self.button(ds['done_btn'],('order',None))
                prompt=ds['prompt']
            else:
                for cid in left:
                    offer_id(cid, ds['verb'])
                self.button(ds['done_btn'], ('finish', left))
                prompt = ds['prompt']
        else:
            cost=a['count'] if mode=='choose_penalty' else a['cost']
            ids=a['candidate_card_ids'] if mode=='choose_penalty' else a['candidate_cheer_ids']
            ds = format_draft_strings(mode, a, d, False, 0, self.lang)
            if len(d['take'])==cost:
                self.button(ds['confirm_btn'],('finish',[]))
            else:
                for cid in ids:
                    if cid not in d['take']:
                        offer_id(cid, ds['verb'])
            prompt=ds['prompt']
        if mode != 'choose_penalty' or len(d['take']) > 0:
            self.button(ds['cancel_btn'],('cancel',None))
        return prompt

    def build_log_entries(self, events):
        """Build Shadowverse: Worlds Beyond style structured timeline entries grouped by turn."""
        entries = []
        cur_turn = 0
        cur_owner = 'system'
        skip_kinds = {
            'rules_profile', 'effect_resolved', 'choose_first_player',
            'setup_member_revealed', 'cheer_revealed', 'life_revealed',
            'main_completed', 'performance_completed', 'turn_ended',
        }
        badge_map = {
            'en': {
                'attack': 'ATTACK', 'effect_damage': 'DMG', 'member_down': 'DOWN',
                'member_deployed': 'DEPLOY', 'member_bloomed': 'BLOOM', 'collab': 'COLLAB',
                'support_attached': 'ATTACH', 'effect_started': 'EFFECT', 'oshi_skill_used': 'OSHI',
                'cheer_attached': 'CHEER', 'effect_cheer': 'CHEER', 'life_attached': 'LIFE',
                'hand_step_draw': 'DRAW', 'effect_draw': 'DRAW', 'deck_to_hand_hidden': 'DRAW',
                'revealed_to_hand': 'REVEAL', 'cards_revealed': 'REVEAL', 'hp_healed': 'HEAL',
                'baton_pass': 'BATON', 'oshi_swap': 'SWAP', 'holopower_added': 'POWER',
                'holopower_archived': 'POWER', 'holopower_to_hand': 'POWER', 'deck_milled': 'MILL',
                'voluntary_mulligan_decision': 'MULLIGAN', 'forced_mulligan_redraw': 'MULLIGAN',
                'mulligan_penalty': 'RETURN', 'hand_returned_to_deck_bottom': 'RETURN',
                'cards_returned_to_deck': 'RETURN', 'archive_to_hand': 'RECOVER',
                'cheer_reattached': 'CHEER', 'cheer_archived': 'ARCHIVE', 'member_moved': 'MOVE',
                'support_returned_to_hand': 'RETURN',
                'first_player_selected': 'ORDER', 'center_promoted': 'CENTER', 'die_roll': 'DICE',
                'game_over': 'FINISH',
            },
            'ja': {
                'attack': 'アーツ', 'effect_damage': 'ダメージ', 'member_down': 'ダウン',
                'member_deployed': '登場', 'member_bloomed': 'ブルーム', 'collab': 'コラボ',
                'support_attached': '装備', 'effect_started': '効果', 'oshi_skill_used': '推しスキル',
                'cheer_attached': 'エール', 'effect_cheer': 'エール', 'life_attached': 'ライフ',
                'hand_step_draw': 'ドロー', 'effect_draw': 'ドロー', 'deck_to_hand_hidden': '手札へ',
                'revealed_to_hand': '公開', 'cards_revealed': '公開', 'hp_healed': '回復',
                'baton_pass': 'バトン', 'oshi_swap': '交代', 'holopower_added': 'ホロパワー',
                'holopower_archived': 'ホロパワー', 'holopower_to_hand': 'ホロパワー', 'deck_milled': '破棄',
                'voluntary_mulligan_decision': 'マリガン', 'forced_mulligan_redraw': 'マリガン',
                'mulligan_penalty': '山札戻し', 'hand_returned_to_deck_bottom': '山札戻し',
                'cards_returned_to_deck': '山札戻し', 'archive_to_hand': '回収',
                'cheer_reattached': 'エール', 'cheer_archived': '破棄', 'member_moved': '移動',
                'support_returned_to_hand': '手札戻し',
                'first_player_selected': '先攻決定', 'center_promoted': 'センター', 'die_roll': 'ダイス',
                'game_over': '決着',
            },
            'zh_tw': {
                'attack': '藝能', 'effect_damage': '傷害', 'member_down': '擊倒',
                'member_deployed': '登場', 'member_bloomed': '綻放', 'collab': '聯動',
                'support_attached': '裝備', 'effect_started': '效果', 'oshi_skill_used': '主推技能',
                'cheer_attached': '應援', 'effect_cheer': '應援', 'life_attached': '生命',
                'hand_step_draw': '抽牌', 'effect_draw': '抽牌', 'deck_to_hand_hidden': '入手',
                'revealed_to_hand': '公開', 'cards_revealed': '公開', 'hp_healed': '回復',
                'baton_pass': '交棒', 'oshi_swap': '替換', 'holopower_added': '力量',
                'holopower_archived': '力量', 'holopower_to_hand': '力量', 'deck_milled': '棄牌',
                'voluntary_mulligan_decision': '調度', 'forced_mulligan_redraw': '調度',
                'mulligan_penalty': '放回牌組', 'hand_returned_to_deck_bottom': '放回牌組',
                'cards_returned_to_deck': '放回牌組', 'archive_to_hand': '回收',
                'cheer_reattached': '應援', 'cheer_archived': '棄牌', 'member_moved': '移動',
                'support_returned_to_hand': '回手',
                'first_player_selected': '先手決定', 'center_promoted': '中心', 'die_roll': '骰子',
                'game_over': '勝負',
            },
        }
        bmap = badge_map.get(self.lang, badge_map['en'])

        for e in events:
            kind = e.get('type', '')
            pid = e.get('player_id')
            side_str = 'own' if pid == self.human else ('opponent' if pid == self.bot else 'system')
            if kind == 'turn_started':
                cur_turn = int(e.get('turn', cur_turn + 1) or (cur_turn + 1))
                cur_owner = side_str
                continue
            if kind == 'hand_step_draw' and cur_turn == 0:
                cur_turn = 1
                cur_owner = side_str
            if kind in skip_kinds:
                continue
            if kind == 'mulligan_penalty' and int(e.get('count', 0) or 0) == 0:
                continue

            card_num = e.get('card_number') or e.get('attacker') or ''
            target_num = e.get('target_card') or ''
            if not card_num and e.get('effect_id'):
                card_num = str(e['effect_id']).split('.')[0]
            if not card_num and e.get('cards'):
                cseq = e.get('cards') or ()
                if cseq:
                    card_num = cseq[0]
            if not card_num and kind in ('oshi_skill_used', 'holopower_added') and pid in self.game.players:
                card_num = self.game.players[pid].oshi.number

            dmg = int(e.get('damage', 0) or 0)
            if kind == 'hp_healed':
                dmg = int(e.get('amount', 0) or 0)

            title = self.names.get(card_num, '') if card_num else self.deck_names.get(pid, '')
            if kind == 'hand_returned_to_deck_bottom' and self.lang in ('ja', 'zh_tw'):
                who = self.deck_names.get(pid, '')
                cnt = int(e.get('count', 1) or 1)
                detail = f'{who}が手札から {cnt} 枚を山札の下に戻した。' if self.lang == 'ja' else f'{who}將 {cnt} 張手牌放回牌組底端。'
            else:
                detail = event_line(e, self.names, self.deck_names, self.lang)
            badge = bmap.get(kind, words(kind).upper()[:10])
            entries.append(dict(
                turn=cur_turn,
                turnOwner=cur_owner,
                side=side_str,
                kind=kind,
                cardNumber=card_num,
                targetCardNumber=target_num,
                badge=badge,
                title=title or badge,
                detail=detail,
                damage=dmg,
            ))
        return entries[-120:]

    def snapshot(self):
        self.prepare()
        v=self.view
        pending=v.get('pending_choice') or {}
        prompt=format_default_prompt('default', self.lang)
        if self.draft:
            prompt=self.draft_options()
        else:
            empty_back=next((z for z,c in v['players'][self.human]['zones'].items() if z.startswith('Back') and not c),None)
            for a in self.legal:
                if (a['type'] in ('place_back','deploy') or a.get('step')=='move_back') and a.get('zone') and a['zone']!=empty_back:
                    continue
                label,number=self.label(a)
                self.button(label,('action',a),number,self.table_cards(a))
            if pending.get('effect_id'):
                prompt=f"{pending['effect_id']} · {words(pending.get('step'))}"
            elif self.legal:
                prompt=format_default_prompt(self.legal[0]['type'], self.lang)
        pending_card=(v.get('pending_cheer') or {}).get('card_number') or pending.get('card_number')
        revealed_cheer = ''
        if self.legal and not self.draft:
            decision = self.legal[0].get('step', self.legal[0]['type'])
            if decision in ('attach_cheer', 'attach_life'):
                revealed_cheer = pending_card or ''
            elif decision == 'send_top':
                revealed_cheer = next((e['card_number'] for e in reversed(v['public_events'])
                                       if e['type'] == 'effect_cheer_revealed' and e['player_id'] == self.human), '')
        if pending_card:
            prompt+=' '+self.names.get(pending_card,pending_card)
        inspected=[]
        draft_selected=[]
        if self.draft:
            inspected=[c['card_number'] for c in self.draft['action'].get('looked',[])]
            picked_ids = set(self.draft['take'] + self.draft['bottom'])
            if inspected:
                draft_selected = [f'inspected/{i}' for i, c in enumerate(self.draft['action']['looked'])
                                  if c['card_id'] in picked_ids]
            elif self.draft['mode']=='choose_penalty':
                draft_selected = [key for cid,key in self.hand_keys.items() if cid in picked_ids]
            picked=self.draft['bottom'] if self.draft['mode']=='bottom' else self.draft['take']
            if picked:
                prompt+='  '+', '.join(self.names.get(self.ids[cid],self.ids[cid]) for cid in picked)
        self.drop_actions=[]
        drops=[]
        if not self.draft:
            for action in self.legal:
                if action['type'] in ('choose_center','place_back','deploy','bloom','attach_support') or action.get('step') == 'bloom':
                    hand=self.hand_keys.get(action.get('card_id'))
                    if hand:
                        drops.append(dict(hand=hand,zone='own/'+action.get('zone','Center')))
                        self.drop_actions.append(action)
                elif action['type'] == 'play_support' and 'cheer_id' not in action:
                    hand=self.hand_keys.get(action.get('card_id'))
                    if hand:
                        drops.append(dict(hand=hand,zone='own/Playmat'))
                        self.drop_actions.append(action)
        mode=self.draft['mode'] if self.draft else pending.get('step','')
        picker=mode if mode in ('take','bottom','search','look_power','replace_power','paint','green_cheer') and self.legal else ''
        if picker == 'look_power' and not self.draft:
            # Show the full Holo Power pile so the player can inspect non-eligible cards (dimmed) too.
            inspected = [c.number for c in self.game.players[self.human].holopower]
        default_pick_title = {'en': 'Choose a card', 'ja': 'カードを選択', 'zh_tw': '選擇卡牌'}.get(self.lang, 'Choose a card')
        title=self.names.get(pending.get('effect_id','').split('.')[0], default_pick_title)
        ordered=[]
        pick_top_order = False
        if picker=='bottom':
            ids=[card['card_id'] for card in self.draft['action']['looked']]
            ordered=[ids.index(cid) for cid in self.draft['bottom']]
            pick_top_order = pending.get('effect_id', '') in ('hBP07-003.sp_oshi', 'hBP07-023.collab', 'hBP07-098.ability.1')
        banner_card, banner_text = self.build_effect_banner(pending, revealed_cheer)
        if not self.draft and pending.get('effect_id') and banner_text:
            prompt = banner_text
        cheer_transfer = self.build_cheer_transfer(pending)
        winner = v['winner']
        result_str = format_result(winner, self.deck_names, self.lang)
        first_pid = v.get('first_player_id')
        turn_order = 'first' if first_pid == self.human else ('second' if first_pid == self.bot else '')
        setup_lbl = {'en': 'Setup', 'ja': '準備', 'zh_tw': '準備'}.get(self.lang, 'Setup')
        ai_wr = self.ai_win_rate
        if v['game_over']:
            if winner == self.bot:
                ai_wr = 100.0
            elif winner == self.human:
                ai_wr = 0.0
        return dict(drops=drops,picker=picker,pickerTitle=title,pickOrder=ordered,pickTopOrder=pick_top_order,humanName=self.deck_names[self.human],botName=self.deck_names[self.bot],humanDeck=self.human_deck,botDeck=self.bot_deck,decks=serialize_deck_summaries(self.names, self.lang),botPending=not v['game_over'] and v['current_player_id']==self.bot,botMessage=self.bot_message,aiWinRate=ai_wr,inspected=inspected,draftSelected=draft_selected,version=self.version,seed=self.seed,turn=v['current_turn'],phase=words(v['turn_phase'] or v['phase']),
                    active=self.deck_names.get(v['active_player_id'], setup_lbl),firstPlayer=self.deck_names.get(first_pid,''),turnOrder=turn_order,gameOver=v['game_over'],
                    result=result_str,
                    reason=format_end_reason(v['end_reason'], self.lang),botSteps=self.bot_steps,prompt=prompt,options=self.buttons,
                    effectBannerCard=banner_card,effectBannerText=banner_text,cheerTransfer=cheer_transfer,
                    boardEvents=list(self.board_events),revealedCheer=revealed_cheer,
                    human=side_view(v['players'][self.human], self.game.players[self.human], self.names, self.game, self._preview_art_for_sides, self.lang),
                    bot=side_view(v['players'][self.bot], self.game.players[self.bot], self.names, self.game, self._preview_art_for_sides, self.lang),
                    log=self.public_lines(v['public_events'])[-50:],
                    logEntries=self.build_log_entries(v['public_events']))

    def build_effect_banner(self, pending, revealed_cheer):
        if self.lang != 'en':
            return format_effect_banner_localized(self, pending, revealed_cheer, self.lang)
        if self.game.game_over or self.game.current_player_id != self.human or not self.legal:
            return '', ''
        if self.draft:
            mode = self.draft['mode']
            if mode == 'baton_pass':
                need = self.draft['action'].get('cost', 1)
                have = len(self.draft['take'])
                return '', f'Baton Pass Cost — Select {need} Cheer to archive ({have}/{need})'
            if mode == 'choose_penalty':
                need = self.draft['action'].get('count', 1)
                have = len(self.draft['take'])
                return '', f'Forced Mulligan (×{need}, no Debut) — Click {need} hand card(s) to return ({have}/{need})'
            return '', ''

        eid = pending.get('effect_id', '')
        step = pending.get('step', '')
        if eid:
            card_id = eid.split('.')[0]
            cname = self.names.get(card_id, card_id)
            trig = eid.split('.')[1] if '.' in eid else ''
            trig_lbl = {'bloom': 'Bloom', 'collab': 'Collab', 'art': 'Art', 'oshi': 'Oshi Skill',
                        'sp': 'SP Skill', 'ability': 'Effect', 'gift': 'Gift'}.get(trig, words(trig))
            specific = {
                ('hBP08-037.bloom', 'swap'): f'{cname} (Bloom) — Click 1 glowing opponent Holomem to deal 20 damage',
                ('hBP08-039.art.1', 'reattach'): f'{cname} (Art) — Transfer Blue Cheers to 1 Fuwawa',
                ('hBP08-057.collab', 'reattach'): f'{cname} (Collab) — Transfer stage Cheers to 1 Mococo',
                ('hBP08-059.art.1', 'reattach'): f'{cname} (Art) — Transfer Red Cheers to 1 Mococo',
                ('hBP01-108.ability.1', 'swap'): f'{cname} — Click 1 opponent Back Holomem to swap with Center',
                ('hSD01-001.sp', 'swap'): f'{cname} (SP Skill) — Click 1 opponent Back Holomem to swap with Center',
                ('hSD01-001.oshi', 'reattach'): f'{cname} (Oshi Skill) — Transfer 1 Cheer between Holomems',
                ('hSD12-014.collab', 'green_target'): f'{cname} (Collab) — Click 1 Back Debut to return to deck bottom (or Skip)',
                ('hSD12-013.collab', 'green_target'): f'{cname} (Collab) — Click 1 Back Debut to return to deck bottom (or Skip)',
                ('hBP08-012.bloom', 'reattach'): f'{cname} (Bloom) — Click a Holomem to return 1 Cheer to Cheer Deck (or Skip)',
                ('hBP08-003.oshi', 'paint'): f'{cname} (Oshi Skill) — Return 1 #Advent Holomem from Archive to hand',
                ('hBP08-003.oshi', 'recover_cheer'): f'{cname} (Oshi) — Click a glowing #Advent Holomem to attach Archive Cheer',
                ('hBP08-034.collab', 'search'): f'{cname} (Collab) — Search Deck for 1 Debut Fuwawa & 1 Debut Mococo to deploy',
                ('hBP03-038.bloom', 'search'): f'{cname} (Bloom) — Search Deck for 1 1st Fuwawa Abyssgard to hand',
                ('hBP08-039.bloom', 'green_target'): f'{cname} (Bloom) — Click 1 rested Fuwawa Abyssgard to unrest',
                ('hBP08-092.ability.1', 'swap'): f'{cname} — Click 1 opponent Holomem to deal 20 special damage',
                ('hSD12-015.ability.1', 'recover_cheer'): f'{cname} — Click a glowing Holomem to attach Archive Cheer',
                ('hBP03-050.art.1', 'recover_cheer'): f'{cname} (Art) — Click an #Advent Holomem to attach Cheer from Cheer Deck',
                ('hBP08-055.collab', 'recover_cheer'): f'{cname} (Collab) — Click an #Advent Holomem to attach Archive Cheer',
                ('hBP10-018.art.1', 'recover_cheer'): f'{cname} (Art) — Click an IRyS to attach Mascot/Fan from Archive (or Skip)',
                ('hBP01-094.bloom', 'green_target'): f'{cname} (Bloom) — Click 1 #Promise Holomem to choose Cheer color',
                ('hBP01-094.bloom', 'recover_cheer'): f'{cname} (Bloom) — Click 1 #Promise Holomem to attach matching Cheer',
                ('hBP07-091.ability.1', 'recover_cheer'): f'{cname} — Click 1 Holomem to attach a Fan from Archive',
                ('hBP06-090.ability.1', 'bloom'): f'{cname} — Bloom a 1st Holomem from hand (or Skip)',
                ('hBP08-001.oshi', 'green_target'): f'{cname} (Oshi) — Click 1 Holomem for +20 Arts (+50 with Purple Cheer)',
                ('hBP08-008.collab', 'green_target'): f'{cname} (Collab) — Click 1 #Promise Holomem for +30 Arts',
                ('hBP07-055.bloom', 'green_target'): f'{cname} (Bloom) — Click 1 #Promise Holomem for +50 Arts',
                ('hBP07-097.ability.1', 'green_target'): f'{cname} — Click 1 Holomem for +20 Arts',
                ('hBP05-074.ability.1', 'replace_power'): f'{cname} — Choose 1 hand card to return to the bottom of your deck',
                # Batch 2 (Raden / Vivi / Lamy / Mio) crystal-clear action prompts
                ('hBP10-046.art.1', 'green_target'): f'{cname} (Art) — Click glowing Raden to archive 1 Holo Power & search 2 #ReGLOSS Debut (or Skip)',
                ('hBP10-046.art.1', 'search'): f'{cname} (Art) — Search Deck for up to 2 #ReGLOSS Debut Holomem to deploy',
                ('hBP10-048.collab', 'green_target'): f'{cname} (Collab) — Click Collab Raden to archive 1 Holo Power & attach top Cheer (or Skip)',
                ('hBP10-049.art.1', 'swap'): f'{cname} (Art) — Click 1 opponent Holomem to deal 30 special damage',
                ('hBP10-050.bloom', 'replace_power'): f'{cname} (Bloom) — Choose 1 card from hand to place into Holo Power',
                ('hBP10-051.art.1', 'green_target'): f'{cname} (Art) — Click Raden to archive 1 Holo Power for +50 Arts (or Skip)',
                ('hBP10-052.art.1', 'green_target'): f'{cname} (Art) — Click 2nd Raden to archive 3 Holo Power & deal 100 dmg to 2 non-Debut (or Skip)',
                ('hBP10-052.art.1', 'swap'): f'{cname} (Art) — Click an opponent non-Debut Holomem to deal 100 special damage',
                ('hBP10-093.ability.1', 'replace_power'): f'{cname} — Choose 1 card from hand to place into Holo Power',
                ('hBP08-101.ability.1', 'replace_power'): f'{cname} — Choose 1 card from hand to Archive',
                ('hSD17-010.ability.1', 'swap'): f'{cname} — Click 1 opponent non-Debut Back Holomem to deal 20 special damage',
                ('hBP09-093.ability.1', 'green_target'): f'{cname} — Click 1 Holomem to attach Cheer (or Skip)',
                ('hBP09-109.perf_end', 'bloom'): f'{cname} (Make-up) — Optional extra Bloom on a #FLOW GLOW Holomem (or Skip)',
                ('hBP04-043.art.1', 'swap'): f'{cname} (Art) — Click 1 opponent Holomem for 10 special damage (no Life loss)',
                ('hBP03-088.ability.1', 'green_target'): f'{cname} — Choose 1 Back Holomem to move to Collab',
                ('hBP07-106.collab', 'green_target'): f'{cname} (Hatotaurus) — Click Collab Mio to return Hatotaurus to deck top & recover Holomem (or Skip)',
                ('hBP09-032.collab', 'replace_power'): f'{cname} (Collab) — Optional: reveal 1 Mascot/Fan to place on top of Deck (or Skip)',
                ('hBP07-027.bloom', 'green_target'): f'{cname} (Bloom) — Click 1 other Back Holomem for +30 Arts',
                ('hBP09-033.bloom', 'green_target'): f'{cname} (Bloom) — Optional: Click glowing Mio to archive top Deck card (attach Cheer if Support) or Skip',
                ('hBP07-028.art.1', 'green_target'): f'{cname} (Art) — Optional: Click glowing Mio to archive top Deck card (+50 Arts if Support) or Skip',
                ('hBP09-035.bloom', 'replace_power'): f'{cname} (Bloom) — Choose a card from hand to place on TOP of your Deck',
                ('hBP02-026.bloom', 'recover_cheer'): f'{cname} (Bloom) — Click a Holomem to attach a matching Cheer from Cheer Deck',
                ('hBP07-003.oshi', 'paint'): f'{cname} (Oshi Skill) — Look at top 2 of Deck: choose 1 card to add to hand (other stays on top)',
                ('hBP07-003.sp_oshi', 'paint'): f'{cname} (SP Oshi) — Look at top 6 of Deck: choose 3 cards to add to hand (then order rest on top & heal 50)',
                ('hBP07-023.collab', 'paint'): f'{cname} (Collab) — Look at top 3 of Deck: choose 1 card to add to hand (then order rest on top)',
                ('hBP07-028.collab', 'paint'): f'{cname} (Collab) — Look at top 2 of Deck: choose 1 card to add to hand (other stays on top)',
                ('hBP07-106.collab', 'paint'): f'{cname} (Hatotaurus) — Return 1 Holomem from Archive to hand',
                ('hBP08-009.collab', 'look_power'): f'{cname} (Collab) — Look at Holo Power: reveal 1 Support to hand (top Deck → Holo Power) or Skip',
                ('hBP10-047.collab', 'look_power'): f'{cname} (Collab) — Look at Holo Power: reveal 1 #Culture Support to hand & shuffle Holo Power (or Skip)',
                ('hBP08-010.bloom', 'search'): f'{cname} (Bloom) — Search your Deck for 1 Bloom&Gloom or GuyRyS',
                ('hBP10-018.collab', 'look_power'): f'{cname} (Collab) — Choose 2 cards from Holo Power to add to hand (hidden)',
                ('hBP07-091.ability.1', 'paint'): f'{cname} — Return 1 Holomem from Archive to hand',
                ('hBP06-087.ability.1', 'paint'): f'{cname} — Return 1 Juufuutei Raden from Archive to hand',
                ('hBP10-004.oshi', 'paint'): f'{cname} (Oshi Skill) — Choose 1 of the 3 archived Holo Power cards to add to hand',
                # Vivi & Lamy Search / Archive / Cheer prompts
                ('hBP09-065.collab', 'search'): f'{cname} (Collab) — Search up to 2 Kikirara Vivi to hand (opponent draws 1)',
                ('hBP09-068.art.2', 'search'): f'{cname} (Art 2) — Search 1 #FLOW GLOW Holomem to hand',
                ('hBP10-068.bloom', 'paint'): f'{cname} (Bloom) — Optional: Return 1 #FLOW GLOW Holomem from Archive (opponent draws 1)',
                ('hSD10-009.collab', 'paint'): f'{cname} (Collab) — Choose 1 card from top of Deck to add to hand',
                ('hBP09-093.ability.1', 'recover_cheer'): f'{cname} — Click a Holomem to attach 1 Cheer from Archive',
                ('hBP09-007.oshi', 'search'): f'{cname} (Oshi Skill) — Search 1–2 #Lamy\'s Sake Supports to hand',
                ('hBP09-078.collab', 'replace_power'): f'{cname} (Collab) — Archive 1 card from hand (if not #Lamy\'s Sake, archive 1 more)',
                ('hBP09-080.collab', 'recover_cheer'): f'{cname} (Collab) — Click an #Alcohol Holomem to attach 1 Archive Cheer',
                ('hBP09-081.art.1', 'paint'): f'{cname} (Art) — Optional: Choose 2 attached Cheers to archive for 40 special dmg (or Skip)',
                ('hBP09-081.art.1', 'swap'): f'{cname} (Art) — Click 1 opponent non-Debut Holomem for 40 special damage',
                ('hBP09-095.ability.1', 'swap'): f'{cname} — Click opponent Center or Collab to deal special damage',
                ('hBP07-097.ability.1', 'search'): f'{cname} — Search up to 2 #Promise Holomem to hand',
                ('hBP08-101.ability.1', 'search'): f'{cname} — Search up to 2 #ReGLOSS Holomem to hand',
                ('hBP08-092.ability.1', 'search'): f'{cname} — Search 1 Fuwawa and 1 Mococo to hand',
                ('hBP10-051.collab', 'search'): f'{cname} (Collab) — Search 1 #Culture Support to hand',
                ('hBP09-090.ability.1', 'search'): f'{cname} — Search 1 Holomem with a Collab Effect matching your Oshi',
                ('hBP01-104.ability.1', 'search'): f'{cname} — Search 1 Debut Holomem to deploy to your stage',
                ('hBP05-074.ability.1', 'search'): f'{cname} — Search 1–2 unlimited-copy Debut Holomem to deploy',
            }
            fx_frame = (self.game.effects.frame if self.game.effects else {}) or {}
            if (eid, step) == ('hBP09-035.art.1', 'green_target'):
                has_skip = any(a.get('card_id') is None and not a.get('zone') for a in self.legal)
                if has_skip:
                    return card_id, f'{cname} (Art) — Optional: Click glowing Mio to archive top 2 Deck cards (+30 Arts per Support) or Skip'
                return card_id, f'{cname} (Art) — Click 1 Holomem to receive +30 Arts per archived Support'
            if (eid, step) == ('hBP08-092.ability.1', 'search'):
                step_txt = 'Step 2/2: Choose 1 Mococo Abyssgard to hand' if fx_frame.get('phase') == 'mococo' else 'Step 1/2: Choose 1 Fuwawa Abyssgard to hand'
                return card_id, f'{cname} — {step_txt}'
            if (eid, step) == ('hBP08-034.collab', 'search'):
                step_txt = 'Step 2/2: Deploy 1 Debut Mococo Abyssgard to Back' if fx_frame.get('phase') == 'mococo' else 'Step 1/2: Deploy 1 Debut Fuwawa Abyssgard to Back'
                return card_id, f'{cname} (Collab) — {step_txt}'
            if (eid, step) == ('hBP09-095.ability.1', 'swap'):
                kanpai_cnt = sum(1 for c in self.game.players[self.human].archive if c.has_name('君に乾杯'))
                dmg = 40 if kanpai_cnt >= 2 else 10
                return card_id, f'{cname} — Click opponent Center or Collab to deal {dmg} special damage ({kanpai_cnt}/2 Cheers to You in Archive)'
            if (eid, step) == ('hBP09-081.art.1', 'paint'):
                if fx_frame.get('phase') == 'c2':
                    return card_id, f'{cname} (Art) — Step 2/2 (Mandatory): Choose 2nd attached Cheer to archive for 40 special dmg'
                return card_id, f'{cname} (Art) — Step 1/2 (Optional): Choose 1st of 2 attached Cheers to archive for 40 special dmg (or Skip)'
            if (eid, step) == ('hBP09-035.bloom', 'replace_power'):
                idx_num = int(fx_frame.get('put_idx', 0) or 0) + 1
                tot_num = int(fx_frame.get('put_total', 2) or 2)
                pos_hint = 'VERY TOP of Deck' if idx_num == 1 else '2nd from top of Deck'
                return card_id, f'{cname} (Bloom) — Step {idx_num}/{tot_num}: Choose a hand card for {pos_hint}'
            if (eid, step) == ('hBP09-078.collab', 'replace_power'):
                if fx_frame.get('phase') == 'disc2':
                    return card_id, f'{cname} (Collab) — Step 2/2: Not #Lamy\'s Sake — archive 1 more card from hand'
                return card_id, f'{cname} (Collab) — Step 1/2: Archive 1 card from hand (if not #Lamy\'s Sake, archive 1 more)'
            if (eid, step) == ('hBP10-051.art.1', 'green_target'):
                if int(fx_frame.get('hp_archived', 0) or 0) >= 1:
                    return card_id, f'{cname} (Art) — Optional 2nd archive: click Raden to archive 1 more Holo Power for +100 total Arts (or Skip)'
                return card_id, f'{cname} (Art) — Click Raden to archive 1 Holo Power for +50 Arts (or Skip)'
            if (eid, step) == ('hBP10-052.art.1', 'swap'):
                t_lbl = 'Target 2/2' if fx_frame.get('phase') == 't2' else 'Target 1/2'
                return card_id, f'{cname} (Art) — {t_lbl}: Click an opponent non-Debut Holomem to deal 100 special damage'
            if (eid, step) == ('hBP10-004.oshi', 'paint'):
                has_052 = any(a.get('card_number') == 'hBP10-052' for a in self.legal)
                extra = ' (2nd Raden also auto-returns to hand!)' if has_052 else ''
                return card_id, f'{cname} (Oshi Skill) — Choose 1 of the 3 archived Holo Power cards to add to hand{extra}'
            # Step-progress counters on multi-pick search / look / attach modals
            if (eid, step) == ('hBP09-007.oshi', 'search'):
                left = int(fx_frame.get('picks_left', 2) or 1)
                return card_id, f"{cname} (Oshi Skill) — Pick {3 - left}/2: Search #Lamy's Sake Support to hand (or Skip)"
            if (eid, step) == ('hBP09-065.collab', 'search'):
                left = int(fx_frame.get('picks_left', 2) or 1)
                return card_id, f'{cname} (Collab) — Pick {3 - left}/2: Search Kikirara Vivi to hand (opponent draws 1)'
            if (eid, step) == ('hBP07-097.ability.1', 'search'):
                left = int(fx_frame.get('picks_left', 2) or 1)
                return card_id, f'{cname} — Pick {3 - left}/2: Search #Promise Holomem to hand'
            if (eid, step) == ('hBP08-101.ability.1', 'search'):
                left = int(fx_frame.get('picks_left', 2) or 1)
                return card_id, f'{cname} — Pick {3 - left}/2: Search #ReGLOSS Holomem to hand'
            if (eid, step) == ('hBP10-046.art.1', 'search'):
                left = int(fx_frame.get('picks_left', 2) or 1)
                return card_id, f'{cname} (Art) — Pick {3 - left}/2: Deploy #ReGLOSS Debut Holomem to Back (or Skip)'
            if (eid, step) == ('hBP05-074.ability.1', 'search'):
                dep = int(fx_frame.get('deployed', 0) or 0)
                return card_id, f'{cname} — Pick {dep + 1}/2: Deploy unlimited-copy Debut Holomem (2nd puts 1 hand to bottom)'
            if (eid, step) == ('hBP10-018.collab', 'look_power'):
                left = int(fx_frame.get('picks_left', 2) or 1)
                return card_id, f'{cname} (Collab) — Pick {3 - left}/2: Choose a card from Holo Power to add to hand (hidden)'
            if (eid, step) == ('hBP10-018.art.1', 'recover_cheer'):
                left = int(fx_frame.get('attach_left', 2) or 1)
                return card_id, f'{cname} (Art) — Attach {3 - left}/2: Click an IRyS to attach Mascot/Fan from Archive (or Skip)'
            if (eid, step) == ('hBP07-003.sp_oshi', 'paint'):
                left = int(fx_frame.get('ltt_picks_left', 3) or 1)
                return card_id, f'{cname} (SP Oshi) — Pick {4 - left}/3 from top 6 of Deck (then order rest on top & heal 50)'
            if (eid, step) in specific:
                return card_id, specific[(eid, step)]
            step_desc = {
                'swap': 'Click 1 glowing opponent Holomem',
                'green_target': 'Click 1 glowing Holomem on stage',
                'send_top': 'Click 1 glowing Holomem to attach the revealed Cheer',
                'reattach': 'Choose Cheer to transfer',
                'roll': 'Roll the die or Skip',
                'move_back': 'Move Collab Holomem to Back or Stay',
                'recover_cheer': 'Choose a Cheer & target Holomem',
                'look_and_order': 'Inspect cards and choose their order',
                'search': 'Search your Deck for an eligible card',
            }.get(step, f'Resolve {words(step)}')
            return card_id, f'{cname} ({trig_lbl}) — {step_desc}'

        first_type = self.legal[0].get('type', '')
        if first_type == 'promote_center':
            return '', 'Center Downed — Click 1 glowing Back Holomem to promote to Center'
        if first_type == 'attach_cheer':
            cname = self.names.get(revealed_cheer, 'Cheer')
            return revealed_cheer, f'Cheer Step — Click 1 glowing Holomem to attach {cname}'
        if first_type == 'attach_life':
            cname = self.names.get(revealed_cheer, 'Life Cheer')
            return revealed_cheer, f'Life Damage — Click 1 glowing Holomem to attach {cname}'
        first_pid = self.view.get('first_player_id')
        order_prefix = 'Going 1st' if first_pid == self.human else ('Going 2nd' if first_pid == self.bot else 'Opening')
        if first_type == 'choose_first':
            return '', 'Turn Order — Choose who plays first'
        if first_type == 'voluntary_mulligan':
            rule_hint = 'No T1 Attack / Limited' if first_pid == self.human else 'T1 Attack & Limited OK'
            return '', f'{order_prefix} ({rule_hint}) — Keep opening hand or Mulligan?'
        if first_type == 'choose_center':
            return '', f'{order_prefix} — Play 1 Debut Holomem to Center (click or drag)'
        if first_type in ('place_back', 'finish_back'):
            return '', f'{order_prefix} — Place Debuts onto Back slots, then click Finish Setup'
        return '', ''

    def _cheer_card_on_zone(self, zone, cheer_id):
        host = self.game.players[self.human].zones.get(zone)
        if not host:
            return None
        return next((c for c in host.attached if c.id == cheer_id), None)

    def build_cheer_transfer(self, pending):
        if self.draft or self.game.game_over or self.game.current_player_id != self.human or not self.legal:
            return None
        reattach_moves = [a for a in self.legal if a.get('step') == 'reattach' and a.get('source') and a.get('zone')]
        if not reattach_moves:
            return None

        eid = pending.get('effect_id', '')
        trigger_card = eid.split('.')[0] if eid else ''
        default_t = {'en': 'Transfer Cheer', 'ja': 'エール付け替え', 'zh_tw': '轉移應援'}.get(self.lang, 'Transfer Cheer')
        trigger_name = self.names.get(trigger_card, default_t)
        trig = eid.split('.')[1] if '.' in eid else ''
        title = format_cheer_transfer_title(trigger_name, trig, self.lang)
        can_skip = any(a.get('step') == 'reattach' and a.get('card_id') is None and not a.get('zone') for a in self.legal)
        multi_eids = ('hBP08-039.art.1', 'hBP08-057.collab', 'hBP08-059.art.1')
        max_total = 0 if eid in multi_eids else 1

        side = self.game.players[self.human]
        target_zones = []
        seen_tz = set()
        for a in reattach_moves:
            tz = a['zone']
            if tz not in seen_tz:
                seen_tz.add(tz)
                target_zones.append(tz)

        targets = []
        for tz in target_zones:
            host = side.zones.get(tz)
            num = host.number if host else ''
            cur_cheer = sum(1 for c in host.attached if c.cardType == 'Cheer') if host else 0
            targets.append(dict(zone=tz, number=num, name=self.names.get(num, tz), currentCheer=cur_cheer))

        # Group available cheers by (sourceZone, cheerNumber)
        grouped = {}
        order_keys = []
        for a in reattach_moves:
            sz = a['source']
            cid = a['cheer_id']
            tz = a['zone']
            c_obj = self._cheer_card_on_zone(sz, cid)
            if c_obj is None:
                continue
            gk = (sz, c_obj.number)
            if gk not in grouped:
                src_host = side.zones.get(sz)
                s_num = src_host.number if src_host else ''
                grouped[gk] = dict(
                    sourceZone=sz,
                    sourceNumber=s_num,
                    sourceName=self.names.get(s_num, sz),
                    color=c_obj.cheer_color or 'none',
                    cheerNumber=c_obj.number,
                    cheerIds=set(),
                    allowedTargets=set(),
                )
                order_keys.append(gk)
            grouped[gk]['cheerIds'].add(cid)
            grouped[gk]['allowedTargets'].add(tz)

        sources = []
        for gk in order_keys:
            row = grouped[gk]
            sources.append(dict(
                sourceZone=row['sourceZone'],
                sourceNumber=row['sourceNumber'],
                sourceName=row['sourceName'],
                color=row['color'],
                cheerNumber=row['cheerNumber'],
                available=len(row['cheerIds']),
                allowedTargets=sorted(row['allowedTargets']),
            ))

        subtitle = ''
        is_attack_ctx = False
        fx = self.game.effects
        fx_frame = (fx.frame if fx else {}) or {}
        if trig == 'art' and fx_frame.get('attack'):
            is_attack_ctx = True
            atk = fx_frame['attack']
            opp_id = 'B' if self.human == 'A' else 'A'
            opp_side = self.game.players[opp_id]
            atk_zone = atk.get('source', '')
            tgt_zone = atk.get('target', '')
            art_i = int(atk.get('art_index', 0) or 0)
            attacker = side.zones.get(atk_zone)
            defender = opp_side.zones.get(tgt_zone)
            if attacker is not None and defender is not None and art_i in attacker.arts:
                base_with_adv = art_damage(attacker.arts[art_i], defender)
                locked_extra = int(fx_frame.get('extra_damage', 0) or 0)
                stage_mod = fx.compute_attack_modifier(self.game, side, atk_zone, opp_side, tgt_zone, art_i) if fx else 0
                total_dmg = max(0, base_with_adv + locked_extra + stage_mod)
                subtitle = format_cheer_transfer_attack_subtitle(
                    tgt_zone, total_dmg, eid == 'hBP08-039.art.1', self.lang
                )
            else:
                subtitle = format_cheer_transfer_attack_subtitle(tgt_zone, None, False, self.lang)
        elif eid == 'hBP09-093.ability.1':
            subtitle = format_cheer_transfer_hololis_subtitle(fx_frame.get('phase') == 'move2', self.lang)
        else:
            _, banner_txt = self.build_effect_banner(pending, '')
            if banner_txt:
                subtitle = banner_txt

        return dict(title=title, subtitle=subtitle, triggerCard=trigger_card, canSkip=can_skip, maxTotal=max_total,
                    isAttackContext=is_attack_ctx, targets=targets, sources=sources)

    def batch_reattach(self, version, target, moves):
        if version != self.version or self.draft is not None:
            raise ValueError('This transfer is no longer available.')
        self.board_events = []
        for item in (moves or []):
            src = item.get('source', '')
            ch_num = item.get('cheerNumber', '')
            cnt = int(item.get('count', 0) or 0)
            for _ in range(cnt):
                legal = self.game.legal_actions(self.human)
                match = None
                for a in legal:
                    if a.get('step') == 'reattach' and a.get('source') == src and a.get('zone') == target:
                        c_obj = self._cheer_card_on_zone(src, a.get('cheer_id'))
                        if c_obj is not None and c_obj.number == ch_num:
                            match = a
                            break
                if match is None:
                    raise ValueError('Selected Cheer transfer is no longer legal.')
                self.apply_table_action(self.human, match)

        # Finish optional single-target multi-cheer loops cleanly if the engine still offers Skip.
        # Do NOT auto-skip after Move 1 of hBP09-093 (Cheering Hololis), which allows moving a 2nd Cheer to a different target!
        if not self.game.game_over and self.game.current_player_id == self.human:
            active_eid = (self.game.pending_choice or {}).get('effect_id', '')
            is_explicit_skip = not any(int(item.get('count', 0) or 0) > 0 for item in (moves or []))
            if is_explicit_skip or active_eid != 'hBP09-093.ability.1':
                legal = self.game.legal_actions(self.human)
                skip = next((a for a in legal if a.get('step') == 'reattach' and a.get('card_id') is None and not a.get('zone')), None)
                if skip is not None:
                    self.apply_table_action(self.human, skip)

        self.advance()
        self.version += 1
        return self.snapshot()

    def drop(self,version,index):
        if version!=self.version or type(index) is not int or not 0<=index<len(self.drop_actions):
            raise ValueError('This drop is no longer available.')
        self.board_events=[]
        self.apply_table_action(self.human,self.drop_actions[index])
        self.advance()
        self.version+=1
        return self.snapshot()

    def choose(self,version,index):
        if version!=self.version or type(index) is not int or not 0<=index<len(self.commands):
            raise ValueError('This choice is no longer available.')
        self.board_events = []
        command,value=self.commands[index]
        action=None
        if command=='action':
            mode=value.get('step',value['type'])
            if mode in ('look_and_order','choose_penalty','baton_pass'):
                init_mode = 'bottom' if (mode == 'look_and_order' and not value.get('max_take')) else ('take' if mode == 'look_and_order' else mode)
                self.draft=dict(action=value,mode=init_mode,take=[],bottom=[])
            else:
                action=value
        elif command=='cancel':
            self.draft=None
        elif command=='order':
            self.draft['mode']='bottom'
        elif command=='pick':
            self.draft['bottom' if self.draft['mode']=='bottom' else 'take'].append(value)
        else:
            d=self.draft
            a=d['action']
            if d['mode']=='bottom':
                action=dict(type='effect_choice',step='look_and_order',take=d['take'],bottom=d['bottom']+value)
            elif d['mode']=='baton_pass':
                action=dict(type='baton_pass',zone=a['zone'],cheer_ids=d['take'])
            else:
                action=dict(type='choose_penalty',ordered_card_ids=d['take'])
        if action is not None:
            self.apply_table_action(self.human,action)
            self.draft=None
            self.advance()
        self.version+=1
        return self.snapshot()

def serve():
    assets=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'Assets/StreamingAssets/Cards/cards.json'
    names_by_lang = load_card_names_by_lang(assets)
    names = names_by_lang['en']
    match=None
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        try:
            req=json.loads(line.lstrip("\ufeff"))
            if req['cmd']=='start':
                match=Match(
                    int(req['seed']), names,
                    paced=req.get("paced", False),
                    human=req.get("human", "A"),
                    policy=req.get("policy", "ppo_v2"),
                    human_deck=req.get("humanDeck"),
                    bot_deck=req.get("botDeck"),
                    lang=req.get("lang", "en"),
                    names_by_lang=names_by_lang,
                )
                reply=match.snapshot()
            elif req['cmd']=='set_lang':
                lang = normalize_lang(req.get("lang", "en"))
                if match:
                    reply=match.set_lang(lang)
                else:
                    reply=dict(decks=serialize_deck_summaries(names_by_lang.get(lang, names), lang))
            elif req['cmd']=='decks':
                lang = normalize_lang(req.get("lang", "en"))
                reply=dict(decks=serialize_deck_summaries(names_by_lang.get(lang, names), lang))
            elif req['cmd']=='tick' and match and match.paced:
                reply=match.tick(req['version'])
            elif req['cmd']=='drop' and match:
                reply=match.drop(req['version'],req['index'])
            elif req['cmd']=='choose' and match:
                reply=match.choose(req['version'],req['index'])
            elif req['cmd']=='batch_reattach' and match:
                reply=match.batch_reattach(req['version'],req.get('target',''),req.get('moves',[]))
            else:
                raise ValueError('Start a match first.')
        except (ValueError,KeyError,IndexError) as exc:
            reply=dict(error=str(exc))
        print(json.dumps(reply,ensure_ascii=True,separators=(',',':')),flush=True)

if __name__=='__main__':
    serve()
