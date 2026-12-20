"""G01: Hand and hidden-zone privacy. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, field, section, require, run_demo


def main():
    g = prepared_game()
    for pid, side in g.players.items():
        if pid == "A":
            side.hand = side.deck[:2]; del side.deck[:2]
        else:
            side.hand = side.deck[-2:]; del side.deck[-2:]
    for viewer in ("A","B"):
        view = g.observation_for(viewer)
        section("Player " + viewer + " view")
        other = "B" if viewer=="A" else "A"
        field("Own hand",[c["card_number"] for c in view["players"][viewer]["hand"]])
        opponent_hand = view["players"][other]["hand"]
        field("Opponent hand","HIDDEN" if opponent_hand is None else opponent_hand)
        expected_hand = [{"card_id": c.id, "card_number": c.number} for c in g.players[viewer].hand]
        require(view["players"][viewer]["hand"] == expected_hand and opponent_hand is None,
                "Own/opponent hand visibility is incorrect.")
        for pid, side_view in view["players"].items():
            for zone in ("deck","cheer_deck","life"):
                hidden = zone not in side_view
                field(f"Player {pid} {zone}",f"count {side_view[zone+'_count']}; contents {'HIDDEN' if hidden else 'VISIBLE'}")
                require(hidden and side_view[zone+"_count"]==len(getattr(g.players[pid],zone)),
                        "A hidden zone leaked contents or reported a wrong count.")
    print("\nExpected: each player sees only their own hand; deck and Life contents stay hidden.")


if __name__ == "__main__":
    raise SystemExit(run_demo('G01', 'Hand and hidden-zone privacy',
                              'Compare the information available to each player.', main, real=False))
