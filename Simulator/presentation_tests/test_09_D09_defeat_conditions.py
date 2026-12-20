"""D09: Defeat predicates. Run directly with Python or IntelliJ."""
from _demo_common import prepared_game, field, section, require, run_demo


def main():
    scenarios = []
    healthy = prepared_game().player_a; scenarios.append(("Healthy player",healthy,False))
    no_life = prepared_game().player_a; no_life.life.clear(); scenarios.append(("No Life cards",no_life,True))
    no_stage = prepared_game().player_a; no_stage.zones["Center"] = None; scenarios.append(("No characters on stage",no_stage,True))
    no_draw = prepared_game().player_a; no_draw.deck_out_triggered = True; scenarios.append(("Mandatory-draw failure recorded",no_draw,True))
    for title, side, expected in scenarios:
        defeated, reason = side.check_defeat_conditions()
        section(title)
        field("Result","LOSS" if defeated else "NO LOSS")
        field("Reason",reason or "No defeat condition applies.")
        require(defeated == expected,"Incorrect defeat predicate for " + title)
    print("\nExpected: healthy player survives; all three loss conditions are detected.")


if __name__ == "__main__":
    raise SystemExit(run_demo('D09', 'Defeat predicates',
                              'Check whether prepared player states satisfy a loss condition.', main, real=False))
