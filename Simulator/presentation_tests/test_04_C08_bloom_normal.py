"""C08: Bloom eligibility: normal upgrade. Run directly with Python or IntelliJ."""
from _demo_common import make_card, field, section, require, BloomCode, run_demo


def main():
    old, upgrade = make_card(1), make_card(2,level=1,hp=120)
    old.damage = 30
    section("Prepared upgrade")
    field("Current name / level", f"{old.name[0]} / {old.level} (Debut)")
    field("Upgrade name / level", f"{upgrade.name[0]} / {upgrade.level} (first level)")
    field("Current damage", old.damage)
    field("Upgrade HP", upgrade.hp)
    result = upgrade.can_bloom(old)
    field("Eligibility result", result.name)
    require(result == BloomCode.OK, "The ordinary upgrade should return OK.")
    print("\nExpected: OK. This checks the card helper, not full turn restrictions.")


if __name__ == "__main__":
    raise SystemExit(run_demo('C08', 'Bloom eligibility: normal upgrade',
                              'Bloom means upgrading a character with another card of the same name.', main, real=False))
