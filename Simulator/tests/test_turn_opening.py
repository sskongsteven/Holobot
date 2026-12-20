import unittest
from copy import deepcopy

from engine.enums import TurnPhase
from engine.game import GamePhase
from tests.helpers import new_game, finish_setup


class TurnOpeningTests(unittest.TestCase):
    def setUp(self):
        self.game = finish_setup(new_game())
        self.side = self.game.active_player

    def draw(self):
        self.game.apply_action("A", {"type": "draw_step"})

    def reveal(self):
        self.draw()
        self.game.apply_action("A", {"type": "reveal_cheer"})

    def snapshot(self):
        return deepcopy(self.game.observation_for("A")), [c.id for c in self.side.deck], [c.id for c in self.side.cheer_deck]

    def test_draw_moves_exactly_one_top_card(self):
        expected = self.side.deck[0]
        count = len(self.side.hand)
        self.draw()
        self.assertIs(self.side.hand[-1], expected)
        self.assertEqual(len(self.side.hand), count + 1)
        self.assertEqual(self.game.turn_phase, TurnPhase.CHEER)
        self.assertEqual(self.game.legal_actions("A"), [{"type": "reveal_cheer"}])

    def test_empty_main_deck_loses_at_hand_step(self):
        self.side.archive.extend(self.side.deck)
        self.side.deck.clear()
        self.draw()
        self.assertTrue(self.game.game_over)
        self.assertEqual(self.game.winner, "B")
        self.assertEqual(self.game.phase, GamePhase.GAME_OVER)
        self.assertEqual(self.game.legal_actions("A"), [])
        self.assertFalse(self.side.is_turn)

    def test_drawing_last_card_does_not_lose(self):
        self.side.archive.extend(self.side.deck[1:])
        self.side.deck[:] = self.side.deck[:1]
        self.draw()
        self.assertEqual(self.side.deck, [])
        self.assertFalse(self.game.game_over)

    def test_generic_draw_from_empty_deck_does_not_trigger_deck_out(self):
        self.side.deck.clear()
        self.assertFalse(self.side.draw_card())
        self.assertFalse(self.side.deck_out_triggered)

    def test_draw_identity_not_in_public_event(self):
        self.draw()
        self.assertEqual(self.game.public_events[-1],
                         {"type": "hand_step_draw", "player_id": "A", "count": 1})
        self.assertIsNone(self.game.observation_for("B")["players"]["A"]["hand"])

    def test_non_active_player_cannot_draw(self):
        before = self.snapshot()
        self.assertEqual(self.game.legal_actions("B"), [])
        with self.assertRaises(ValueError):
            self.game.apply_action("B", {"type": "draw_step"})
        self.assertEqual(before, self.snapshot())

    def test_duplicate_draw_rejected_without_mutation(self):
        self.draw()
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.draw()
        self.assertEqual(before, self.snapshot())

    def test_invalid_action_payloads_do_not_mutate(self):
        for action in (None, [], {}, {"type": "draw_step", "count": 9}, {"type": "end_turn"}):
            with self.subTest(action=action):
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    self.game.apply_action("A", action)
                self.assertEqual(before, self.snapshot())

    def test_reveal_precedes_target_selection_and_is_public(self):
        expected = self.side.cheer_deck[0]
        count = len(self.side.cheer_deck)
        self.reveal()
        self.assertIs(self.game.pending_cheer, expected)
        self.assertEqual(len(self.side.cheer_deck), count)
        self.assertFalse(expected.faceDown)
        for pid in ("A", "B"):
            self.assertEqual(self.game.observation_for(pid)["pending_cheer"],
                             {"card_number": expected.number})
        self.assertEqual({a["zone"] for a in self.game.legal_actions("A")}, {"Center", "Back1"})

    def test_cannot_attach_before_reveal(self):
        self.draw()
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.game.apply_action("A", {"type": "attach_cheer", "zone": "Center"})
        self.assertEqual(before, self.snapshot())

    def test_invalid_target_does_not_consume_revealed_cheer(self):
        self.reveal()
        for zone in ("center", "Back2", "Collab", "opponent", None):
            with self.subTest(zone=zone):
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    self.game.apply_action("A", {"type": "attach_cheer", "zone": zone})
                self.assertEqual(before, self.snapshot())

    def test_repeated_reveal_rejected(self):
        self.reveal()
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.game.apply_action("A", {"type": "reveal_cheer"})
        self.assertEqual(before, self.snapshot())

    def test_attach_moves_same_card_once_and_enters_main(self):
        self.reveal()
        cheer = self.game.pending_cheer
        count = len(self.side.cheer_deck)
        self.game.apply_action("A", {"type": "attach_cheer", "zone": "Back1"})
        target = self.side.zones["Back1"]
        self.assertEqual(len(self.side.cheer_deck), count - 1)
        self.assertNotIn(cheer, self.side.cheer_deck)
        self.assertIs(target.attached[-1], cheer)
        self.assertEqual(cheer.attachedTo, target.id)
        self.assertIsNone(self.game.pending_cheer)
        self.assertEqual(self.game.turn_phase, TurnPhase.MAIN)
        self.assertFalse(self.game.observation_for("A")["at_implementation_boundary"])
        self.assertEqual(self.game.observation_for("B")["players"]["A"]["zones"]["Back1"]["attached"],
                         [{"card_number": cheer.number, "card_type": "Cheer"}])

    def test_empty_cheer_deck_advances_without_loss(self):
        self.side.archive.extend(self.side.cheer_deck)
        self.side.cheer_deck.clear()
        self.reveal()
        self.assertFalse(self.game.game_over)
        self.assertIsNone(self.game.pending_cheer)
        self.assertEqual(self.game.turn_phase, TurnPhase.MAIN)

    def test_main_offers_actions_but_cannot_skip_to_next_turn(self):
        self.reveal()
        self.game.apply_action("A", {"type": "attach_cheer", "zone": "Center"})
        before = self.snapshot()
        self.assertIn({"type": "end_main"}, self.game.legal_actions("A"))
        with self.assertRaises(ValueError):
            self.game.apply_action("A", {"type": "end_turn"})
        self.assertEqual(before, self.snapshot())

    def test_private_zone_contents_not_serialized(self):
        view = self.game.observation_for("B")["players"]["A"]
        for key in ("life", "deck", "cheer_deck"):
            self.assertNotIn(key, view)
            self.assertIn(key + "_count", view)
        self.assertIsNone(view["hand"])


if __name__ == "__main__":
    unittest.main()
