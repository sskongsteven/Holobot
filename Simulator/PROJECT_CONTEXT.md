# Holobot project context

M3b delivers playable matches for the two supplied Start01 decks on the existing M2 turn engine. The research goal is an imperfect-information simulator for comparing decision policies and later training an agent.

- `Game` controls phases, combat, legal actions and decision ownership. `PlayerSide` owns physical zone operations. Each copy of a card has its own runtime identity.
- The default `basic` profile runs the M2 demonstration. `setup_preview` keeps the M3a pre-turn boundary. Use `start01` for the exact decks with card effects.
- JSON stores the supplied card definitions, costs, text and links. The Start01 catalogue binds each reviewed ID to a Python effect or an existing core rule. Card text and imported simulator codes remain data.
- Agents use `observation_for`, `legal_actions` and `apply_action`. Private deck inspections and private answers belong to the decision owner. Public logs can show specifically revealed cards.
- The supplied comprehensive rulebook v1.9.0 and card-specific rulings guide this pool. New cards or overlapping triggers outside this pool need their own implementation and tests.

See [effect coverage](docs/START01_EFFECTS.md), [action API](docs/ACTION_API.md), [evidence](docs/evidence/effects/) and [milestones](docs/ROADMAP.md). The next research milestone is a side-swapped baseline comparison on held-out seeds.

The Unity desktop milestone adds a human Sora seat and runs the existing AZKi policy in the local desktop bridge. Open the parent project's README for launch instructions and validation scope.

Desktop playtest update: finalized hands with a Debut must place one at Center. Setup Back placement stays optional. The desktop groups equivalent empty Back destinations and displays one public bot step at a time. The paced seed-42 desktop regression compares public events with the direct engine.

Both Start01 decks support human play in Unity. The selected seat receives its own observations and choices; game rules and the seeded deal remain shared. Desktop regression tests replay the AZKi seat on seeds 42 and 46.

Unity table selection uses locations in the human observation to filter the current legal choices. A player can narrow an attack by attacker and defender, or a Bloom by hand copy and host. The action panel commits the original versioned choice. The desktop tests cover both seats, duplicate hand cards and private inspections.

The Unity playmat groups each holomem’s visible attached Cheer by printed colour. Both seats use the same public card numbers. The desktop regression checks White and Green Cheer before and after moving one between hosts.

The Unity Art picker submits the same versioned attack choice as the action panel. The desktop bridge describes resolved public attacks and Cheer movement in order for paced playback. Desktop checks cover both seats, attack targets, damage, transfers and stale choices.

Unity offers an optional Defensive bot built on Life-aware. It compares exposed Center holomem with legal paid swaps and Blooms. The decision uses public threats and the acting seat’s own cards. See [defensive decisions and match evidence](docs/DEFENSIVE_DECISIONS.md).

Unity now offers Bloom-aware. It uses the acting seat’s legal search choices, known hosts and attached Cheer. The paired benchmark follows physical card IDs through the next own turn. [Search and Bloom findings](docs/BLOOM_DECISIONS.md)

The optional Limited Support bot uses its registered Start01 deck list, own hand and visible board to choose a Limited and its payment. The replay tool branches all legal Limited choices and holding in sampled multi-Support positions. [Limited Support results](docs/LIMITED_DECISIONS.md)

For new deck matchup measurements, run both starting orders on each seed and report the two results separately. Sora’s optional transfer policy evaluates paying for the regular Oshi and the legal Cheer destinations. [Turn order and Sora replays](docs/TURN_ORDER_AND_CHEER.md)

The Sora SP timing variant is available as a second sparring opponent. Use the frozen Sora transfer version as a reference and report both starting orders. [SP timing evidence](docs/SP_TIMING.md)

Freeze Sora transfer and AZKi Oshi as the two Start01 reference opponents for reinforcement learning. Retain Limited Support AZKi for historical comparisons. [AZKi replay and benchmark results](docs/AZKI_OSHI_REVIEW.md)

A headless masked-action training environment now uses the frozen Sora Transfer and AZKi Oshi policies. The 100-match pilot completed in both decks and starting orders. The initial 32-match PPO checkpoint won zero of eight validation games. [Run the local training and evaluation](docs/RL_START.md).

The `start01-rl-v1` baseline (`1039 -> 64 tanh -> 80` masked actor-critic, `71,825` parameters) completed 6.42M matches using a 75% rule-bot / 25% recent-snapshot curriculum. The validation-selected 5.48M checkpoint (`data/start01/ppo_v1_5480k.npz`) scored `198/400 (49.5%)` against the frozen rule bots, `337/400 (84.25%)` vs `360k`, `259/400 (64.75%)` vs `900k`, and `289/400 (72.25%)` vs `1.00M` on the reserved `--final` split (`seed 500000+`), and is playable offline in Unity (`policy="ppo"`). Intermediate run snapshots (~16.9 GB) are archived in `../Reserved_Start01_Archive/`. [Full baseline report](docs/RL_V1_BASELINE_REPORT.md).

Step 2 (`M5b` multi-deck foundation) adds modular lifecycle hooks (`engine/effect_registry.py` for `[Debut]`, `[Bloom]`, `[Gift]`, `Tool`/`Mascot`/`Fan` attachable Supports, Oshi `Stage Skill`, and bench effect damage) and `HolobotNet-v2` (`rl_v2/`: card-pool-agnostic PyTorch Entity-Set Transformer + Pointer Action-Scoring PPO + multi-worker PFSP League trainer + `GenericHeuristicPolicy`). [Architecture and usage guide](docs/HOLOBOT_NET_V2.md).
