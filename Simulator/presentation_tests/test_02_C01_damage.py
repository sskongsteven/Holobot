"""C01: Add and clear damage. Run directly with Python or IntelliJ."""
from _demo_common import make_card, field, section, require, run_demo


def main():
    c = make_card()
    section("Damage before and after each operation")
    field("Before", c.damage)
    require(c.damage == 0, "A new card should have zero damage.")
    c.add_damage(20); field("After adding 20", c.damage)
    require(c.damage == 20, "First damage addition failed.")
    c.add_damage(30); field("After adding another 30", c.damage)
    require(c.damage == 50, "Damage did not accumulate to 50.")
    c.clear_damage(); field("After clearing damage", c.damage)
    require(c.damage == 0, "Damage was not cleared.")
    print("\nExpected: 0 -> 20 -> 50 -> 0.")


if __name__ == "__main__":
    raise SystemExit(run_demo('C01', 'Add and clear damage',
                              'Damage is stored on a character and can be cleared.', main, real=False))
