# Holobot — FYP development guidance

- Read `PROJECT_CONTEXT.md` and `docs/RULE_COVERAGE.md` first.
- Use the supplied rulebook v1.9.0 as the implementation baseline; cite section
  numbers in rule-sensitive changes. Ask about genuine ambiguities, not routine edits.
- `Game` owns match timing and player decisions. Do not reintroduce `GameMatch`.
- `PlayerSide` owns zone operations; agents consume observations and actions.
- Preserve hidden information. Public logs must not contain private draw identities,
  unrevealed hands, Life contents or private deck order.
- Validate player, phase, target and cost before changing state.
- Explicitly mark unsupported rules/effects; do not silently treat them as resolved.
- Add behavior tests for rules, illegal-action atomicity and visibility changes.
- Run `python -m unittest discover -s tests -v` and the relevant demo.
- Keep `PROJECT_CONTEXT.md`, coverage and progress evidence current.
- Do not claim complete matches, official-rule conformance or AI performance
  without corresponding reproducible evidence.
