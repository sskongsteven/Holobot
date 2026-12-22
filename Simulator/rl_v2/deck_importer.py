"""Turnkey Deck Importer and 4-Gate Promotion Validator for hBP10+ Expansion Decks.

Converts holoDelta / Bushiroad / simple JSON decklists + cardData.json (and new
hBP10 custom card definitions) into CardCatalog's validated schema, lists any
unbound card effects needing @register_effect handlers, and runs a 4-Gate Promotion
Audit (Catalog -> Effect Bindings -> Invariant Fuzz -> HolobotNet-v2 Zero-Resize Match)
before hot-promoting the deck into continuous PFSP League training.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any

from engine.basic_rules import COLORS
from engine.catalog import CardCatalog, DEFAULT_DATA_DIR
from engine.effect_registry import EFFECT_REGISTRY
import engine.expansion_effects  # noqa: F401
from engine.validation import check_invariants, inventory
from rl_v2.card_encoder import DEFAULT_CARD_DATA_PATH, get_card_feature_db
from rl_v2.heuristic_bot import GenericHeuristicPolicy
from rl_v2.network import FrozenV2Bot, HolobotNetV2

LEVEL_TO_NAME = {0: 'debut', 1: '1st', 2: '2nd', -1: 'spot'}
CHAR_TO_COLOR = {k: v.lower() for k, v in COLORS.items()} | {'N': 'colorless'}


def normalize_source_deck(raw_doc: dict[str, Any], default_name: str = 'Custom Deck') -> dict[str, Any]:
    """Convert holoDelta source JSON or simple dict JSON into CardCatalog's deck format."""
    if raw_doc.get('schema_version') == '1.0.0' and isinstance(raw_doc.get('oshi'), dict):
        return raw_doc

    name = raw_doc.get('deckName') or raw_doc.get('name') or default_name

    # Parse Oshi
    raw_oshi = raw_doc.get('oshi')
    if isinstance(raw_oshi, list):
        oshi_obj = {'card_id': str(raw_oshi[0]), 'source_selector': int(raw_oshi[1]) if len(raw_oshi) > 1 else 0}
    elif isinstance(raw_oshi, str):
        oshi_obj = {'card_id': raw_oshi, 'source_selector': 0}
    elif isinstance(raw_oshi, dict):
        oshi_obj = {'card_id': str(raw_oshi['card_id']), 'source_selector': int(raw_oshi.get('source_selector', 0))}
    else:
        raise ValueError('Unrecognized oshi field in source deck.')

    def parse_section(rows_or_map) -> list[dict[str, Any]]:
        if isinstance(rows_or_map, dict):
            return [{'card_id': str(k), 'quantity': int(v), 'source_selector': 0} for k, v in rows_or_map.items()]
        out = []
        for row in rows_or_map or ():
            if isinstance(row, list):
                cid, qty = str(row[0]), int(row[1])
                sel = int(row[2]) if len(row) > 2 else 0
                out.append({'card_id': cid, 'quantity': qty, 'source_selector': sel})
            elif isinstance(row, dict):
                out.append({
                    'card_id': str(row['card_id']),
                    'quantity': int(row['quantity']),
                    'source_selector': int(row.get('source_selector', 0)),
                })
        return out

    main_rows = parse_section(raw_doc.get('deck') or raw_doc.get('main_deck'))
    cheer_rows = parse_section(raw_doc.get('cheerDeck') or raw_doc.get('cheer_deck'))
    return {
        'schema_version': '1.0.0',
        'dataset_id': raw_doc.get('dataset_id', 'holobot_expansion'),
        'name': name,
        'oshi': oshi_obj,
        'main_deck': main_rows,
        'cheer_deck': cheer_rows,
    }


def synthesize_catalog_entry(
    card_id: str,
    raw_cd: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Convert a cardData.json record (or stub a brand-new hBP10 ID) into (card_entry, effects_dict)."""
    effects: dict[str, dict[str, Any]] = {}
    if not raw_cd:
        # Generate an explicit review stub for brand-new hBP10 cards not yet in cardData.json
        stub_eid = f'{card_id}.ability.1'
        effects[stub_eid] = {
            'effect_id': stub_eid,
            'card_id': card_id,
            'kind': 'rule_text',
            'name_ja': card_id,
            'text_ja': f'TODO: Fill hBP10 card specification for {card_id}',
            'holo_power_cost': None,
            'usage_limit': None,
            'implementation_status': 'not_implemented',
            'handler_id': None,
        }
        card_entry = {
            'card_id': card_id,
            'name_ja': card_id,
            'card_type': 'holomem',
            'colors': ['white'],
            'hp': 100,
            'life': None,
            'bloom_level': 'debut',
            'is_buzz': False,
            'limited': False,
            'support_subtype': None,
            'baton_pass_cost': 1,
            'tags_ja': [],
            'arts': [],
            'effect_ids': [stub_eid],
            'stub_requires_spec': True,
        }
        return card_entry, effects

    ctype = str(raw_cd.get('cardType', 'Holomem')).lower()
    names = raw_cd.get('name') or [card_id]
    name_primary = names[0] if isinstance(names, list) and names else str(names)
    raw_cols = raw_cd.get('color') or []
    if isinstance(raw_cols, str):
        raw_cols = [raw_cols]
    colors = [c.lower() for c in raw_cols] or (['colorless'] if ctype in ('holomem', 'oshi') else [])
    tags = [str(t) for t in (raw_cd.get('tags') or ())]
    eids: list[str] = []
    arts_out: list[dict[str, Any]] = []

    if ctype == 'oshi':
        for sk in raw_cd.get('skills') or ():
            is_stage = bool(sk.get('stageSkill'))
            is_sp = bool(sk.get('sp'))
            if is_stage:
                cost_val_preview = int(sk.get('cost', 0) or 0)
                ekind = 'stage_skill'
                suffix = 'stage_skill'
                ulim = sk.get('usage_limit') if 'usage_limit' in sk else ('once_per_turn' if cost_val_preview > 0 else None)
            elif is_sp:
                ekind, suffix, ulim = 'sp_oshi_skill', 'sp_oshi', 'once_per_game'
            else:
                ekind, suffix, ulim = 'oshi_skill', 'oshi', 'once_per_turn'
            eid = f'{card_id}.{suffix}'
            cost_val = int(sk.get('cost', 0) or 0)
            effects[eid] = {
                'effect_id': eid,
                'card_id': card_id,
                'kind': ekind,
                'name_ja': suffix,
                'text_ja': sk.get('text_ja', f'{card_id} {ekind}'),
                'holo_power_cost': max(0, cost_val),
                'usage_limit': ulim,
                'implementation_status': 'not_implemented',
                'handler_id': None,
            }
            eids.append(eid)

    elif ctype == 'holomem':
        eff_marker = str(raw_cd.get('effect', '') or '').lower()
        for keyword, ekind in (('collab', 'collab'), ('bloom', 'bloom'), ('debut', 'debut'), ('gift', 'gift')):
            if keyword in eff_marker:
                eid = f'{card_id}.{ekind}'
                effects[eid] = {
                    'effect_id': eid,
                    'card_id': card_id,
                    'kind': ekind,
                    'name_ja': ekind,
                    'text_ja': f'{card_id} {ekind} effect',
                    'holo_power_cost': None,
                    'usage_limit': None,
                    'implementation_status': 'not_implemented',
                    'handler_id': None,
                }
                eids.append(eid)

        for idx, art in enumerate(raw_cd.get('arts') or (), start=1):
            aid = f'{card_id}.art.{idx}'
            cost_str = str(art.get('cost', '') or '')
            cnt = Counter(cost_str)
            cost_objs = [{'color': CHAR_TO_COLOR[ch], 'amount': amt} for ch, amt in cnt.items() if ch in CHAR_TO_COLOR]
            art_eids = []
            if art.get('hasEffect') or art.get('hasPlus') or art.get('hasMinus'):
                effects[aid] = {
                    'effect_id': aid,
                    'card_id': card_id,
                    'kind': 'art',
                    'name_ja': f'Art {idx}',
                    'text_ja': f'{card_id} Art {idx} effect',
                    'holo_power_cost': None,
                    'usage_limit': None,
                    'implementation_status': 'not_implemented',
                    'handler_id': None,
                }
                eids.append(aid)
                art_eids.append(aid)
            cbonus = None
            if art.get('advantage') and str(art['advantage']).lower() in {v.lower() for v in COLORS.values()}:
                cbonus = {
                    'target_color': str(art['advantage']).lower(),
                    'damage': max(0, int(art.get('advantageAmount', 50) or 50)),
                }
            arts_out.append({
                'art_id': aid,
                'name_ja': art.get('name', f'Art {idx}'),
                'base_damage': max(0, int(art.get('damage', 0) or 0)),
                'cost': cost_objs,
                'color_bonus': cbonus,
                'effect_ids': art_eids,
            })

    elif ctype == 'support':
        eid = f'{card_id}.ability.1'
        effects[eid] = {
            'effect_id': eid,
            'card_id': card_id,
            'kind': 'support',
            'name_ja': name_primary,
            'text_ja': f'{card_id} Support effect',
            'holo_power_cost': None,
            'usage_limit': None,
            'implementation_status': 'not_implemented',
            'handler_id': None,
        }
        eids.append(eid)

    raw_stype = str(raw_cd.get('supportType', 'event') or 'event').lower()
    if raw_stype not in ('staff', 'item', 'event', 'tool', 'mascot', 'fan'):
        raw_stype = 'event'

    raw_limit = raw_cd.get('cardLimit', 4)
    copy_limit = int(raw_limit) if raw_limit is not None else 4
    if copy_limit == -1 and ctype != 'oshi':  # unlimited Debut exception in cardData.json (2.11.2.1 / 6.1.5)
        copy_limit = 50
    elif copy_limit < 1 or ctype == 'oshi':
        copy_limit = 4

    card_entry = {
        'card_id': card_id,
        'name_ja': name_primary,
        'card_type': ctype,
        'colors': colors,
        'hp': max(1, int(raw_cd.get('hp', 100) or 100)) if ctype == 'holomem' else None,
        'life': max(1, int(raw_cd.get('life', 5) or 5)) if ctype == 'oshi' else None,
        'bloom_level': LEVEL_TO_NAME.get(int(raw_cd.get('level', 0) or 0), 'debut') if ctype == 'holomem' else None,
        'is_buzz': bool(raw_cd.get('buzz', False)) if ctype == 'holomem' else False,
        'limited': bool(raw_cd.get('limited', False)) if ctype == 'support' else False,
        'support_subtype': raw_stype if ctype == 'support' else None,
        'baton_pass_cost': max(0, int(raw_cd.get('batonPassCost', 1) or 0)) if ctype == 'holomem' else None,
        'copy_limit': copy_limit,
        'tags_ja': tags,
        'arts': arts_out,
        'effect_ids': eids,
    }
    return card_entry, effects


def import_deck_into_dataset(
    source_deck_path: Path,
    target_data_dir: Path,
    deck_slug: str | None = None,
    dataset_id: str = 'holobot_hbp10',
    card_data_path: Path = DEFAULT_CARD_DATA_PATH,
    extra_cards_path: Path | None = None,
) -> dict[str, Any]:
    """Import or merge a decklist into `target_data_dir` and report unbound effects."""
    source_deck_path = Path(source_deck_path)
    target_data_dir = Path(target_data_dir)
    slug = deck_slug or source_deck_path.stem.replace('.source', '')

    raw_deck = json.loads(source_deck_path.read_text(encoding='utf-8'))
    deck_doc = normalize_source_deck(raw_deck, default_name=slug)
    deck_doc['dataset_id'] = dataset_id

    card_db: dict[str, Any] = {}
    if Path(card_data_path).is_file():
        card_db.update(json.loads(Path(card_data_path).read_text(encoding='utf-8')))
    # Reuse any reviewed Start01 cards verbatim when shared staples (e.g. Nodoka / Cheer) appear!
    s01_cards = json.loads((DEFAULT_DATA_DIR / 'cards.json').read_text(encoding='utf-8'))['cards']
    s01_effects = json.loads((DEFAULT_DATA_DIR / 'effects.json').read_text(encoding='utf-8'))['effects']
    if extra_cards_path and Path(extra_cards_path).is_file():
        card_db.update(json.loads(Path(extra_cards_path).read_text(encoding='utf-8')))

    cards_file = target_data_dir / 'cards.json'
    effects_file = target_data_dir / 'effects.json'
    if cards_file.is_file() and effects_file.is_file():
        cards_doc = json.loads(cards_file.read_text(encoding='utf-8'))
        effects_doc = json.loads(effects_file.read_text(encoding='utf-8'))
    else:
        cards_doc = {'schema_version': '1.0.0', 'dataset_id': dataset_id, 'cards': {}}
        effects_doc = {'schema_version': '1.0.0', 'dataset_id': dataset_id, 'execution_ready': False, 'effects': {}}

    referenced_ids = [deck_doc['oshi']['card_id']]
    referenced_ids.extend(r['card_id'] for r in deck_doc['main_deck'])
    referenced_ids.extend(r['card_id'] for r in deck_doc['cheer_deck'])

    stubs = []
    for cid in dict.fromkeys(referenced_ids):
        if cid in cards_doc['cards']:
            continue
        if cid in s01_cards:
            c_copy = dict(s01_cards[cid])
            cards_doc['cards'][cid] = c_copy
            for eid in c_copy['effect_ids']:
                e_copy = dict(s01_effects[eid])
                e_copy['implementation_status'] = 'not_implemented'
                e_copy['handler_id'] = None
                effects_doc['effects'][eid] = e_copy
        else:
            c_entry, e_map = synthesize_catalog_entry(cid, card_db.get(cid))
            if c_entry.get('stub_requires_spec'):
                stubs.append(cid)
            cards_doc['cards'][cid] = c_entry
            effects_doc['effects'].update(e_map)

    target_data_dir.mkdir(parents=True, exist_ok=True)
    (target_data_dir / 'decks').mkdir(parents=True, exist_ok=True)
    cards_file.write_text(json.dumps(cards_doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    effects_file.write_text(json.dumps(effects_doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    deck_out = target_data_dir / 'decks' / f'{slug}.json'
    deck_out.write_text(json.dumps(deck_doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # Check which effects in this deck already have @register_effect handlers
    deck_eids = [
        eid
        for cid in dict.fromkeys(referenced_ids)
        for eid in cards_doc['cards'][cid]['effect_ids']
    ]
    unbound = [eid for eid in deck_eids if eid not in EFFECT_REGISTRY]
    return dict(
        deck_slug=slug,
        deck_path=str(deck_out),
        unique_cards=len(set(referenced_ids)),
        missing_card_specs=stubs,
        total_effects=len(deck_eids),
        bound_effects=len(deck_eids) - len(unbound),
        unbound_effects=unbound,
    )


def audit_deck_promotion(
    data_dir: Path,
    deck_slug: str,
    fuzz_seeds: int = 10,
    model: HolobotNetV2 | None = None,
) -> dict[str, Any]:
    """Run all 4 Deck Promotion Gates before enabling `deck_slug` in continuous training."""
    data_dir = Path(data_dir)
    # Gate 1: Catalog & Deck Schema Validation
    cat = CardCatalog.load(data_dir, effects_enabled=False)
    deck_doc = cat.load_deck(data_dir / 'decks' / f'{deck_slug}.json')
    expanded = cat.expand_deck(deck_doc)
    used_cids = {expanded['oshi'], *expanded['deck'], *expanded['cheer']}

    # Gate 2: Effect-Registry Coverage Check
    used_eids = [eid for cid in used_cids for eid in cat.definition(cid)['effect_ids']]
    unbound = [eid for eid in used_eids if eid not in EFFECT_REGISTRY]
    if unbound:
        return dict(
            ready_for_training=False,
            gate_failed='Gate 2: Unbound card effects',
            unbound_effects=unbound,
        )

    # Gate 3: Multi-Seed GenericHeuristicPolicy Full-Match Invariant Fuzz vs Start01 AZKi
    from engine.deck_validator import validate_and_prepare_deck
    from engine.game import Game
    from engine.player_side import PlayerSide

    s01_cat = CardCatalog.load(DEFAULT_DATA_DIR, effects_enabled=True)
    azki_doc = s01_cat.load_deck(DEFAULT_DATA_DIR / 'decks' / 'start01_azki.json')
    db = get_card_feature_db(cat)
    h_bot = GenericHeuristicPolicy(cat)

    invariant_checks = 0
    for s in range(fuzz_seeds):
        o_a, m_a, c_a, ok_a, err_a = validate_and_prepare_deck(deck_doc, catalog=cat)
        o_b, m_b, c_b, ok_b, err_b = validate_and_prepare_deck(azki_doc, catalog=s01_cat)
        if not ok_a or not ok_b:
            return dict(ready_for_training=False, gate_failed='Gate 1: Deck validation', error=err_a or err_b)
        side_a = PlayerSide('A', deck_doc.get('name', deck_slug), o_a, m_a, c_a)
        side_b = PlayerSide('B', 'AZKi', o_b, m_b, c_b)
        g = Game(side_a, side_b, seed=70_000 + s, rules_mode='full')
        orig = inventory(g)
        g.start()
        steps = 0
        while not g.game_over:
            pid = g.current_player_id
            act, _ = h_bot.choose(g.observation_for(pid), g.legal_actions(pid))
            g.apply_action(pid, act)
            steps += 1
            if steps > 4000:
                return dict(ready_for_training=False, gate_failed='Gate 3: Action bound exceeded', seed=70_000 + s)
        invariant_checks += check_invariants(g, orig)

    # Gate 4: Zero-Resize HolobotNet-v2 Neural Compatibility Audit
    net = model or HolobotNetV2()
    params_before = net.count_parameters()
    v2_bot = FrozenV2Bot(net, db=db, greedy=True)
    o_a, m_a, c_a, _, _ = validate_and_prepare_deck(deck_doc, catalog=cat)
    o_b, m_b, c_b, _, _ = validate_and_prepare_deck(azki_doc, catalog=s01_cat)
    g = Game(PlayerSide('A', deck_slug, o_a, m_a, c_a), PlayerSide('B', 'AZKi', o_b, m_b, c_b), seed=42, rules_mode='full')
    orig = inventory(g)
    g.start()
    while not g.game_over:
        pid = g.current_player_id
        act, _ = v2_bot.choose(g.observation_for(pid), g.legal_actions(pid))
        g.apply_action(pid, act)
    invariant_checks += check_invariants(g, orig)
    assert net.count_parameters() == params_before

    return dict(
        ready_for_training=True,
        deck_slug=deck_slug,
        unique_cards=len(used_cids),
        bound_effects=len(used_eids),
        fuzz_matches_passed=fuzz_seeds,
        neural_audit_winner=g.winner,
        invariant_checks=invariant_checks,
        network_parameters=params_before,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source_deck', type=Path, help='Path to holoDelta / JSON decklist')
    p.add_argument('--data-dir', type=Path, default=Path('data/hbp10'))
    p.add_argument('--slug', type=str, default=None)
    p.add_argument('--dataset-id', type=str, default='holobot_hbp10')
    p.add_argument('--extra-cards', type=Path, default=None, help='Optional JSON of new hBP10 card definitions')
    p.add_argument('--audit', action='store_true', help='Run all 4 Promotion Gates after importing')
    args = p.parse_args()

    summary = import_deck_into_dataset(
        args.source_deck, args.data_dir, deck_slug=args.slug,
        dataset_id=args.dataset_id, extra_cards_path=args.extra_cards,
    )
    print(json.dumps(summary, indent=2))
    if args.audit:
        audit = audit_deck_promotion(args.data_dir, summary['deck_slug'])
        print(json.dumps(audit, indent=2))


if __name__ == '__main__':
    main()
