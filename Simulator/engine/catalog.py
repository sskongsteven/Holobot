"""Versioned JSON catalogue adapter. No effect text or foreign codes are executed.

The catalogue is explicit and independent of the legacy global database, so a
Start01 preview cannot change definitions used by an existing BASIC match.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from engine.start01_effects import BOUND

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'start01'
COLORS = {'white': 'White', 'green': 'Green', 'blue': 'Blue', 'red': 'Red',
          'yellow': 'Yellow', 'purple': 'Purple', 'colorless': 'COLORLESS'}
COSTS = {'white': 'W', 'green': 'G', 'blue': 'B', 'red': 'R',
         'yellow': 'Y', 'purple': 'P', 'colorless': 'N'}
LEVELS = {'debut': 0, '1st': 1, '2nd': 2, 'spot': -1}
TYPES = {'oshi': 'Oshi', 'holomem': 'Holomem', 'support': 'Support', 'cheer': 'Cheer'}


class CatalogError(ValueError):
    """Invalid or unsupported project data; nothing was installed globally."""


def require(condition, message):
    if not condition:
        raise CatalogError(message)


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f'Duplicate JSON key: {key}')
            result[key] = value
        return result
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique)
    except (OSError, ValueError) as exc:
        raise CatalogError(f'{path}: {exc}') from exc


def header(document):
    require(isinstance(document, dict), 'Expected a JSON object')
    require(document.get('schema_version') == '1.0.0', 'Unsupported schema_version')


def string_list(value):
    return isinstance(value, list) and all(isinstance(x, str) and x for x in value)


class CardCatalog:
    def __init__(self, cards_document, effects_document):
        header(cards_document)
        header(effects_document)
        require(isinstance(cards_document.get('dataset_id'), str) and
                cards_document['dataset_id'] == effects_document.get('dataset_id'),
                'Card/effect dataset_id mismatch')
        require(effects_document.get('execution_ready') is False,
                'This adapter accepts metadata only; executable effects are not supported')
        self.dataset_id = cards_document['dataset_id']
        self.registered_main_lists = {}
        self._cards = deepcopy(cards_document.get('cards'))
        self._effects = deepcopy(effects_document.get('effects'))
        require(isinstance(self._cards, dict) and self._cards, 'Missing cards object')
        require(isinstance(self._effects, dict), 'Missing effects object')
        self._validate()
        self.bindings_verified = False

    @classmethod
    def load(cls, data_dir=DEFAULT_DATA_DIR, *, effects_enabled=False):
        directory = Path(data_dir)
        documents = {name: read_json(directory / name) for name in ('cards.json', 'effects.json')}
        catalog = cls(documents['cards.json'], documents['effects.json'])
        if effects_enabled:
            # Bind only the reviewed card/rule text. Edited data needs another review.
            manifest = read_json(Path(__file__).with_name('start01_bindings.json'))
            for filename, document in documents.items():
                canonical = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
                if hashlib.sha256(canonical.encode('utf-8')).hexdigest() != manifest['data_sha256'][filename]:
                    raise CatalogError(f'Unreviewed Start01 data: {filename}')
            require(set(catalog.effect_ids) == BOUND == set(manifest['bindings']), 'Incomplete Start01 bindings')
            for eid, e in catalog._effects.items():
                e['handler_id'] = manifest['bindings'][eid]
                e['implementation_status'] = 'implemented'
            catalog.bindings_verified = True
        return catalog

    def _validate(self):
        for eid, effect in self._effects.items():
            require(isinstance(effect, dict) and effect.get('effect_id') == eid,
                    f'{eid}: invalid effect identity')
            require(isinstance(effect.get('card_id'), str) and effect['card_id'] in self._cards,
                    f'{eid}: unknown card')
            require(isinstance(effect.get('kind'), str) and effect['kind'] in {
                'art', 'oshi_skill', 'sp_oshi_skill', 'stage_skill', 'collab',
                'debut', 'bloom', 'gift', 'support', 'rule_text', 'extra_rule',
            }, f'{eid}: invalid kind')
            require(isinstance(effect.get('text_ja'), str) and effect['text_ja'], f'{eid}: missing text')
            require(effect.get('implementation_status') == 'not_implemented' and
                    effect.get('handler_id') is None, f'{eid}: effect execution is not supported')
            require(effect.get('holo_power_cost') is None or integer(effect['holo_power_cost']),
                    f'{eid}: invalid cost')
            require(effect.get('usage_limit') in (None, 'once_per_turn', 'once_per_game'),
                    f'{eid}: invalid usage limit')
        linked = set()
        for cid, card in self._cards.items():
            require(isinstance(card, dict) and card.get('card_id') == cid, f'{cid}: invalid identity')
            require(isinstance(card.get('name_ja'), str) and card['name_ja'], f'{cid}: missing name')
            kind = card.get('card_type')
            require(isinstance(kind, str) and kind in TYPES, f'{cid}: invalid card_type')
            require(string_list(card.get('colors')) and all(c in COLORS for c in card['colors']),
                    f'{cid}: invalid colors')
            require(len(set(card['colors'])) == len(card['colors']), f'{cid}: duplicate colors')
            require(string_list(card.get('tags_ja')), f'{cid}: invalid tags')
            require(type(card.get('is_buzz')) is bool and type(card.get('limited')) is bool,
                    f'{cid}: invalid flags')
            require(not card['is_buzz'] or kind == 'holomem', f'{cid}: Buzz must be a Holomem')
            require(not card['limited'] or kind == 'support', f'{cid}: LIMITED must be a Support')
            require(string_list(card.get('effect_ids')), f'{cid}: invalid effect_ids')
            require(len(set(card['effect_ids'])) == len(card['effect_ids']), f'{cid}: duplicate effects')
            for eid in card['effect_ids']:
                require(eid in self._effects and self._effects[eid]['card_id'] == cid,
                        f'{cid}: unresolved or foreign effect {eid}')
            linked.update(card['effect_ids'])
            if kind == 'holomem':
                require(integer(card.get('hp'), 1), f'{cid}: invalid hp')
                require(isinstance(card.get('bloom_level'), str) and card['bloom_level'] in LEVELS,
                        f'{cid}: invalid bloom_level')
                bp = card.get('baton_pass_cost')
                bp_ok = integer(bp) or (
                    isinstance(bp, str) and all(ch in ('W', 'G', 'B', 'R', 'Y', 'P', 'N') for ch in bp)
                )
                require(bp_ok, f'{cid}: invalid baton_pass_cost')
                if 'cannot_bloom' in card:
                    require(type(card['cannot_bloom']) is bool, f'{cid}: invalid cannot_bloom')
            if kind == 'oshi':
                require(integer(card.get('life'), 1) and card['life'] <= 20, f'{cid}: invalid life')
                for ekind in ('oshi_skill', 'sp_oshi_skill', 'stage_skill'):
                    es = [self._effects[e] for e in card['effect_ids'] if self._effects[e]['kind'] == ekind]
                    require(len(es) <= 1 and all(integer(e['holo_power_cost']) for e in es),
                            f'{cid}: invalid Oshi skill/cost')
            if kind == 'cheer':
                require(len(card['colors']) == 1, f'{cid}: exactly one Cheer color required')
            if kind == 'support':
                require(card.get('support_subtype') in ('staff', 'item', 'event', 'tool', 'mascot', 'fan'),
                        f'{cid}: invalid support_subtype')
            arts = card.get('arts')
            require(isinstance(arts, list), f'{cid}: invalid arts')
            require(kind == 'holomem' or not arts, f'{cid}: non-Holomem has arts')
            art_ids = set()
            art_effects = set()
            for art in arts:
                require(isinstance(art, dict), f'{cid}: invalid art')
                aid = art.get('art_id')
                require(isinstance(aid, str) and aid.startswith(cid + '.art.') and aid not in art_ids,
                        f'{cid}: invalid/duplicate art ID')
                art_ids.add(aid)
                require(isinstance(art.get('name_ja'), str), f'{cid}: invalid art name')
                require(integer(art.get('base_damage')), f'{cid}: invalid base_damage')
                require(isinstance(art.get('cost'), list), f'{cid}: invalid art cost')
                for cost in art['cost']:
                    require(isinstance(cost, dict) and isinstance(cost.get('color'), str) and
                            cost['color'] in COSTS and integer(cost.get('amount'), 1), f'{cid}: invalid art cost')
                require(string_list(art.get('effect_ids')), f'{cid}: invalid art effects')
                require(len(set(art['effect_ids'])) == len(art['effect_ids']), f'{cid}: duplicate art effects')
                for eid in art['effect_ids']:
                    require(eid == aid and eid in card['effect_ids'] and self._effects[eid]['kind'] == 'art',
                            f'{cid}: invalid art effect reference')
                    art_effects.add(eid)
                bonus = art.get('color_bonus')
                require(bonus is None or (isinstance(bonus, dict) and isinstance(bonus.get('target_color'), str)
                        and bonus['target_color'] in COLORS and integer(bonus.get('damage'))), f'{cid}: invalid bonus')
            require(art_effects == {eid for eid in card['effect_ids'] if self._effects[eid]['kind'] == 'art'},
                    f'{cid}: unlinked art effect')
        require(linked == set(self._effects), 'Unlinked effect definition')

    @property
    def card_ids(self):
        return tuple(self._cards)

    @property
    def effect_ids(self):
        return tuple(self._effects)

    def definition(self, card_id):
        require(isinstance(card_id, str) and card_id in self._cards, f'Unknown card: {card_id}')
        return deepcopy(self._cards[card_id])

    def effect(self, effect_id):
        require(isinstance(effect_id, str) and effect_id in self._effects, f'Unknown effect: {effect_id}')
        return deepcopy(self._effects[effect_id])

    def raw_card(self, card_id):
        """Return a detached definition in Card's existing runtime input format."""
        c = self.definition(card_id)
        es = [self.effect(e) for e in c['effect_ids']]
        raw = {'cardType': TYPES[c['card_type']], 'name': [c['name_ja']],
               'extraNames': list(c.get('extra_names', [])),
               # Rule 2.4.2.1-2.4.2.3: Colorless ("無色") is not a color; keep card.color == [].
               'color': [COLORS[x] for x in c['colors'] if x != 'colorless'], 'tags': c['tags_ja'],
               'effect_ids': c['effect_ids'], 'effect_definitions': es,
               'copy_limit': c.get('copy_limit', 4),
               'dataset_id': self.dataset_id, 'bindings_verified': self.bindings_verified}
        if c['card_type'] == 'oshi':
            raw.update(life=c['life'], skills=[{
                'name': e['name_ja'], 'cost': e['holo_power_cost'],
                'sp': e['kind'] == 'sp_oshi_skill', 'stageSkill': e['kind'] == 'stage_skill',
                'effect_id': e['effect_id'], 'text': e['text_ja'],
                'implementation_status': e['implementation_status'],
            } for e in es if e['kind'] in ('oshi_skill', 'sp_oshi_skill', 'stage_skill')])
        elif c['card_type'] == 'holomem':
            raw.update(level=LEVELS[c['bloom_level']], hp=c['hp'], buzz=c['is_buzz'],
                       batonPassCost=c['baton_pass_cost'],
                       cannot_bloom=bool(c.get('cannot_bloom', False)),
                       effects=es, arts=[])
            for index, a in enumerate(c['arts']):
                bonus = a.get('color_bonus')
                raw['arts'].append({'artIndex': index, 'art_id': a['art_id'], 'name': a['name_ja'],
                    'cost': ''.join(COSTS[x['color']] * x['amount'] for x in a['cost']),
                    'damage': a['base_damage'], 'advantage': COLORS[bonus['target_color']] if bonus else None,
                    'advantageAmount': bonus['damage'] if bonus else 0, 'effect_ids': a['effect_ids']})
        elif c['card_type'] == 'support':
            raw.update(limited=c['limited'], supportType=c['support_subtype'].title())
        return raw

    def expand_deck(self, document):
        """Validate the named JSON format and return the legacy expanded format.

        Default composition checks correspond to baseline sections 6.1.2–4;
        card-text exceptions (6.1.5) remain unsupported.
        """
        header(document)
        oshi = document.get('oshi')
        require(isinstance(oshi, dict), 'Missing Oshi object')
        require(self.definition(oshi.get('card_id'))['card_type'] == 'oshi', 'Invalid Oshi type')
        # The simulator's opaque selector is retained but not interpreted.
        require(integer(oshi.get('source_selector')), 'Invalid Oshi source_selector')
        result = {'oshi': oshi['card_id']}
        for key, out, total, types in [('main_deck', 'deck', 50, {'holomem', 'support'}),
                                     ('cheer_deck', 'cheer', 20, {'cheer'})]:
            rows = document.get(key)
            require(isinstance(rows, list), f'Missing {key}')
            expanded, seen = [], set()
            for row in rows:
                require(isinstance(row, dict), f'{key}: invalid row')
                cid, qty = row.get('card_id'), row.get('quantity')
                card = self.definition(cid)
                require(cid not in seen, f'{key}: duplicate card entry {cid}')
                seen.add(cid)
                require(integer(qty, 1) and qty <= total, f'{cid}: invalid quantity')
                require(integer(row.get('source_selector')), f'{cid}: invalid source_selector')
                require(card['card_type'] in types, f'{cid}: invalid zone card type')
                copy_limit = card.get('copy_limit', 4)
                require(integer(copy_limit, 1), f'{cid}: invalid copy_limit')
                require(key != 'main_deck' or qty <= copy_limit, f'{cid}: exceeds {copy_limit}-copy limit')
                expanded.extend([cid] * qty)
            require(len(expanded) == total, f'{key}: expected {total}, got {len(expanded)}')
            result[out] = expanded
        return result

    def load_deck(self, path):
        document = read_json(path)
        expanded = self.expand_deck(document)
        self.registered_main_lists[expanded['oshi']] = tuple(sorted(expanded['deck']))
        return document

    def readiness(self):
        return {'dataset_id': self.dataset_id, 'cards': len(self._cards),
                'effect_text_entries': len(self._effects), 'implemented_effects': len(BOUND) if self.bindings_verified else 0,
                'full_gameplay_ready': self.bindings_verified, 'available_profile': 'start01' if self.bindings_verified else 'setup_preview',
                'pending_effect_ids': [] if self.bindings_verified else list(self._effects)}
