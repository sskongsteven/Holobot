"""C07: Attach a resource card. Run directly with Python or IntelliJ."""
from _demo_common import make_card, field, section, require, label, yes_no, run_demo


def main():
    host, resource = make_card(10), make_card(11,"Cheer")
    resource.rest()
    section("Before attachment")
    field("Character", label(host))
    field("Attached resources", len(host.attached))
    field("Resource", label(resource))
    field("Resource rested", yes_no(resource.rested))
    host.attach(resource)
    section("After attachment")
    field("Attached resources", len(host.attached))
    field("Resource attached to copy", resource.attachedTo)
    field("Resource rested", yes_no(resource.rested))
    require(host.attached == [resource] and resource.attachedTo == host.id and not resource.rested,
            "Resource was not correctly attached/readied.")
    print("\nExpected: one resource attached to character #10, ready for use.")


if __name__ == "__main__":
    raise SystemExit(run_demo('C07', 'Attach a resource card',
                              'A Cheer is a resource attached to a character.', main, real=False))
