"""C09: Bloom eligibility: rejection cases. Run directly with Python or IntelliJ."""
from _demo_common import make_card, field, section, require, BloomCode, run_demo


def main():
    upgrade = make_card(10,level=1,hp=100)
    different = make_card(1,name=["Different character"])
    spot = make_card(2,level=-1)
    damaged = make_card(3); damaged.damage = 100
    section("Each case expects No (rejected)")
    for description, old in [("Different character name",different),
                             ("Spot character (special non-upgrading level)",spot),
                             ("Damage 100 equals upgrade HP 100",damaged)]:
        result = upgrade.can_bloom(old)
        field(description,result.name)
        require(result == BloomCode.No, description + " was not rejected.")
    print("\nA rejection is the correct result for each of these cases.")


if __name__ == "__main__":
    raise SystemExit(run_demo('C09', 'Bloom eligibility: rejection cases',
                              'Three incompatible upgrades should be refused.', main, real=False))
