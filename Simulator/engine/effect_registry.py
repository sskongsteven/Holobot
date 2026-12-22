"""Modular effect registry and mechanic signatures for multi-deck hOCG support.

Allows new card sets (including hBP10 constructed decks) to register triggered,
activated, attachable-Support, Oshi Stage-Skill, and continuous [Gift] handlers
without modifying Game's turn state machine, while exposing a fixed-schema
mechanic signature vector for HolobotNet-v2's Universal Card Encoder.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

TRIGGER_KINDS: tuple[str, ...] = (
    'oshi_skill',
    'sp_oshi_skill',
    'stage_skill',
    'collab',
    'debut',
    'bloom',
    'gift',
    'art',
    'support',
    'attach_support',
    'core',
)

MECHANIC_TAGS: tuple[str, ...] = (
    'draw',
    'search',
    'look_top',
    'cheer_from_deck',
    'cheer_from_archive',
    'cheer_move',
    'dmg_buff',
    'bench_damage',
    'force_swap',
    'dmg_shield',
    'hp_buff',
    'archive_recover',
    'dice',
    'holopower',
    'attach_tool',
    'baton_mod',
)

TRIGGER_INDEX = {k: i for i, k in enumerate(TRIGGER_KINDS)}
MECHANIC_INDEX = {k: i for i, k in enumerate(MECHANIC_TAGS)}


@dataclass(frozen=True)
class EffectSpec:
    effect_id: str
    trigger: str
    tags: tuple[str, ...] = ()
    # Optional callbacks for modular expansion sets (hBP01..hBP10+):
    can_activate: Callable[[Any, Any, Any], bool] | None = None
    build_actions: Callable[[Any, Any, Any], list[dict[str, Any]]] | None = None
    resolve: Callable[[Any, Any], None] | None = None
    choose: Callable[[Any, Any, dict[str, Any]], None] | None = None
    # Continuous [Gift] / attached Support (Tool, Mascot, Fan) / passive Oshi Stage Skill modifiers:
    art_damage_mod: Callable[[Any, Any, str, Any, str, int, Any], int] | None = None
    damage_taken_mod: Callable[[Any, Any, str, Any, str, int, Any], int] | None = None
    hp_mod: Callable[[Any, str, Any, Any], int] | None = None
    # hOCG ver. 1.10.0 / 1.10.1 modular hooks (do NOT change TRIGGER_KINDS or MECHANIC_TAGS lengths):
    active_zones: tuple[str, ...] | None = None  # Rule 13.5 ([領域限定], e.g. ('Center',) or ('Back',))
    baton_cost_mod: Callable[[Any, Any, str, Any, Any], int] | None = None  # Rule 8.7.2 / 10.5.2
    on_down: Callable[[Any, Any, Any, str, Any], None] | None = None  # Rule 11.3.1.1 pre-archive hook
    on_ko: Callable[[Any, Any, Any, str, Any], None] | None = None  # Opponent Downed trigger hook
    pre_game: Callable[[Any, Any, Any], None] | None = None  # Rule 6.2.1.12 pre-game setup hook
    can_stay_attached: Callable[[Any, Any, str, Any, Any], bool] | None = None  # Rule 11.4.2 Check Timing

    def __post_init__(self):
        if self.trigger not in TRIGGER_INDEX:
            raise ValueError(f'Unknown trigger kind {self.trigger!r} for {self.effect_id}')
        unknown = [t for t in self.tags if t not in MECHANIC_INDEX]
        if unknown:
            raise ValueError(f'Unknown mechanic tags {unknown!r} for {self.effect_id}')


def zone_matches(active_zones: tuple[str, ...] | None, zone: str) -> bool:
    """Evaluate Rule 13.5 [領域限定] zone restrictions ('Back' matches Back1..Back6)."""
    if not active_zones:
        return True
    if zone in active_zones:
        return True
    if 'Back' in active_zones and zone.startswith('Back'):
        return True
    return False


EFFECT_REGISTRY: dict[str, EffectSpec] = {}


def register_effect(
    effect_id: str,
    trigger: str,
    tags: tuple[str, ...] | list[str] = (),
    **callbacks,
):
    """Register an EffectSpec directly or as a decorator on a resolve function."""
    tag_tuple = tuple(tags)

    def _install(fn=None):
        kw = dict(callbacks)
        if fn is not None and 'resolve' not in kw:
            kw['resolve'] = fn
        spec = EffectSpec(effect_id=effect_id, trigger=trigger, tags=tag_tuple, **kw)
        EFFECT_REGISTRY[effect_id] = spec
        return fn if fn is not None else spec

    if callbacks or not callable(trigger):
        return _install()
    return _install


def register_decorator(
    effect_id: str,
    trigger: str,
    tags: tuple[str, ...] | list[str] = (),
    **callbacks,
):
    """Decorator variant: @register_decorator('hBP10-001.bloom', 'bloom', ('draw',))."""
    tag_tuple = tuple(tags)

    def wrapper(fn):
        kw = dict(callbacks)
        kw.setdefault('resolve', fn)
        EFFECT_REGISTRY[effect_id] = EffectSpec(
            effect_id=effect_id, trigger=trigger, tags=tag_tuple, **kw
        )
        return fn

    return wrapper


def effect_signature(effect_ids: list[str] | tuple[str, ...]) -> tuple[list[float], list[float]]:
    """Return fixed-width multi-hot (trigger_vec, mechanic_vec) for any card's effect_ids."""
    trig = [0.0] * len(TRIGGER_KINDS)
    mech = [0.0] * len(MECHANIC_TAGS)
    for eid in effect_ids or ():
        spec = EFFECT_REGISTRY.get(eid)
        if spec is not None:
            trig[TRIGGER_INDEX[spec.trigger]] = 1.0
            for t in spec.tags:
                mech[MECHANIC_INDEX[t]] = 1.0
        else:
            # Fallback heuristic from canonical effect_id suffix for unverified preview cards.
            suffix = eid.partition('.')[2]
            if suffix == 'oshi':
                trig[TRIGGER_INDEX['oshi_skill']] = 1.0
            elif suffix == 'sp_oshi':
                trig[TRIGGER_INDEX['sp_oshi_skill']] = 1.0
            elif suffix == 'stage_skill':
                trig[TRIGGER_INDEX['stage_skill']] = 1.0
            elif suffix == 'collab':
                trig[TRIGGER_INDEX['collab']] = 1.0
            elif suffix == 'debut':
                trig[TRIGGER_INDEX['debut']] = 1.0
            elif suffix == 'bloom':
                trig[TRIGGER_INDEX['bloom']] = 1.0
            elif suffix == 'gift':
                trig[TRIGGER_INDEX['gift']] = 1.0
            elif suffix.startswith('art.'):
                trig[TRIGGER_INDEX['art']] = 1.0
            elif suffix.startswith('ability.'):
                trig[TRIGGER_INDEX['support']] = 1.0
    return trig, mech
