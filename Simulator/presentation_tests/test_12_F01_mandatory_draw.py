"""F01: Mandatory draw command. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, field, section, require, TurnPhase, run_demo


def main():
    g = prepared_game(); s = g.player_a
    top = s.deck[0]; before_deck = len(s.deck); before_hand = len(s.hand)
    section("Before")
    field("Step",g.turn_phase.name); field("Deck / hand count",f"{before_deck} / {before_hand}")
    g.apply_action("A",{"type":"draw_step"})
    section("After mandatory draw")
    field("Deck / hand count",f"{len(s.deck)} / {len(s.hand)}")
    field("Drawn copy ID (owner view)",g.observation_for("A")["players"]["A"]["hand"][-1]["card_id"])
    field("Next step",g.turn_phase.name)
    field("Public draw event",g.public_events[-1])
    require(len(s.deck)==before_deck-1 and len(s.hand)==before_hand+1 and s.hand[-1] is top,
            "The mandatory draw did not move exactly the top card.")
    require(g.turn_phase==TurnPhase.CHEER,"The next step should be Cheer.")
    require(g.public_events[-1]=={"type":"hand_step_draw","player_id":"A","count":1},
            "The public event should show only the drawing player and count.")
    print("\nExpected: one card drawn; next step Cheer; card identity absent from public event.")


if __name__ == "__main__":
    raise SystemExit(run_demo('F01', 'Mandatory draw command',
                              'The active player draws one card in a prepared draw step.', main, real=False))
