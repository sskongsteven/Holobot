"""C11: Bloom state transfer. Run directly with Python or IntelliJ."""
from _demo_common import make_card, field, section, require, ids, yes_no, run_demo


def main():
    old, upgrade, resource = make_card(1), make_card(2,level=1), make_card(3,"Cheer")
    old.damage = 20; old.extra_hp = 30; old.rest(); old.attach(resource)
    section("Before: original character #1")
    field("Damage / bonus HP", f"{old.damage} / {old.extra_hp}")
    field("Rested", yes_no(old.rested))
    field("Attached resource IDs", ids(old.attached))
    upgrade.bloom(old)
    section("After: upgraded character #2")
    field("Damage / bonus HP", f"{upgrade.damage} / {upgrade.extra_hp}")
    field("Rested", yes_no(upgrade.rested))
    field("Attached resource IDs", ids(upgrade.attached))
    field("Underlying card IDs", ids(upgrade.onTopOf))
    field("Resource attached to copy", resource.attachedTo)
    require((upgrade.damage,upgrade.extra_hp)==(20,30) and upgrade.rested,
            "Damage, bonus HP or rest state was lost.")
    require(upgrade.onTopOf == [old] and upgrade.attached == [resource] and resource.attachedTo == 2,
            "Stack or resource transfer failed.")
    require(old.damage == 0 and old.attached == [] and upgrade.bloomed_this_turn and upgrade.onstage,
            "Old-card cleanup or upgrade flags failed.")
    print("\nExpected: damage 20, bonus HP 30 and the resource stay with the upgrade.")


if __name__ == "__main__":
    raise SystemExit(run_demo('C11', 'Bloom state transfer',
                              'An upgrade should carry forward the character state and attached resources.', main, real=False))
