"""Shared fixtures and readable output. Keep beside all 16 demo scripts.

Only card lookup is substituted for synthetic fixtures. Operations under test
always call the actual M1a engine. No previous report/test file is required.
"""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "engine" / "game.py").is_file():
    raise SystemExit("Place the whole presentation_tests folder in your M1a project, beside engine and data.")
sys.path.insert(0, str(ROOT))

from engine.card import Card
from engine.enums import BloomCode, TurnPhase
from engine.game import Game, GamePhase
from engine.player_side import PlayerSide


def require(condition, message):
    # Explicit checks still run with Python's -O option.
    if not condition:
        raise AssertionError(message)


def field(label, value):
    print(f"  {label}: {value}")


def section(title):
    print(f"\n{title}")


def yes_no(value):
    return "Yes" if value else "No"


def ids(cards):
    return [c.id for c in cards]


def label(card):
    return f"{card.name[0]} (copy #{card.id})"


def real_card(number, cid):
    # Omit the database loader's banner from the presentation output.
    with redirect_stdout(io.StringIO()):
        card = Card(number, cid)
    require(not card.error, f"Card {number} could not be loaded.")
    return card


def make_card(cid=1, kind="Holomem", **overrides):
    raw = dict(cardType=kind, name=["Demo character"], color=["White"], tags=[],
               level=0, hp=100, batonPassCost=1, arts=[], life=5)
    if kind == "Cheer":
        raw["name"] = ["White resource"]
    elif kind == "Oshi":
        raw["name"] = ["Demo leader"]
    raw.update(overrides)
    with patch("engine.card.get_card_raw_data", return_value=deepcopy(raw)):
        return Card(f"demo-{cid}", cid)


def make_side(pid="A"):
    return PlayerSide(pid, pid, make_card(1, "Oshi"),
                      [make_card(i + 2) for i in range(50)],
                      [make_card(i + 52, "Cheer") for i in range(20)],
                      random.Random(42))


def prepared_game(phase=GamePhase.PLAYING, step=TurnPhase.DRAW):
    """Prepare a fixture, bypassing all opening routines."""
    a, b = make_side("A"), make_side("B")
    g = Game(a, b, seed=42)
    g.phase, g.turn_phase = phase, step
    g.first_player_id, g.second_player_id = "A", "B"
    g.active_player, g.passive_player = a, b
    g.setup_player_index = 0
    if phase == GamePhase.PLAYING:
        g.current_turn = 1
        a.is_turn = True
        for side in (a, b):
            side.preliminary_phase = False
            side.in_mulligans = False
            side.zones["Center"] = side.deck.pop(0)
            side.zones["Center"].onstage = True
            side.life = side.cheer_deck[:5]
            del side.cheer_deck[:5]
            for card in side.life:
                card.trulyHide()
    return g


def run_demo(cid, title, purpose, action, real=False):
    print(f"{cid} | {title}")
    print(purpose)
    print("Source: supplied card database." if real else
          "Source: prepared example cards; actual M1a engine operations.")
    print("No game-start sequence is run.")
    try:
        with ExitStack() as stack:
            for owner, name in ((Game, "start"), (Game, "_complete_setup"),
                                (PlayerSide, "draw_starting_hand"),
                                (PlayerSide, "setup_life_cards")):
                stack.enter_context(patch.object(owner, name, side_effect=AssertionError(
                    "Game-start routine was called; it is excluded from this demonstration.")))
            action()
    except Exception as exc:
        print(f"\n[FAIL] {cid}: {type(exc).__name__}: {exc}")
        return 1
    print(f"\n[PASS] {cid}: all checks in this demonstration passed.")
    return 0
