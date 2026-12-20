"""F04: Attach the revealed resource. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, TurnPhase, field, section, require, ids, run_demo


def main():
    g = prepared_game(step=TurnPhase.CHEER); s = g.player_a
    before = len(s.cheer_deck)
    g.apply_action("A",{"type":"reveal_cheer"}); resource = g.pending_cheer
    section("Before target choice: resource has been revealed")
    field("Public resource",g.observation_for("B")["pending_cheer"])
    field("Resource deck count",len(s.cheer_deck)); field("Attachments on Center",len(s.zones["Center"].attached))
    require(len(s.cheer_deck)==before,"Revealing alone should not consume the card.")
    g.apply_action("A",{"type":"attach_cheer","zone":"Center"})
    section("After choosing Center")
    field("Resource deck count",len(s.cheer_deck)); field("Attached copy IDs",ids(s.zones["Center"].attached))
    field("Pending resource",g.pending_cheer); field("Next step",g.turn_phase.name)
    require(len(s.cheer_deck)==before-1 and s.zones["Center"].attached==[resource]
            and resource not in s.cheer_deck and resource.attachedTo==s.zones["Center"].id,
            "The revealed resource did not move exactly once to Center.")
    require(g.pending_cheer is None and g.turn_phase==TurnPhase.MAIN,"Expected cleared choice and Main boundary.")
    print("\nExpected: same resource moves once to Center; demo stops at the Main boundary.")


if __name__ == "__main__":
    raise SystemExit(run_demo('F04', 'Attach the revealed resource',
                              'A revealed Cheer moves from the resource deck to a chosen character.', main, real=False))
