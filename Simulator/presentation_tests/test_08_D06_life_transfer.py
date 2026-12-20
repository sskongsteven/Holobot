"""D06: Life card transferred to a character. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, field, section, require, ids, yes_no, run_demo


def main():
    s = prepared_game().player_a
    target = s.zones["Center"]; top = s.life[0]
    section("Before")
    field("Life cards",len(s.life)); field("Resources on Center",len(target.attached))
    field("Top Life card face down",yes_no(top.faceDown))
    success = s.take_life_damage_to_member(1,"Center")
    section("After transferring one Life card")
    field("Life cards",len(s.life)); field("Attached resource IDs",ids(target.attached))
    field("Transferred resource face up",yes_no(not top.faceDown))
    require(success and len(s.life)==4 and target.attached == [top],"Life-to-character movement failed.")
    require(not top.faceDown and not top.trulyHidden and top.attachedTo==target.id,"Transferred card visibility or host is incorrect.")
    print("\nExpected: Life 5 -> 4; the former top Life card is revealed and attached.")


if __name__ == "__main__":
    raise SystemExit(run_demo('D06', 'Life card transferred to a character',
                              'Life is a separate player reserve; its top card can become an attached resource.', main, real=False))
