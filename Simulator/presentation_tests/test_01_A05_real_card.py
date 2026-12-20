"""A05: Readable real-card example. Run directly with Python or IntelliJ."""
from _demo_common import real_card, field, section, require, run_demo


def main():
    c = real_card("hBP01-009", 900)
    section("Loaded card attributes")
    field("Card number", c.number)
    field("Name", ", ".join(c.name))
    field("Type", c.cardType + " (character)")
    field("Colour", ", ".join(c.color))
    field("Level", f"{c.level} (Debut / basic character)")
    field("HP", c.hp)
    field("Switching cost", c.baton_pass_cost)
    field("Tags", ", ".join(c.tags))
    field("Attack 0", f"cost {c.arts[0]['cost']} (White); damage {c.arts[0]['damage']}")
    require((c.name,c.cardType,c.color,c.level,c.hp,c.baton_pass_cost) ==
            (["Amane Kanata"],"Holomem",["White"],0,90,1), "Loaded card attributes differ from the expected record.")
    require((c.arts[0]["cost"],c.arts[0]["damage"]) == ("W",40), "Attack metadata differs.")
    require(c.tags == ["JP","Gen4","Song"], "Tags differ from the expected record.")
    print("\nExpected: Amane Kanata, White, Debut, HP 90; attack W / 40.")


if __name__ == "__main__":
    raise SystemExit(run_demo('A05', 'Readable real-card example',
                              'Show the information loaded for one real character card.', main, real=True))
