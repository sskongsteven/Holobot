import unittest
from copy import deepcopy

from engine.enums import TurnPhase
from engine.game import Game, GamePhase
from tests.helpers import make_side, new_game, finish_setup


class SetupTests(unittest.TestCase):
    def test_setup_reaches_first_draw_with_card_conservation(self):
        game = finish_setup(new_game())
        self.assertEqual(game.phase, GamePhase.PLAYING)
        self.assertEqual(game.turn_phase, TurnPhase.DRAW)
        self.assertEqual(game.current_turn, 1)
        for side in game.players.values():
            cards = [side.oshi, *side.deck, *side.hand, *side.cheer_deck, *side.life]
            cards.extend(c for c in side.zones.values() if c is not None)
            self.assertEqual(len(cards), 71)
            self.assertEqual(len({id(c) for c in cards}), 71)
            self.assertEqual(len(side.life), 5)
            self.assertTrue(all(c.faceDown for c in side.life))

    def test_selected_first_player_is_preserved(self):
        game = finish_setup(new_game(), first_id="B")
        self.assertEqual(game.current_player_id, "B")
        self.assertTrue(game.player_b.is_turn)
        self.assertFalse(game.player_a.is_turn)

    def test_seed_reproduces_setup_and_public_events(self):
        one, two = finish_setup(new_game(17)), finish_setup(new_game(17))
        self.assertEqual(one.observation_for("A"), two.observation_for("A"))
        self.assertEqual([c.id for c in one.player_a.deck],
                         [c.id for c in two.player_a.deck])

    def test_cannot_restart(self):
        game = new_game()
        game.start()
        before = deepcopy(game.observation_for("A"))
        with self.assertRaises(RuntimeError):
            game.start()
        self.assertEqual(before, game.observation_for("A"))

    def test_six_failed_redraws_then_reveal_causes_loss(self):
        game = Game(make_side("A", no_debut=True), make_side("B"), seed=0)
        game.start()
        game.apply_action(game.current_player_id, {"type": "choose_first", "first_player_id": "A"})
        for pid in ("A", "B"):
            game.apply_action(pid, {"type": "voluntary_mulligan", "redraw": False})
        self.assertTrue(game.game_over)
        self.assertEqual(game.winner, "B")
        self.assertEqual(game.player_a.forced_mulligan_count, 6)
        reveals = [e for e in game.public_events if e["type"] == "forced_mulligan_reveal"]
        self.assertEqual(len(reveals), 7)

    def test_six_redraws_with_a_debut_is_not_a_loss(self):
        side = make_side("A")
        side.draw_starting_hand()
        side.forced_mulligan_count = 6
        self.assertFalse(side.must_lose_for_failed_mulligans())

    def test_duplicate_penalty_selection_does_not_move_cards(self):
        side = make_side("A")
        side.draw_starting_hand()
        side.in_mulligans = False
        side.forced_mulligan_count = 2
        before = list(side.hand), list(side.deck)
        self.assertFalse(side.apply_mulligan_penalty([side.hand[0], side.hand[0]]))
        self.assertEqual(before, (side.hand, side.deck))

    def test_penalty_order_is_preserved_at_deck_bottom(self):
        side = make_side("A")
        side.draw_starting_hand()
        side.in_mulligans = False
        side.forced_mulligan_count = 2
        selected = [side.hand[2], side.hand[0]]
        self.assertTrue(side.apply_mulligan_penalty(selected))
        self.assertEqual(side.deck[-2:], selected)

    def test_setup_face_down_cards_are_hidden_from_opponent(self):
        game = new_game()
        game.start()
        game.apply_action(game.current_player_id, {"type": "choose_first", "first_player_id": "A"})
        for pid in ("A", "B"):
            game.apply_action(pid, {"type": "voluntary_mulligan", "redraw": False})
        choice = next(a for a in game.legal_actions("A") if a["card_id"] is not None)
        game.apply_action("A", choice)
        self.assertEqual(game.observation_for("B")["players"]["A"]["zones"]["Center"],
                         {"face_down": True})
        self.assertIn("card_number", game.observation_for("A")["players"]["A"]["zones"]["Center"])

    def test_public_event_observation_is_deeply_detached(self):
        game = new_game()
        game.public_events.append({"type": "forced_mulligan_reveal", "cards": ["public-card"]})
        view = game.observation_for("A")
        view["public_events"][0]["cards"].append("injected")
        self.assertEqual(game.public_events[0]["cards"], ["public-card"])

    def test_unknown_player_rejected_before_start(self):
        game = new_game()
        for pid in (None, "unknown"):
            with self.assertRaises(ValueError):
                game.legal_actions(pid)


if __name__ == "__main__":
    unittest.main()
