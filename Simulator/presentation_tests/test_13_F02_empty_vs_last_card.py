"""F02: Mandatory draw: empty versus last card. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, field, section, require, yes_no, run_demo


def main():
    empty = prepared_game(); empty.player_a.archive.extend(empty.player_a.deck); empty.player_a.deck.clear()
    section("Case 1: deck is already empty")
    field("Deck before draw",len(empty.player_a.deck))
    empty.apply_action("A",{"type":"draw_step"})
    field("Game over",yes_no(empty.game_over)); field("Winner",empty.winner)
    field("Reason",empty.end_reason)
    require(empty.game_over and empty.winner=="B" and empty.player_a.deck_out_triggered,
            "Drawing from an empty deck should cause A to lose.")
    last = prepared_game(); s = last.player_a
    s.archive.extend(s.deck[1:]); s.deck = s.deck[:1]; top = s.deck[0]
    section("Case 2: one card remains")
    field("Deck before draw",len(s.deck))
    last.apply_action("A",{"type":"draw_step"})
    field("Deck after draw",len(s.deck)); field("Cards in hand",len(s.hand))
    field("Game over",yes_no(last.game_over)); field("Winner",last.winner)
    require(s.deck==[] and s.hand==[top] and not last.game_over and not s.deck_out_triggered,
            "Successfully drawing the last card must not immediately lose.")
    print("\nExpected: empty-deck attempt loses; successful last-card draw does not.")


if __name__ == "__main__":
    raise SystemExit(run_demo('F02', 'Mandatory draw: empty versus last card',
                              'Having no card to draw is different from successfully drawing the last card.', main, real=False))
