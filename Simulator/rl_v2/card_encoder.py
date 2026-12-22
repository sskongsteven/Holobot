"""Universal Card Encoder schema covering the entire open-ended hOCG card pool.

Maps any hOCG card (Start01, cardData.json hBP01..hBP09, hBP10+, or custom cards)
to a fixed 86-float attribute + mechanic-signature vector and a deterministic
4096-way blake2b hash bucket, so adding new cards or sets never changes tensor
dimensions.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from engine.effect_registry import MECHANIC_TAGS, TRIGGER_KINDS, effect_signature

CARD_TYPES = ('Oshi', 'Holomem', 'Support', 'Cheer')
SUPPORT_SUBTYPES = ('Staff', 'Item', 'Event', 'Tool', 'Mascot', 'Fan')
HOLOMEM_LEVELS = (0, 1, 2, -1)  # Debut, 1st, 2nd, Spot
COLOR_NAMES = ('White', 'Green', 'Blue', 'Red', 'Yellow', 'Purple')
COST_CHARS = ('W', 'G', 'B', 'R', 'Y', 'P', 'N')

HASH_BUCKETS = 4096
# 4 (type) + 7 (support subtype + limited) + 5 (level + buzz) + 3 (hp, life, baton)
# + 7 (colors + colorless) + 24 (2 arts * 12) + 9 (3 oshi skills * 3) + 27 (11 triggers + 16 mechanics) = 86
D_CARD_STATIC = 4 + 7 + 5 + 3 + 7 + 24 + 9 + len(TRIGGER_KINDS) + len(MECHANIC_TAGS)

DEFAULT_CARD_DATA_PATH = Path(__file__).resolve().parents[1] / 'data' / 'cardData.json'


def card_hash_bucket(card_number: str | None) -> int:
    """Process-deterministic hash bucket in [1, HASH_BUCKETS-1]; 0 reserved for empty/padding."""
    if not card_number:
        return 0
    digest = hashlib.blake2b(card_number.encode('utf-8'), digest_size=2).digest()
    raw = int.from_bytes(digest, 'little')
    return 1 + (raw % (HASH_BUCKETS - 1))


def _encode_raw_entry(card_number: str, raw: dict[str, Any]) -> tuple[float, ...]:
    vec: list[float] = []
    ctype = raw.get('cardType', 'Unknown')
    vec.extend(1.0 if ctype == t else 0.0 for t in CARD_TYPES)

    # Support subtype + limited (7)
    stype = str(raw.get('supportType', '')).title() if ctype == 'Support' else ''
    vec.extend(1.0 if stype == s else 0.0 for s in SUPPORT_SUBTYPES)
    vec.append(1.0 if bool(raw.get('limited', False)) else 0.0)

    # Holomem level + buzz (5)
    level = raw.get('level', None) if ctype == 'Holomem' else None
    vec.extend(1.0 if level == lv else 0.0 for lv in HOLOMEM_LEVELS)
    vec.append(1.0 if bool(raw.get('buzz', False)) else 0.0)

    # Core scalar stats (3)
    hp = max(0.0, float(raw.get('hp', 0) or 0)) if ctype == 'Holomem' else 0.0
    life = max(0.0, float(raw.get('life', 0) or 0)) if ctype == 'Oshi' else 0.0
    raw_baton = raw.get('batonPassCost', 0) if ctype == 'Holomem' else 0
    if isinstance(raw_baton, str):
        baton = float(len(raw_baton.strip()))
    else:
        baton = max(0.0, float(raw_baton or 0))
    vec.extend((min(hp / 500.0, 1.0), min(life / 10.0, 1.0), min(baton / 5.0, 1.0)))

    # Card colours + colorless (7)
    colors = raw.get('color', []) or []
    if isinstance(colors, str):
        colors = [colors]
    norm_colors = {c.title() for c in colors if c.upper() != 'COLORLESS'}
    vec.extend(1.0 if c in norm_colors else 0.0 for c in COLOR_NAMES)
    vec.append(1.0 if (not norm_colors and ctype in ('Holomem', 'Oshi', 'Cheer')) else 0.0)

    # Up to 2 Arts: 2 * (5 scalars + 7 cost counts) = 24
    arts_list = list(raw.get('arts', []) or [])
    if isinstance(raw.get('arts'), dict):
        arts_list = [raw['arts'][k] for k in sorted(raw['arts'])]
    for slot_idx in range(2):
        if slot_idx < len(arts_list):
            art = arts_list[slot_idx]
            cost_str = str(art.get('cost', '') or '')
            dmg = max(0.0, float(art.get('damage', 0) or 0))
            has_eff = bool(art.get('effect_ids') or art.get('hasEffect') or art.get('hasPlus') or art.get('hasMinus'))
            has_adv = bool(art.get('advantage') or art.get('advantageAmount'))
            vec.extend((
                1.0,
                min(dmg / 300.0, 1.0),
                min(len(cost_str) / 6.0, 1.0),
                1.0 if has_eff else 0.0,
                1.0 if has_adv else 0.0,
            ))
            for ch in COST_CHARS:
                vec.append(min(cost_str.count(ch) / 5.0, 1.0))
        else:
            vec.extend((0.0,) * 12)

    # Oshi skills: [normal, sp, stage_skill] * [present, cost/5, is_sp_or_stage] = 9
    skills = raw.get('skills', []) or []
    normal_sk = next((s for s in skills if not s.get('sp') and not s.get('stageSkill')), None)
    sp_sk = next((s for s in skills if s.get('sp') and not s.get('stageSkill')), None)
    stage_sk = next((s for s in skills if s.get('stageSkill')), None)
    for sk, is_once_game in ((normal_sk, 0.0), (sp_sk, 1.0), (stage_sk, 0.0)):
        if sk is not None:
            raw_cost = float(sk.get('cost', 0) or 0)
            # In cardData.json, cost == -1 denotes variable X-cost skills (e.g., hBP01-005 Takane Lui).
            norm_cost = 1.0 if raw_cost < 0 else min(raw_cost / 5.0, 1.0)
            vec.extend((1.0, norm_cost, is_once_game))
        else:
            vec.extend((0.0, 0.0, 0.0))

    # Effect-Registry trigger (11) & mechanic signature (16) = 27
    eids = list(raw.get('effect_ids', []) or [])
    if not eids:
        # Infer basic trigger flags from cardData.json markers for unverified preview cards.
        eff_marker = str(raw.get('effect', '') or '').lower()
        if 'collab' in eff_marker:
            eids.append(f'{card_number}.collab')
        elif 'bloom' in eff_marker:
            eids.append(f'{card_number}.bloom')
        elif 'debut' in eff_marker:
            eids.append(f'{card_number}.debut')
        elif 'gift' in eff_marker:
            eids.append(f'{card_number}.gift')
        elif ctype == 'Support':
            eids.append(f'{card_number}.ability.1')
    trig, mech = effect_signature(eids)
    vec.extend(trig)
    vec.extend(mech)

    assert len(vec) == D_CARD_STATIC, f'Expected {D_CARD_STATIC}, got {len(vec)}'
    return tuple(vec)


class CardFeatureDB:
    """Lazy, O(1)-cached feature lookup across any CardCatalog and cardData.json."""

    ZERO_STATIC: tuple[float, ...] = (0.0,) * D_CARD_STATIC

    def __init__(self, catalogs=(), card_data_path: Path | None = DEFAULT_CARD_DATA_PATH):
        self._raw: dict[str, dict[str, Any]] = {}
        self._static_cache: dict[str, tuple[float, ...]] = {'': self.ZERO_STATIC}
        self._bucket_cache: dict[str, int] = {'': 0}
        if card_data_path and Path(card_data_path).is_file():
            data = json.loads(Path(card_data_path).read_text(encoding='utf-8'))
            if isinstance(data, dict):
                self._raw.update(data)
        for cat in catalogs:
            self.register_catalog(cat)

    def register_catalog(self, catalog) -> None:
        for cid in catalog.card_ids:
            self._raw[cid] = catalog.raw_card(cid)
            self._static_cache.pop(cid, None)

    def register_raw_card(self, card_number: str, raw_data: dict[str, Any]) -> None:
        self._raw[card_number] = dict(raw_data)
        self._static_cache.pop(card_number, None)

    def raw_of(self, card_number: str) -> dict[str, Any]:
        return self._raw.get(card_number, {})

    def static_features(self, card_number: str | None) -> tuple[float, ...]:
        if not card_number:
            return self.ZERO_STATIC
        cached = self._static_cache.get(card_number)
        if cached is not None:
            return cached
        raw = self._raw.get(card_number, {})
        encoded = _encode_raw_entry(card_number, raw) if raw else self.ZERO_STATIC
        self._static_cache[card_number] = encoded
        return encoded

    def bucket(self, card_number: str | None) -> int:
        if not card_number:
            return 0
        b = self._bucket_cache.get(card_number)
        if b is None:
            b = card_hash_bucket(card_number)
            self._bucket_cache[card_number] = b
        return b


_GLOBAL_DB: CardFeatureDB | None = None


def get_card_feature_db(catalog=None) -> CardFeatureDB:
    global _GLOBAL_DB
    if _GLOBAL_DB is None:
        from engine.catalog import CardCatalog
        start01_cat = CardCatalog.load(effects_enabled=True)
        _GLOBAL_DB = CardFeatureDB(catalogs=(start01_cat,))
    if catalog is not None:
        _GLOBAL_DB.register_catalog(catalog)
    return _GLOBAL_DB
