# Holobot FYP · Sora and AZKi starter matches

The Start01 demo plays the two supplied decks from setup through a win or loss. Each player uses one Oshi, 34 Holomem, 16 Support cards and 20 Cheer. The simulator resolves all 25 card-text entries in this pool, including Oshi skills, Collabs, Arts and the six entries handled by core rules.

## Run in IntelliJ

Extract the ZIP, open the folder containing this README, select a Python 3.10+ interpreter and run `presentation_tests/test_19_H03_start01_match.py` as a **Python script**. It uses the Python standard library. The console shows turn numbers, card effects, dice, attack damage and the winner.

From the project root, run any of these commands.

```bash
python presentation_tests/test_19_H03_start01_match.py --seed 42
python presentation_tests/test_19_H03_start01_match.py --seed 46
python examples/demo_start01_match.py --quiet --seed 42 --json-out match.json
python -m unittest discover -s tests -v
```

Seed 42 ends on turn 20 when AZKi (B) depletes Sora's Life. The demo takes 286 actions and passes 14,095 state checks. Returning to seed 42 reproduces the public event log and action hash on the tested runtime. The demonstration policy chooses Sora (A) to start and uses only the acting player's observations and legal choices. Win counts from this demo do not measure deck strength.

## Project files

| What to inspect | Where to look |
| --- | --- |
| Card data and deck lists | `data/start01/cards.json`, `effects.json` and `decks/` under the same directory |
| Effect behavior for individual cards | [Start01 effect coverage](docs/START01_EFFECTS.md) |
| Card timing, decisions and public observations | `engine/game.py` and [action API](docs/ACTION_API.md) |
| Executable effects and checked definitions | `engine/start01_effects.py`, `engine/start01_bindings.json` and `engine/catalog.py` |
| Zone movement, reveal and archive | `engine/player_side.py` |
| Effect tests | `tests/test_start01_effects.py` |
| Match transcript, public replay, 20 seeds and test results | [M3b evidence](docs/evidence/effects/) |

The earlier demos remain available. Run `presentation_tests/test_17_H01_basic_match.py` for the M2 effect-free match or `presentation_tests/test_18_H02_start01_setup.py` for the M3a setup-only preview. Earlier milestone evidence is in `docs/evidence/` and `docs/evidence/start01/`. The bundled PDF describes M2.
