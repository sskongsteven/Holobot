"""D01: Shuffle each deck. Run directly with Python or IntelliJ."""
from _demo_common import make_side, field, section, require, ids, run_demo


def main():
    first, repeat = make_side(), make_side()
    for title, zone, operation in [("Main deck","deck","shuffle_deck"),
                                   ("Resource deck","cheer_deck","shuffle_cheer_deck")]:
        before = ids(getattr(first,zone))
        getattr(first,operation)(); getattr(repeat,operation)()
        after = ids(getattr(first,zone))
        same_cards = sorted(before) == sorted(after)
        reproducible = after == ids(getattr(repeat,zone))
        section(title + " (seed 42; showing the first 8 copy IDs)")
        field("Before",before[:8]); field("After",after[:8])
        field("Card count",len(after))
        field("All original cards preserved",same_cards)
        field("Same seed repeats the order",reproducible)
        require(before != after and same_cards and reproducible,"Shuffle order/conservation/reproducibility check failed.")
    print("\nExpected: changed order, 50 main cards and 20 resource cards preserved.")


if __name__ == "__main__":
    raise SystemExit(run_demo('D01', 'Shuffle each deck',
                              'Shuffling changes order while keeping every physical card.', main, real=False))
