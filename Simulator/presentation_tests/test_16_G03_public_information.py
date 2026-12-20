"""G03: Public attributes and attachments. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, field, section, require, yes_no, run_demo


def main():
    g = prepared_game(); c = g.player_a.zones["Center"]
    c.add_damage(20); c.rest(); resource = g.player_a.cheer_deck.pop(0); c.attach(resource)
    view = g.observation_for("B")["players"]["A"]["zones"]["Center"]
    section("Player B views Player A's Center character")
    field("Card number",view["card_number"])
    field("Face down",yes_no(view["face_down"]))
    field("Damage",view["damage"])
    field("Rested",yes_no(view["rested"]))
    field("Public attachments",view["attached"])
    require(view["card_number"]==c.number and view["damage"]==20 and view["rested"]
            and not view["face_down"],"Public character attributes are incorrect.")
    require(view["attached"]==[{"card_number":resource.number,"card_type":"Cheer"}],
            "Public attachment metadata is incorrect.")
    print("\nExpected: opponent can see the face-up character, damage, rest state and resource.")


if __name__ == "__main__":
    raise SystemExit(run_demo('G03', 'Public attributes and attachments',
                              'Public stage information should be visible to the opposing player.', main, real=False))
