"""Standalone M1a report suite: no game start or complete opening sequence.

Place this file in <project>/tests/. Run from the project root:
    python -m unittest discover -s tests -p test_progress_report_components.py -v
Or capture structured evidence without any third-party dependency:
    python tests/test_progress_report_components.py --json-out report_results.json

Historical component cases retained for BASIC; F09 now checks disabled skills. Real failures are not marked expected.
Synthetic fixtures describe ordinary component contracts; real-data tests compare
the parsed attributes to the supplied JSON, not to an external official database.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import platform
import random
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import db
from engine.card import Card
from engine.deck_validator import validate_and_prepare_deck
from engine.enums import BloomCode, TurnPhase
from engine.game import Game, GamePhase
from engine.player_side import PlayerSide


def case(cid, title, expected, reference="Component contract"):
    def decorate(func):
        func.report_meta = dict(id=cid, title=title, expected=expected, reference=reference)
        return func
    return decorate


def make_card(cid=1, kind="Holomem", **overrides):
    raw = dict(cardType=kind, name=["Test member"], color=["White"], tags=["Test"],
               level=0, hp=100, batonPassCost=1, arts=[], life=5)
    raw.update(overrides)
    with patch("engine.card.get_card_raw_data", return_value=deepcopy(raw)):
        return Card("synthetic-" + str(cid), cid)


def make_side(pid="A", level=0):
    return PlayerSide(pid, pid, make_card(1, "Oshi"),
                      [make_card(i + 2, level=level) for i in range(50)],
                      [make_card(i + 52, "Cheer") for i in range(20)], random.Random(42))


def prepared_game(phase=GamePhase.PLAYING, step=TurnPhase.DRAW):
    """Inject a small state directly. Never call start or complete setup."""
    a, b = make_side(), make_side("B")
    game = Game(a, b, seed=42)
    game.phase, game.turn_phase = phase, step
    game.first_player_id, game.second_player_id = "A", "B"
    game.active_player, game.passive_player = a, b
    game.setup_player_index = 0
    if phase == GamePhase.PLAYING:
        game.current_turn = 1
        a.is_turn = True
        for side in (a, b):
            side.preliminary_phase = False
            side.in_mulligans = False
            side.zones["Center"] = side.deck.pop(0)
            side.zones["Center"].onstage = True
            side.life = side.cheer_deck[:5]
            del side.cheer_deck[:5]
            for c in side.life:
                c.trulyHide()
    return game


def prepared_hand(side):
    side.hand = side.deck[:7]
    del side.deck[:7]
    side.starting_hand_drawn = True


def snapshot(game):
    # Physical state, including private zones, is compared inside the test only.
    return deepcopy({
        "phase": game.phase, "turn_phase": game.turn_phase,
        "events": game.public_events, "game_over": game.game_over,
        "players": {pid: {key: [c.id for c in getattr(side, key)]
                          for key in ("deck", "hand", "cheer_deck", "life")}
                    for pid, side in game.players.items()},
        "observations": [game.observation_for(p) for p in game.players],
    })


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((ROOT / "data/cardData.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.observed = ""
        # These guards also run when the standard unittest CLI is used.
        for owner, name in ((Game, "start"), (Game, "_complete_setup"),
                            (PlayerSide, "draw_starting_hand"),
                            (PlayerSide, "setup_life_cards")):
            guard = patch.object(owner, name, side_effect=AssertionError(
                "Game-start/opening orchestration is excluded from this report."))
            guard.start()
            self.addCleanup(guard.stop)
        self.old_db = db._CARD_DATABASE
        db._CARD_DATABASE = deepcopy(self.raw)
        self.addCleanup(setattr, db, "_CARD_DATABASE", self.old_db)

    def note(self, text):
        self.observed = text

    def verify_type(self, kind):
        entries = [(n, raw) for n, raw in self.raw.items() if raw["cardType"] == kind]
        self.assertTrue(entries)
        for index, (number, raw) in enumerate(entries):
            with self.subTest(card=number):
                c = Card(number, index + 1)
                self.assertFalse(c.error)
                self.assertEqual(c.number, number)
                self.assertEqual(c.cardType, kind)
                for key, default in (("name", ["Unnamed"]), ("tags", []), ("extraNames", [])):
                    self.assertEqual(getattr(c, key), raw.get(key, default))
                colors = raw.get("color", [])
                colors = colors if isinstance(colors, list) else ([colors] if colors else [])
                self.assertEqual(c.color, colors)
                if kind == "Holomem":
                    for attr, key, default in (("hp", "hp", 100), ("level", "level", 0),
                                               ("baton_pass_cost", "batonPassCost", 1)):
                        self.assertEqual(getattr(c, attr), raw.get(key, default))
                    self.assertEqual(c.buzz, bool(raw.get("buzz", False)))
                    self.assertEqual(c.arts, {art.get("artIndex", 0): art for art in raw.get("arts", [])})
                    self.assertEqual(c.effects, raw.get("effects", []))
                    self.assertEqual(c.effect_marker, raw.get("effect"))
                elif kind == "Oshi":
                    self.assertEqual(c.life, raw.get("life", 5))
                    self.assertEqual(c.skills, raw.get("skills", []))
                    regular = [s["cost"] for s in raw.get("skills", []) if not s.get("stageSkill") and not s.get("sp")]
                    special = [s["cost"] for s in raw.get("skills", []) if not s.get("stageSkill") and s.get("sp")]
                    self.assertEqual(c.skill_cost, regular[-1] if regular else 0)
                    self.assertEqual(c.spskill_cost, special[-1] if special else 0)
                elif kind == "Support":
                    self.assertEqual(c.limited, bool(raw.get("limited", False)))
                    self.assertEqual(c.supportType, raw.get("supportType", "Event"))
                else:
                    self.assertEqual(c.cheer_color, colors[0] if colors else "COLORLESS")
        self.note(f"Compared {len(entries)} {kind} records with JSON; selected fields agree.")

    @case("A01", "Character-card attributes", "All supplied Holomem records retain identity, names, colour, tags, level, HP, costs and attack metadata.", "Supplied JSON; Card parser")
    def test_A01(self):
        self.verify_type("Holomem")

    @case("A02", "Leader-card attributes", "All supplied Oshi records retain Life, skills and regular/special costs.", "Supplied JSON; Card parser")
    def test_A02(self):
        self.verify_type("Oshi")

    @case("A03", "Support-card attributes", "All supplied Support records retain subtype, limited flag, tags and alternate names.", "Supplied JSON; Card parser")
    def test_A03(self):
        self.verify_type("Support")

    @case("A04", "Resource-card attributes", "All supplied Cheer records normalize colour and retain resource colour.", "Supplied JSON; Card parser")
    def test_A04(self):
        self.verify_type("Cheer")

    @case("A05", "Readable real-card example", "hBP01-009: Amane Kanata, White, Debut, HP 90, switch cost 1; attack 0 costs W and deals 40.", "Supplied JSON hBP01-009; not official-source verification")
    def test_A05(self):
        c = Card("hBP01-009", 900)
        self.assertEqual((c.name, c.color, c.level, c.hp, c.baton_pass_cost),
                         (["Amane Kanata"], ["White"], 0, 90, 1))
        self.assertEqual((c.arts[0]["cost"], c.arts[0]["damage"]), ("W", 40))
        self.note("Amane Kanata; White; level 0; HP 90; switch cost 1; attack W / 40.")

    @case("A06", "Colour input formats", "String White and list [White] both load as [White]; absent colour is empty.")
    def test_A06(self):
        self.assertEqual(make_card(color="White").color, ["White"])
        self.assertEqual(make_card(color=["White"]).color, ["White"])
        self.assertEqual(make_card(color=None).color, [])
        self.note("String, list and empty colour inputs normalize as expected.")

    @case("A07", "Unknown card identifier", "Missing database record is flagged as an error, with safe default type/name.")
    def test_A07(self):
        with redirect_stdout(io.StringIO()):
            c = Card("nonexistent-test-record", 1)
        self.assertTrue(c.error)
        self.assertEqual((c.cardType, c.name), ("Unknown", ["Unnamed"]))
        self.note("error=True; type=Unknown; name=Unnamed.")

    @case("A08", "Duplicate attack identifiers", "Two attacks with the same index are rejected with ValueError.")
    def test_A08(self):
        with self.assertRaises(ValueError):
            make_card(arts=[{"artIndex": 0}, {"artIndex": 0}])
        self.note("Duplicate attack index rejected.")

    @case("A09", "Independent physical copies", "Two copies of one card have different IDs and independent damage/attachment state.")
    def test_A09(self):
        a, b = Card("hBP01-009", 1), Card("hBP01-009", 2)
        a.add_damage(20)
        a.attach(make_card(3, "Cheer"))
        self.assertNotEqual(a.id, b.id)
        self.assertEqual((b.damage, b.attached), (0, []))
        self.note("Changing copy 1 leaves copy 2 at damage 0 with no attachment.")

    @case("A10", "Attribute queries", "Name, shared name, tag and colour queries distinguish matches and non-matches.")
    def test_A10(self):
        c = make_card()
        self.assertTrue(c.has_name("Test member") and c.has_tag("Test") and c.is_color("White"))
        self.assertTrue(c.has_name_in_common(make_card(2)))
        self.assertFalse(c.has_name("Other") or c.has_tag("Other") or c.is_color("Green"))
        self.assertFalse(c.has_name_in_common(make_card(2, name=["Other"])))
        self.assertTrue(make_card(color=[]).is_colorless())
        self.note("Positive/negative attribute lookups and empty-colour query agree.")

    @case("A11", "Initial runtime state", "New character has zero damage/bonus HP, no stack/attachments and no rested/hidden/onstage/Bloom flags.")
    def test_A11(self):
        c = make_card()
        self.assertEqual((c.damage, c.extra_hp, c.onTopOf, c.attached), (0, 0, [], []))
        self.assertFalse(any((c.rested, c.faceDown, c.trulyHidden, c.onstage, c.bloomed_this_turn)))
        self.note("Fresh runtime state is clear and independent of printed attributes.")

    @case("A12", "Effect metadata retained", "Effect marker, effects list and attack advantage metadata survive parsing; no effect is executed.")
    def test_A12(self):
        art = {"artIndex": 3, "damage": 30, "advantage": "Red", "advantageAmount": 20}
        c = make_card(effect=True, effects=["synthetic effect marker"], arts=[art])
        self.assertEqual((c.effect_marker, c.effects, c.arts[3]), (True, ["synthetic effect marker"], art))
        self.note("Effect and advantage fields retained as data only.")

    @case("A13", "Physical and illustration identifiers", "Card number, runtime ID and requested art index are retained independently.", "Storage only; illustration existence/rendering not validated")
    def test_A13(self):
        c = Card("hBP01-009", 73, art_index=2)
        self.assertEqual((c.number, c.id, c.art_index), ("hBP01-009", 73, 2))
        self.note("Number hBP01-009; physical ID 73; requested art index 2 retained.")

    def valid_deck(self):
        names = [n for n, raw in self.raw.items() if raw["cardType"] == "Holomem" and raw.get("level") == 0]
        return {"oshi": next(n for n, r in self.raw.items() if r["cardType"] == "Oshi"),
                "deck": [n for n in names[:13] for _ in range(4)][:50],
                "cheer": [next(n for n, r in self.raw.items() if r["cardType"] == "Cheer")] * 20}

    @case("B01", "Accept a structurally valid deck", "One leader, 50 main cards and 20 resource cards produce 71 distinct physical instances.", "Rules 6.1.2-6.1.4; no card-text exceptions")
    def test_B01(self):
        o, d, c, valid, _ = validate_and_prepare_deck(self.valid_deck())
        self.assertTrue(valid)
        cards = [o, *d, *c]
        self.assertEqual((len(d), len(c), len({x.id for x in cards}), len({id(x) for x in cards})), (50, 20, 71, 71))
        self.note("Accepted; 1 + 50 + 20 instances, 71 distinct IDs within the player.")

    @case("B02", "Reject wrong deck sizes", "Main deck of 49/51 or Cheer deck of 19/21 cards is rejected.", "Rules 6.1.3.2, 6.1.4.2")
    def test_B02(self):
        for key in ("deck", "cheer"):
            for delta in (-1, 1):
                d = self.valid_deck()
                if delta < 0:
                    d[key].pop()
                else:
                    d[key].append(d[key][0])
                self.assertFalse(validate_and_prepare_deck(d)[3])
        self.note("All four size violations rejected.")

    @case("B03", "Reject missing or invalid leader", "Absent leader or a resource card in the leader slot is rejected.", "Rule 6.1.2")
    def test_B03(self):
        d = self.valid_deck()
        for value in (None, d["cheer"][0]):
            d["oshi"] = value
            self.assertFalse(validate_and_prepare_deck(d)[3])
        self.note("Both invalid leader selections rejected.")

    @case("B04", "Reject unknown or misplaced cards", "Unknown main card, resource/leader in main deck and character in Cheer deck are rejected.", "Rules 6.1.3.1, 6.1.4.1")
    def test_B04(self):
        for value in ("unknown", self.valid_deck()["cheer"][0], self.valid_deck()["oshi"]):
            d = self.valid_deck(); d["deck"][0] = value
            self.assertFalse(validate_and_prepare_deck(d)[3])
        d = self.valid_deck(); d["cheer"][0] = d["deck"][0]
        self.assertFalse(validate_and_prepare_deck(d)[3])
        self.note("All four unknown/type violations rejected.")

    @case("B05", "Default four-copy restriction", "Five copies of an ordinary four-copy main card are rejected.", "Rule 6.1.4.3; exceptions under 6.1.5 not tested")
    def test_B05(self):
        d = self.valid_deck()
        ordinary = next(n for n, r in self.raw.items() if r["cardType"] == "Support" and r.get("cardLimit") == 4)
        d["deck"][:5] = [ordinary] * 5
        self.assertFalse(validate_and_prepare_deck(d)[3])
        self.note("Five copies rejected; card-text exceptions remain outside this validator.")

    @case("C01", "Add and clear damage", "Damage accumulates 20 + 30 = 50, then clearing resets it to zero.", "Rules 5.22.1, 5.23.2")
    def test_C01(self):
        c = make_card(); c.add_damage(20); c.add_damage(30)
        self.assertEqual(c.damage, 50)
        c.clear_damage(); self.assertEqual(c.damage, 0)
        self.note("Damage 0 -> 20 -> 50 -> 0.")

    @case("C02", "Damage cannot become negative after recovery", "Reducing 20 damage by 50 leaves zero, not a negative value.", "Rule 5.23.1.1; signed helper usage")
    def test_C02(self):
        c = make_card(); c.add_damage(20); c.add_damage(-50)
        self.assertEqual(c.damage, 0)
        self.note("Damage 20 -> 0 after reduction of 50.")

    @case("C03", "Large damage is not silently capped", "A direct addition of 1,200 damage records 1,200.", "Rules 5.22.1 and 1.3.2.4; boundary probe")
    def test_C03(self):
        c = make_card(); c.add_damage(1200)
        self.note(f"Expected 1200; recorded {c.damage} (BASIC removes the old 999 cap).")
        self.assertEqual(c.damage, 1200)

    @case("C04", "Temporary HP bookkeeping", "Bonus HP increases, is floored at zero by this helper and can be cleared.", "Current helper contract, not a full continuous-effect ruling")
    def test_C04(self):
        c = make_card(); c.add_extra_hp(30)
        self.assertEqual(c.extra_hp, 30)
        c.add_extra_hp(-50); self.assertEqual(c.extra_hp, 0)
        c.add_extra_hp(10); c.clear_extra_hp(); self.assertEqual(c.extra_hp, 0)
        self.note("Bonus HP 0 -> 30 -> 0 -> 10 -> 0.")

    @case("C05", "Rest and ready a stack", "Resting/readiness propagates to underlying cards and repeated calls are harmless.")
    def test_C05(self):
        top, base = make_card(1), make_card(2)
        top.onTopOf = [base]
        top.rest(); top.rest(); self.assertTrue(top.rested and base.rested)
        top.unrest(); top.unrest(); self.assertFalse(top.rested or base.rested)
        self.note("Both cards rest, then both become ready; repeat calls preserve state.")

    @case("C06", "Hide and reveal a card", "Face-down and fully hidden flags are set appropriately; reveal clears both.")
    def test_C06(self):
        c = make_card(); c.flipDown()
        self.assertTrue(c.faceDown); self.assertFalse(c.trulyHidden)
        c.trulyHide(); self.assertTrue(c.faceDown and c.trulyHidden)
        c.flipUp(); self.assertFalse(c.faceDown or c.trulyHidden)
        self.note("Face-down, fully hidden and face-up states behave as specified.")

    @case("C07", "Attach a resource card", "Attachment records its host ID and readies the attached card.", "Primitive attachment; no cost/phase enforcement")
    def test_C07(self):
        host, cheer = make_card(10), make_card(11, "Cheer")
        cheer.rest(); host.attach(cheer)
        self.assertEqual(host.attached, [cheer]); self.assertEqual(cheer.attachedTo, 10)
        self.assertFalse(cheer.rested)
        self.note("One attachment; host ID 10; attached card ready.")

    @case("C08", "Bloom eligibility: normal upgrade", "Same-name Debut to first-level upgrade returns OK with damage below new HP.", "Partial check of rule 8.3.3")
    def test_C08(self):
        old, new = make_card(1), make_card(2, level=1, hp=120)
        old.damage = 30
        self.assertEqual(new.can_bloom(old), BloomCode.OK)
        self.note("Debut -> level 1, same name, damage 30 < HP 120: OK.")

    @case("C09", "Bloom eligibility: rejection cases", "Different name, Spot target and damage equal to new HP return No.", "Partial checks of rules 8.3.2-8.3.3")
    def test_C09(self):
        new = make_card(2, level=1)
        for old in (make_card(1, name=["Other"]), make_card(1, level=-1)):
            self.assertEqual(new.can_bloom(old), BloomCode.No)
        old = make_card(); old.damage = 100
        self.assertEqual(new.can_bloom(old), BloomCode.No)
        self.note("All three incompatible upgrade cases return No.")

    @case("C10", "Bloom eligibility: special return codes", "Skipping a level returns Skip; already upgraded this turn returns Instant, not OK.", "Helper status codes; not authorization for a legal player action")
    def test_C10(self):
        old = make_card()
        self.assertEqual(make_card(2, level=2).can_bloom(old), BloomCode.Skip)
        old.bloomed_this_turn = True
        self.assertEqual(make_card(3, level=1).can_bloom(old), BloomCode.Instant)
        self.note("Skip and Instant are distinguishable from ordinary OK.")

    @case("C11", "Bloom state transfer", "Upgrade keeps damage, bonus HP, rest state and attachments; old card joins the stack.", "Primitive state transfer; rule 5.13 context")
    def test_C11(self):
        old, new, cheer = make_card(1), make_card(2, level=1), make_card(3, "Cheer")
        old.damage = 20; old.extra_hp = 30; old.rest(); old.attach(cheer)
        new.bloom(old)
        self.assertEqual((new.damage, new.extra_hp), (20, 30))
        self.assertTrue(new.rested and new.bloomed_this_turn and new.onstage)
        self.assertEqual(new.onTopOf, [old]); self.assertEqual(new.attached, [cheer])
        self.assertEqual((old.damage, old.attached, cheer.attachedTo), (0, [], new.id))
        self.note("Damage 20, bonus HP 30, rest state and resource transferred to upgrade.")

    @case("C12", "Remove the top upgrade", "Underlying card is restored with current damage, bonus HP and attachments; empty stack returns None.", "Primitive unbloom operation; timing not tested")
    def test_C12(self):
        old, top = make_card(1), make_card(2, level=1)
        top.bloom(old); top.damage = 40; top.extra_hp = 10; top.attach(make_card(3, "Cheer"))
        restored = top.unbloom()
        self.assertIs(restored, old)
        self.assertEqual((old.damage, old.extra_hp, len(old.attached)), (40, 10, 1))
        self.assertFalse(top.onstage); self.assertTrue(old.onstage)
        self.assertIsNone(top.unbloom())
        self.note("Base restored with damage 40, bonus HP 10 and one resource; empty stack returns None.")

    @case("D01", "Shuffle each deck", "Seeded shuffles are repeatable and preserve all physical card IDs.", "Component shuffle; game initialization not invoked")
    def test_D01(self):
        a, b = make_side(), make_side()
        for method, zone in (("shuffle_deck", "deck"), ("shuffle_cheer_deck", "cheer_deck")):
            before = [c.id for c in getattr(a, zone)]
            getattr(a, method)(); getattr(b, method)()
            after = [c.id for c in getattr(a, zone)]
            self.assertCountEqual(before, after)
            self.assertNotEqual(before, after)
            self.assertEqual(after, [c.id for c in getattr(b, zone)])
        self.note("Both decks shuffled reproducibly without missing or duplicated IDs.")

    @case("D02", "Draw requested cards", "Drawing three moves exactly the top three into the hand in order.", "Rule 5.7; component operation")
    def test_D02(self):
        s = make_side(); expected = s.deck[:3]
        self.assertTrue(s.draw_card(3)); self.assertEqual(s.hand, expected)
        self.assertEqual(len(s.deck), 47)
        self.note("Hand 0 -> 3; deck 50 -> 47; top-card order preserved.")

    @case("D03", "Partial and empty generic draw", "Drawing beyond available cards moves what remains and returns False without deck-out.", "Rules 1.3.2, 5.7; distinct from mandatory draw")
    def test_D03(self):
        s = make_side(); s.deck = s.deck[:2]
        self.assertFalse(s.draw_card(5)); self.assertEqual(len(s.hand), 2)
        self.assertFalse(s.draw_card()); self.assertFalse(s.deck_out_triggered)
        self.note("Two available cards drawn; empty draw False; no mandatory-draw loss flag.")

    @case("D04", "Draw argument boundaries", "Zero/negative counts are no-ops; non-integer and Boolean counts raise TypeError.", "Rule 1.3.2.2; API type contract")
    def test_D04(self):
        s = make_side(); before = list(s.deck)
        for count in (0, -1):
            self.assertTrue(s.draw_card(count))
        for count in (True, 1.5, "1"):
            with self.assertRaises(TypeError):
                s.draw_card(count)
        self.assertEqual(s.deck, before); self.assertEqual(s.hand, [])
        self.note("All five boundary inputs leave cards unchanged; invalid types rejected.")

    @case("D05", "Recognize a playable basic character in hand", "A Debut character makes the hand eligible; first-level/Spot/resource alone do not.", "Rule 6.2.1.9; isolated predicate")
    def test_D05(self):
        s = make_side()
        for c in (make_card(level=1), make_card(level=-1), make_card(kind="Cheer")):
            s.hand = [c]; self.assertFalse(s.has_legal_hand())
        s.hand = [make_card()]; self.assertTrue(s.has_legal_hand())
        self.note("Only a Debut character satisfies the hand predicate.")

    @case("D06", "Life card transferred to a character", "One Life card is removed from the top, revealed and attached to the selected character.", "Life movement primitive; complete Down processing excluded")
    def test_D06(self):
        g = prepared_game(); s = g.player_a; top = s.life[0]
        self.assertTrue(s.take_life_damage_to_member(1, "Center"))
        self.assertEqual(len(s.life), 4); self.assertIs(s.zones["Center"].attached[-1], top)
        self.assertFalse(top.faceDown or top.trulyHidden)
        self.note("Life 5 -> 4; the former top card is face-up and attached.")

    @case("D07", "Life transfer rejects an empty target", "Invalid/empty position returns False without consuming a Life card.")
    def test_D07(self):
        s = prepared_game().player_a; before = list(s.life)
        for zone in ("Back1", "unknown"):
            self.assertFalse(s.take_life_damage_to_member(1, zone))
        self.assertEqual(s.life, before)
        self.note("Both target errors rejected; all five Life cards retained.")

    @case("D08", "Life shortage is reported", "If only one Life card remains, requesting two moves one then reports failure.", "Current primitive contract; not full resolution timing")
    def test_D08(self):
        s = prepared_game().player_a; s.life = s.life[:1]
        self.assertFalse(s.take_life_damage_to_member(2, "Center"))
        self.assertTrue(s.life_damage_failed)
        self.assertEqual((len(s.life), len(s.zones["Center"].attached)), (0, 1))
        self.note("One transferred; Life empty; failure flag set. Operation is intentionally partial.")

    @case("D09", "Defeat predicates", "Prepared states detect no Life, no stage character and mandatory-draw failure; healthy state survives.", "Rules 11.2.1-11.2.2, 7.3.2.1; predicate only")
    def test_D09(self):
        s = prepared_game().player_a; self.assertFalse(s.check_defeat_conditions()[0])
        s.life.clear(); self.assertTrue(s.check_defeat_conditions()[0])
        s = prepared_game().player_a; s.zones["Center"] = None
        self.assertTrue(s.check_defeat_conditions()[0])
        s = prepared_game().player_a; s.deck_out_triggered = True
        self.assertTrue(s.check_defeat_conditions()[0])
        self.note("Healthy state survives; each of three independent defeat flags is recognized.")

    @case("E01", "Optional hand redraw", "A prepared seven-card hand can be exchanged once; a second exchange is rejected.", "Rules 6.2.1.7-6.2.1.7.1; isolated operation")
    def test_E01(self):
        s = make_side(); prepared_hand(s)
        self.assertTrue(s.execute_voluntary_mulligan())
        self.assertTrue(s.voluntary_mulligan_performed)
        self.assertEqual((len(s.hand), len(s.deck)), (7, 43))
        self.assertFalse(s.execute_voluntary_mulligan())
        self.assertEqual(len({id(c) for c in s.hand + s.deck}), 50)
        self.note("One exchange accepted, second rejected; 50 physical main cards conserved.")

    @case("E02", "Required hand redraw", "A prepared hand without Debut redraws seven and increments the counter once.", "Rules 6.2.1.9-6.2.1.9.2.1; reveal order excluded")
    def test_E02(self):
        s = make_side(level=1); prepared_hand(s)
        self.assertTrue(s.execute_forced_mulligan())
        self.assertEqual((len(s.hand), len(s.deck), s.forced_mulligan_count), (7, 43, 1))
        self.assertFalse(s.execute_voluntary_mulligan())
        self.note("Required exchange yields 7 cards and count 1; later optional exchange rejected.")

    @case("E03", "Redraw rejection and limit", "A valid hand cannot be forcibly redrawn; six redraws lose only if Debut is still absent.", "Rule 6.2.1.9.1; isolated checks")
    def test_E03(self):
        s = make_side(); prepared_hand(s)
        self.assertFalse(s.execute_forced_mulligan())
        s.forced_mulligan_count = 6; self.assertFalse(s.must_lose_for_failed_mulligans())
        s = make_side(level=1); prepared_hand(s); s.forced_mulligan_count = 6
        self.assertTrue(s.must_lose_for_failed_mulligans()); self.assertFalse(s.execute_forced_mulligan())
        self.note("Valid hand rejected for forced redraw; only the still-invalid six-redraw hand loses.")

    @case("E04", "Place a basic character at Center", "A Debut in the prepared hand moves face-down to Center; a second placement is rejected.", "Rule 6.2.1.10.1; isolated operation")
    def test_E04(self):
        s = make_side(); prepared_hand(s); s.in_mulligans = False
        card = s.hand[0]
        self.assertTrue(s.place_center_member(card))
        self.assertIs(s.zones["Center"], card); self.assertNotIn(card, s.hand)
        self.assertTrue(card.onstage and card.faceDown)
        self.assertFalse(s.place_center_member(s.hand[0]))
        self.note("One Debut moved face-down to Center; occupied Center rejects another.")

    @case("E05", "Reject invalid Center placement", "Higher-level card, absent card and placement during redraw are rejected.", "Rule 6.2.1.10.1; component validation")
    def test_E05(self):
        s = make_side(level=1); prepared_hand(s); s.in_mulligans = False
        before = list(s.hand)
        self.assertFalse(s.place_center_member(s.hand[0]))
        self.assertFalse(s.place_center_member(make_card(999)))
        self.assertEqual(s.hand, before)
        s = make_side(); prepared_hand(s)
        self.assertFalse(s.place_center_member(s.hand[0]))
        self.note("All three invalid placement conditions rejected.")

    @case("E06", "Return redraw penalty cards in order", "Exactly two distinct chosen cards move to the deck bottom in the specified order, once.", "Rule 6.2.1.10.2")
    def test_E06(self):
        s = make_side(); prepared_hand(s); s.in_mulligans = False; s.forced_mulligan_count = 2
        chosen = [s.hand[3], s.hand[0]]
        self.assertTrue(s.apply_mulligan_penalty(chosen)); self.assertEqual(s.deck[-2:], chosen)
        self.assertEqual(len(s.hand), 5); self.assertFalse(s.apply_mulligan_penalty(s.hand[:2]))
        self.note("Two cards returned in selected order; repeated penalty rejected.")

    @case("E07", "Reject malformed penalty selections", "Wrong count, duplicate card and card outside the hand are rejected without movement.", "Rule 6.2.1.10.2; API validation")
    def test_E07(self):
        s = make_side(); prepared_hand(s); s.in_mulligans = False; s.forced_mulligan_count = 2
        before = list(s.hand), list(s.deck)
        for choice in ([s.hand[0]], [s.hand[0], s.hand[0]], [s.hand[0], make_card(999)]):
            self.assertFalse(s.apply_mulligan_penalty(choice))
            self.assertEqual((s.hand, s.deck), before)
        self.note("All three malformed selections rejected; hand/deck unchanged.")

    @case("E08", "Place a reserve character", "Prepared Back-placement phase accepts Debut/Spot, rejects higher levels and occupied positions.", "Rule 6.2.1.10.3; isolated phase")
    def test_E08(self):
        g = prepared_game(GamePhase.BACK); s = g.player_a
        s.hand = [make_card(200), make_card(201, level=-1), make_card(202, level=1)]
        for cid, zone in ((200, "Back1"), (201, "Back2")):
            g.apply_action("A", {"type": "place_back", "card_id": cid, "zone": zone})
        self.assertTrue(s.zones["Back1"].faceDown and s.zones["Back2"].faceDown)
        for cid, zone in ((202, "Back3"), (202, "Back1")):
            before = snapshot(g)
            with self.assertRaises(ValueError):
                g.apply_action("A", {"type": "place_back", "card_id": cid, "zone": zone})
            self.assertEqual(snapshot(g), before)
        self.note("Debut and Spot placed face-down; invalid level/occupied slot rejected unchanged.")

    @case("E09", "Enforce total stage capacity", "With six characters already placed, another reserve placement is rejected.", "M1a six-character stage limit")
    def test_E09(self):
        g = prepared_game(GamePhase.BACK); s = g.player_a
        s.zones["Center"] = make_card(90)
        for i in range(1, 6):
            s.zones[f"Back{i}"] = make_card(i)
        s.hand = [make_card(100)]
        self.assertEqual(g.legal_actions("A"), [{"type": "finish_back"}])
        with self.assertRaises(ValueError):
            g.apply_action("A", {"type": "place_back", "card_id": 100, "zone": "Back6"})
        self.assertIsNone(s.zones["Back6"])
        self.note("Center + five reserves fill capacity; empty Back6 still rejects a seventh character.")

    @case("E10", "Finish first player's reserve choice", "Finishing A's isolated placement phase hands the next placement choice to B without starting play.", "Isolated phase transition; final setup completion excluded")
    def test_E10(self):
        g = prepared_game(GamePhase.BACK)
        g.apply_action("A", {"type": "finish_back"})
        self.assertEqual((g.phase, g.current_player_id, g.current_turn), (GamePhase.CENTER, "B", 0))
        self.note("Next decision is B's Center placement; turn remains 0.")

    @case("E11", "Optional redraw command: accept or decline", "Either choice is accepted in a prepared A redraw phase and passes the next decision to B.", "Isolated command; opening sequence is not executed")
    def test_E11(self):
        for redraw in (False, True):
            g = prepared_game(GamePhase.VOLUNTARY_MULLIGAN)
            prepared_hand(g.player_a)
            g.apply_action("A", {"type": "voluntary_mulligan", "redraw": redraw})
            self.assertEqual(g.current_player_id, "B")
            self.assertEqual(g.player_a.voluntary_mulligan_performed, redraw)
            self.assertEqual(len(g.player_a.hand), 7)
        self.note("Accept and decline each preserve seven cards and move the decision to B.")

    @case("E12", "Place a Debut at Center", "A finalized hand with a Debut must place one.", "Holobot setup")
    def test_E12(self):
        g = prepared_game(GamePhase.CENTER)
        prepared_hand(g.player_a)
        g.player_a.in_mulligans = False
        before = snapshot(g)
        with self.assertRaises(ValueError):
            g.apply_action("A", {"type": "choose_center", "card_id": None})
        self.assertEqual(snapshot(g), before)
        self.assertTrue(all(a['card_id'] is not None for a in g.legal_actions("A")))
        chosen = g.player_a.hand[0]
        g.apply_action("A", {"type": "choose_center", "card_id": chosen.id})
        self.assertIs(g.player_a.zones["Center"], chosen)
        self.assertEqual(g.phase, GamePhase.PENALTY)

    @case("E13", "Penalty command validates identifiers", "Duplicate selected IDs are rejected; valid ordered IDs move cards and enter Back placement.", "Rule 6.2.1.10.2; isolated command")
    def test_E13(self):
        g = prepared_game(GamePhase.PENALTY); s = g.player_a
        prepared_hand(s); s.in_mulligans = False; s.forced_mulligan_count = 2
        ids = [s.hand[3].id, s.hand[0].id]; before = snapshot(g)
        with self.assertRaises(ValueError):
            g.apply_action("A", {"type": "choose_penalty", "ordered_card_ids": [ids[0], ids[0]]})
        self.assertEqual(snapshot(g), before)
        g.apply_action("A", {"type": "choose_penalty", "ordered_card_ids": ids})
        self.assertEqual([c.id for c in s.deck[-2:]], ids)
        self.assertEqual(g.phase, GamePhase.BACK)
        self.note("Duplicate IDs rejected unchanged; valid order retained; Back phase next.")

    @case("F01", "Mandatory draw command", "In a prepared Draw state, exactly one top card moves to hand and the next step is Cheer.", "Rule 7.3.2; trigger/check timing excluded")
    def test_F01(self):
        g = prepared_game(); top = g.player_a.deck[0]
        g.apply_action("A", {"type": "draw_step"})
        self.assertEqual(g.player_a.hand, [top]); self.assertEqual(g.turn_phase, TurnPhase.CHEER)
        self.assertEqual(g.public_events[-1], {"type": "hand_step_draw", "player_id": "A", "count": 1})
        self.note("One top card drawn; Cheer next; public event contains count only.")

    @case("F02", "Mandatory draw: empty versus last card", "Empty main deck causes immediate loss; successfully drawing the last card does not.", "Rule 7.3.2.1")
    def test_F02(self):
        g = prepared_game(); g.player_a.deck.clear()
        g.apply_action("A", {"type": "draw_step"})
        self.assertTrue(g.game_over); self.assertEqual(g.winner, "B")
        g = prepared_game(); g.player_a.deck = g.player_a.deck[:1]
        g.apply_action("A", {"type": "draw_step"}); self.assertFalse(g.game_over)
        self.note("Empty deck: B wins. Last card successfully drawn: no immediate loss.")

    @case("F03", "Reveal before choosing a resource target", "Top Cheer becomes publicly visible but stays in deck until a target is chosen.", "Rule 7.4.2")
    def test_F03(self):
        g = prepared_game(step=TurnPhase.CHEER); top = g.player_a.cheer_deck[0]
        count = len(g.player_a.cheer_deck)
        g.apply_action("A", {"type": "reveal_cheer"})
        self.assertIs(g.pending_cheer, top); self.assertEqual(len(g.player_a.cheer_deck), count)
        self.assertEqual(g.observation_for("B")["pending_cheer"], {"card_number": top.number})
        self.note("Top resource public; deck count unchanged; target choice pending.")

    @case("F04", "Attach the revealed resource", "Legal target receives the same resource once; deck loses one card and Main boundary is reached.", "Rule 7.4.2; Main entry only")
    def test_F04(self):
        g = prepared_game(step=TurnPhase.CHEER)
        g.apply_action("A", {"type": "reveal_cheer"}); card = g.pending_cheer
        g.apply_action("A", {"type": "attach_cheer", "zone": "Center"})
        self.assertEqual(g.player_a.zones["Center"].attached, [card])
        self.assertNotIn(card, g.player_a.cheer_deck); self.assertIsNone(g.pending_cheer)
        self.assertEqual(g.turn_phase, TurnPhase.MAIN)
        self.note("Resource moves once to Center; Main boundary reached.")

    @case("F05", "Empty resource deck", "Reveal request with an empty Cheer deck advances to Main without defeat.", "Rules 1.3.2, 7.4.2")
    def test_F05(self):
        g = prepared_game(step=TurnPhase.CHEER); g.player_a.cheer_deck.clear()
        g.apply_action("A", {"type": "reveal_cheer"})
        self.assertEqual(g.turn_phase, TurnPhase.MAIN); self.assertFalse(g.game_over)
        self.note("No resource moved; no loss; Main boundary reached.")

    @case("F06", "Wrong player or malformed command", "Non-active player, unknown player and malformed commands are rejected without state mutation.")
    def test_F06(self):
        g = prepared_game(); before = snapshot(g)
        for pid, action in (("B", {"type": "draw_step"}), ("unknown", {}),
                            ("A", None), ("A", {"type": "draw_step", "count": 2})):
            with self.assertRaises(ValueError):
                g.apply_action(pid, action)
            self.assertEqual(snapshot(g), before)
        self.assertEqual(g.legal_actions("B"), [])
        self.note("Four invalid requests rejected; inactive player has no legal action.")

    @case("F07", "Wrong order or repeated command", "Attach-before-reveal, repeat draw and repeat reveal are rejected unchanged.")
    def test_F07(self):
        g = prepared_game(); g.apply_action("A", {"type": "draw_step"})
        for action in ({"type": "draw_step"}, {"type": "attach_cheer", "zone": "Center"}):
            before = snapshot(g)
            with self.assertRaises(ValueError):
                g.apply_action("A", action)
            self.assertEqual(snapshot(g), before)
        g.apply_action("A", {"type": "reveal_cheer"}); before = snapshot(g)
        with self.assertRaises(ValueError):
            g.apply_action("A", {"type": "reveal_cheer"})
        self.assertEqual(snapshot(g), before)
        self.note("All three out-of-order/repeated commands rejected without movement.")

    @case("F08", "Invalid resource target", "Empty position, wrong-case name and unknown position are rejected without consuming the revealed resource.")
    def test_F08(self):
        g = prepared_game(step=TurnPhase.CHEER); g.apply_action("A", {"type": "reveal_cheer"})
        before = snapshot(g)
        for zone in ("Back1", "center", "unknown"):
            with self.assertRaises(ValueError):
                g.apply_action("A", {"type": "attach_cheer", "zone": zone})
            self.assertEqual(snapshot(g), before)
        self.note("All three invalid targets rejected; revealed resource retained.")

    @case("F09", "Unsupported skills are explicit", "Basic Main actions offered; Support rejected without mutation.", "BASIC scope")
    def test_F09(self):
        g = prepared_game(step=TurnPhase.MAIN); before = snapshot(g)
        self.assertIn({"type": "end_main"}, g.legal_actions("A"))
        with self.assertRaises(NotImplementedError):
            g.apply_action("A", {"type": "play_support"})
        self.assertEqual(snapshot(g), before)
        self.assertFalse(g.observation_for("A")["at_implementation_boundary"])
        self.note("Main actions offered; Support explicitly rejected; state unchanged.")

    @case("G01", "Hand and hidden-zone privacy", "Viewer sees own hand; opponent hand and both hidden deck/Life contents are omitted.", "Observation contract; selected visibility cases")
    def test_G01(self):
        g = prepared_game(); g.player_a.draw_card(); g.player_b.draw_card()
        view = g.observation_for("A")
        self.assertIsNotNone(view["players"]["A"]["hand"])
        self.assertIsNone(view["players"]["B"]["hand"])
        for s in view["players"].values():
            for key in ("deck", "cheer_deck", "life"):
                self.assertNotIn(key, s); self.assertIn(key + "_count", s)
        self.note("Own hand visible, opponent hand hidden; deck/Life counts only.")

    @case("G02", "Face-down stage privacy", "Owner sees own face-down stage card; opponent sees only a face-down marker.")
    def test_G02(self):
        g = prepared_game(); g.player_a.zones["Center"].flipDown()
        self.assertIn("card_number", g.observation_for("A")["players"]["A"]["zones"]["Center"])
        self.assertEqual(g.observation_for("B")["players"]["A"]["zones"]["Center"], {"face_down": True})
        self.note("Owner receives identity; opponent receives only face_down=True.")

    @case("G03", "Public attributes and attachments", "Face-up stage identity, rest state, damage and resource attachment are visible to the opponent.")
    def test_G03(self):
        g = prepared_game(); card = g.player_a.zones["Center"]
        card.add_damage(20); card.rest(); cheer = g.player_a.cheer_deck.pop(0); card.attach(cheer)
        view = g.observation_for("B")["players"]["A"]["zones"]["Center"]
        self.assertEqual((view["card_number"], view["damage"], view["rested"]), (card.number, 20, True))
        self.assertEqual(view["attached"], [{"card_number": cheer.number, "card_type": "Cheer"}])
        self.note("Opponent sees public identity, damage 20, rested state and attached resource.")

    @case("G04", "Observation cannot edit internal events", "Editing a nested list in a returned event log does not change the engine's log.")
    def test_G04(self):
        g = prepared_game(); g.public_events.append({"type": "test_public", "cards": ["visible"]})
        view = g.observation_for("A"); view["public_events"][-1]["cards"].append("injected")
        self.assertEqual(g.public_events[-1]["cards"], ["visible"])
        self.note("Returned nested list changed; internal event still contains only visible.")


class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []
        self.subtest_errors = {}

    def startTest(self, test):
        test._started = time.perf_counter()
        super().startTest(test)

    def record(self, test, status, detail=""):
        meta = getattr(test, test._testMethodName).report_meta
        self.records.append(dict(meta, method=test.id(), status=status,
                                 observed=test.observed or detail,
                                 detail=detail, seconds=round(time.perf_counter() - test._started, 6)))

    def addSuccess(self, test):
        super().addSuccess(test)
        self.record(test, "PASS")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.record(test, "FAIL", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self.record(test, "ERROR", self._exc_info_to_string(err, test))

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.subtest_errors.setdefault(test.id(), []).append(self._exc_info_to_string(err, test))

    def stopTest(self, test):
        if test.id() in self.subtest_errors and not any(r["method"] == test.id() for r in self.records):
            self.record(test, "FAIL", "\n".join(self.subtest_errors[test.id()]))
        super().stopTest(test)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReportTests)
    runner = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult)
    result = runner.run(suite)
    if args.json_out:
        files = sorted((ROOT / "engine").glob("*.py")) + [ROOT / "data/cardData.json", Path(__file__).resolve()]
        hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        evidence = dict(timestamp_utc=datetime.now(timezone.utc).isoformat(),
                        python=platform.python_version(), platform=platform.platform(),
                        baseline="Holobot M1a, engine unchanged", game_start_executed=False,
                        excluded_entry_points=["Game.start", "Game._complete_setup",
                                               "PlayerSide.draw_starting_hand", "PlayerSide.setup_life_cards"],
                        tests_run=result.testsRun, outcomes=dict(Counter(r["status"] for r in result.records)),
                        database_records=len(ReportTests.raw),
                        database_types=dict(Counter(r["cardType"] for r in ReportTests.raw.values())),
                        source_sha256=hashes, records=sorted(result.records, key=lambda r: r["id"]))
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
