"""E08: Place a reserve character. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, make_card, GamePhase, field, section, require, ids, run_demo


def main():
    g = prepared_game(phase=GamePhase.BACK); s = g.player_a
    s.hand = [make_card(200),make_card(201,level=-1),make_card(202,level=1)]
    section("Before")
    field("Hand copy IDs",ids(s.hand)); field("Back1 / Back2",f"{s.zones['Back1']} / {s.zones['Back2']}")
    for cid, zone in [(200,"Back1"),(201,"Back2")]:
        g.apply_action("A",{"type":"place_back","card_id":cid,"zone":zone})
    section("After allowed placements")
    field("Back1","copy #" + str(s.zones['Back1'].id) + " (Debut)")
    field("Back2","copy #" + str(s.zones['Back2'].id) + " (Spot)")
    field("Hand copy IDs",ids(s.hand))
    require(ids(s.hand)==[202] and s.zones["Back1"].id==200 and s.zones["Back2"].id==201,
            "Reserve cards did not move correctly.")
    require(s.zones["Back1"].faceDown and s.zones["Back2"].faceDown,"Placement cards should be face down.")
    section("Rejected requests")
    for description, zone in [("First-level card directly to reserve","Back3"),
                              ("Placement into occupied Back1","Back1")]:
        before_hand = list(s.hand); before_zones = dict(s.zones)
        rejected = False
        try:
            g.apply_action("A",{"type":"place_back","card_id":202,"zone":zone})
        except ValueError:
            rejected = True
        field(description,"REJECTED" if rejected else "ACCEPTED")
        require(rejected and s.hand==before_hand and s.zones==before_zones,"Invalid reserve request changed the board.")


if __name__ == "__main__":
    raise SystemExit(run_demo('E08', 'Place a reserve character',
                              'Reserve positions accept basic or Spot characters in this prepared placement phase.', main, real=False))
