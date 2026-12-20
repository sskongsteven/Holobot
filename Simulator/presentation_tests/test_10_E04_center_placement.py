"""E04: Place a basic character at Center. Run directly with Python or IntelliJ."""
from _demo_common import make_side, field, section, require, label, yes_no, run_demo


def main():
    s = make_side()
    s.hand = s.deck[:7]; del s.deck[:7]
    s.starting_hand_drawn = True; s.in_mulligans = False
    chosen = s.hand[0]
    section("Before")
    field("Cards in hand",len(s.hand)); field("Center",s.zones["Center"])
    accepted = s.place_center_member(chosen)
    section("After placement")
    field("Cards in hand",len(s.hand)); field("Center",label(s.zones["Center"]))
    field("Face down",yes_no(chosen.faceDown))
    require(accepted and s.zones["Center"] is chosen and chosen not in s.hand,
            "The selected card did not move from hand to Center.")
    require(chosen.onstage and chosen.faceDown and not chosen.rested and len(s.hand)==6,
            "The placed card has an incorrect state.")
    another = s.hand[0]; before = list(s.hand)
    second = s.place_center_member(another)
    field("Second card accepted into occupied Center",second)
    require(not second and s.hand==before and s.zones["Center"] is chosen,"Occupied Center was not protected.")
    print("\nExpected: hand 7 -> 6, Center occupied face down; second placement rejected.")


if __name__ == "__main__":
    raise SystemExit(run_demo('E04', 'Place a basic character at Center',
                              'Move a Debut character from a prepared hand to the central position.', main, real=False))
