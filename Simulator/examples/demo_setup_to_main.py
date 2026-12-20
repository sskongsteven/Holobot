"""Reproducible structural smoke demo; card effects are NOT resolved."""
import json
from pathlib import Path

from engine.deck_validator import validate_and_prepare_deck
from engine.enums import TurnPhase
from engine.game import Game, GamePhase
from engine.player_side import PlayerSide


def main():
    deck_list = json.loads(Path(__file__).with_name("smoke_deck.json").read_text())

    def player(pid):
        oshi, deck, cheers, valid, message = validate_and_prepare_deck(deck_list)
        if not valid:
            raise ValueError(message)
        return PlayerSide(pid, pid, oshi, deck, cheers)

    game = Game(player("A"), player("B"), seed=42)
    print("M1a structural demo: card effects disabled; stops at Main.")
    game.start()
    decisions = 0
    while not game.game_over:
        if game.phase == GamePhase.PLAYING and game.turn_phase == TurnPhase.MAIN:
            break
        pid = game.current_player_id
        actions = game.legal_actions(pid)
        if not actions:
            raise RuntimeError("Unexpected state with no available action.")
        if game.phase == GamePhase.CENTER:
            action = next(a for a in actions if a["card_id"] is not None)
        elif game.phase == GamePhase.PENALTY:
            desc = actions[0]
            action = {"type": "choose_penalty", "ordered_card_ids":
                      desc["candidate_card_ids"][:desc["count"]]}
        else:
            action = actions[0]
        game.apply_action(pid, action)
        decisions += 1
        if decisions > 100:
            raise RuntimeError("Demo exceeded its action limit.")

    view = game.observation_for("A")
    print(json.dumps({
        "seed": 42, "decisions": decisions, "phase": view["phase"],
        "turn_phase": view["turn_phase"], "current_turn": view["current_turn"],
        "first_player_id": view["first_player_id"],
        "at_implementation_boundary": view["at_implementation_boundary"],
        "opponent_hand_visible": view["players"]["B"]["hand"] is not None,
        "recent_public_events": view["public_events"][-3:],
    }, indent=2))
    if game.game_over:
        raise RuntimeError(f"Unexpected terminal state: {game.end_reason}")


if __name__ == "__main__":
    main()
