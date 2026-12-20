"""Synthetic effect-free fixtures: test rules without relying on live card text."""
from unittest.mock import patch

from engine.card import Card
from engine.game import Game, GamePhase
from engine.player_side import PlayerSide


def make_side(pid, no_debut=False):
    def card(number, runtime_id, **raw):
        with patch("engine.card.get_card_raw_data", return_value=raw):
            return Card(number, runtime_id)

    oshi = card("test-oshi", 1, cardType="Oshi", life=5)
    deck = [
        card(f"test-main-{i // 4}", i + 2, cardType="Holomem",
             name=["Test member"], level=1 if no_debut else 0, hp=100)
        for i in range(50)
    ]
    cheers = [
        card(f"test-cheer-{i % 2}", i + 52, cardType="Cheer",
             color=["White" if i % 2 else "Green"])
        for i in range(20)
    ]
    return PlayerSide(pid, pid, oshi, deck, cheers)


def new_game(seed=42):
    return Game(make_side("A"), make_side("B"), seed=seed)


def finish_setup(game, first_id="A", place_back=True):
    game.start()
    game.apply_action(game.current_player_id,
                      {"type": "choose_first", "first_player_id": first_id})
    while not game.game_over and game.phase != GamePhase.PLAYING:
        pid = game.current_player_id
        actions = game.legal_actions(pid)
        if game.phase == GamePhase.CENTER:
            action = next(a for a in actions if a["card_id"] is not None)
        elif game.phase == GamePhase.PENALTY:
            action = {"type": "choose_penalty", "ordered_card_ids":
                      actions[0]["candidate_card_ids"][:actions[0]["count"]]}
        elif game.phase == GamePhase.BACK:
            has_back = any(game.players[pid].zones[f"Back{i}"] for i in range(1, 7))
            action = actions[1] if place_back and not has_back else actions[0]
        else:
            action = actions[0]
        game.apply_action(pid, action)
    return game
