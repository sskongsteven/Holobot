# Holobot • Start01 Windows table

Play either Start01 deck against the bot with colour-aware Cheer placement. The first match opens with human Sora and bot AZKi. The table opens on seed 42. Unity displays the board and sends choices to the bundled Python simulator through a private process pipe.

## First launch on Windows x64

1. Extract the whole ZIP to a writable folder such as `C:\Holobot`. Keep `Assets`, `Simulator`, `Tools`, `ProjectSettings`, and `Packages` together.
2. In Unity Hub, install Unity 6.3 LTS. The project records editor version **6000.3.0f1**. Install Windows x64 build support if Hub offers it separately.
3. In Hub, choose **Add → Add project from disk** and select **Holobot_Unity_Start01**, the folder containing `Assets`. Allow the first import to finish.
4. In the Project window open **Assets → Scenes → MatchTable**. Double-click the scene, then press **Play**. A wide Game view such as 16:9 gives the board the most room.
5. For a standalone player, exit Play mode and choose **Holobot → Build Windows demo**. Open `Builds\Windows\Holobot.exe`. To move the demo to another Windows x64 computer, copy the complete `Builds\Windows` directory.

Windows uses the included Python 3.13.9 x64 embeddable distribution in `Tools/Python`. The match and card art run offline. The Unity Editor's initial setup and licensing use the normal Unity Hub workflow.

## Reading the playmat

Both Centers face each other across the phase divider. The Back rows sit closer to the hands. Oshi and Collab occupy the sides of each front row. The outer piles show Deck, Power, Archive, Cheer and Life counts. Empty piles show a zero count. Your hand fans out along the bottom and scrolls horizontally when it outgrows the hand strip. The opposing hand shows up to ten card backs beneath the header and its full card count alongside. Hover a visible card to replace the left match log with its large preview and English text.

Attached Cheer appears on the **lower edge of its holomem**. A white medal marked **×2** and a green medal marked **×1** mean two White Cheer and one Green Cheer on that card. Each host has its own counts on both sides of the table. Hover the host to read the full colour names under **Attached Cheer**. The Cheer medals, quantities and remaining HP sit directly on the card face. All occupied stage cards, including Oshi, use the same 100 × 140 layout size as Center. The opponent’s five side piles are turned 180° and positioned opposite yours. The public top Archive card opens its pile when clicked. The **Cheer** pile at the edge is the number of cards left in the Cheer deck.

The supplied black-and-gold back marks main-deck cards, the opposing hand, face-down stage cards and Holo Power. The pastel back marks Cheer and Life. Art costs appear in the left preview with icons and text. The supplied grey ring represents colourless card identity and each colourless Art cost. Each such cost can be paid with any Cheer colour. A zero-cost Art uses the separate cost-free asset. The SP Oshi graphic appears beside a legal SP Oshi action.

All six single-colour medals are available to the renderer. The two Start01 lists use White and Green Cheer.

## First decision

Hover over a Japanese card in your opening hand to read its English gameplay summary in the left card preview. Choose **Keep opening hand** or **Redraw opening hand** from the right. On seed 42, keeping the hand advances to Center selection after AZKi keeps its own hand. Choose a Debut holomem, optionally place starting Back holomem in the first free spaces, then choose **Finish placing Back holomem**.

- Eligible cards lift slightly and glow mint. A selected card sits higher and glows gold. The same cues apply to hand cards, inspected cards, Oshi, onstage members and opposing targets. Click a card to see its actions on the right. Choosing the action on the right commits it. Click an empty spot on the playmat or press **Esc** to clear the selection and close the Art picker. You can also use **Clear selection**. In a private draft, Esc clears a locally highlighted card first. With no local highlight it discards the unconfirmed draft.
- In Performance, click your Center or Collab to open its Art picker. Each row shows the printed damage and Cheer requirement. Choose an available Art, then click a marked opposing holomem to commit the attack. **Close** dismisses the picker before you choose a target. For Bloom, click the Bloom card in hand and its host. Each copy in your hand or private inspection can be selected independently.
- When a Cheer is revealed for placement, the middle strip shows its colour. Click a mint-marked holomem to attach it immediately. This works for the Cheer step, revealed Life and effects that send the top Cheer to a chosen member. The Actions panel offers the same recipients.
- Opening-hand and end-of-phase decisions stay in **Actions**. You can also play the whole match using that panel.
- Public attacks lift the attacker in gold and the defender in mint, then display the resolved damage before the board updates. A moving medal shows where a Cheer comes from and which holomem receives it. These cues play for both seats and finish before another action can be submitted. Other bot decisions advance at roughly one-second intervals. The middle strip shows the active player and phase. The public match log records the result. A human decision pauses the bot, including during its turn. Use **Match log** to review recent public events.
- During a private deck inspection, the hand strip shows the inspected cards. Select eligible cards to take, finish the selection, then choose the bottom order or keep the remaining order. **Cancel selection** returns to the current engine decision before confirmation.
- **Rematch options → Switch to AZKi** starts a new match with you playing AZKi at the current seed. Switch back the same way. The lower board and private hand always belong to you.
- **Rematch options → Play vs Life-aware bot** selects the opponent that plans Center and Collab attacks around Life and can call a vulnerable Buzz to Center using Sora’s SP.
- **Rematch options → Play vs Defensive bot** compares staying in Center, Baton Pass and a legal Bloom for threatened 1sts, 2nds and Buzz.
- **Rematch options → Play vs Bloom-aware bot** selects the opponent that also plans Great PC payments and search targets, and chooses the card and host for each ordinary Bloom.
- **Rematch options → Play vs Limited Support bot** compares Great PC, First Gravity, Manager, Nodoka and holding the Limited for later. First Gravity takes every eligible card.
- **Rematch options → Play vs Sora transfer bot** uses selective Cheer movement when the bot plays Sora. Choose human AZKi to face it. When playing AZKi, this opponent uses Limited Support decisions.
- **Rematch options → Play vs Sora SP timing bot** compares holding SP with each legal pull. Choose human AZKi to face the revised Sora.
- **Rematch options → Play vs AZKi Oshi bot** selects the frozen Start01 opponent. Play human Sora to face the revised AZKi, or human AZKi to face Sora transfer. [Decisions and benchmark](Simulator/docs/AZKI_OSHI_REVIEW.md)
- **Rematch options → Play vs PPO-v1 MLP bot (5.48M)** plays against the locked Start01 masked-PPO MLP baseline (`ppo_v1_5480k.npz`) from either seat offline using the bundled Python runtime. [Model architecture and 6.42M-match report](Simulator/docs/RL_V1_BASELINE_REPORT.md)
- **Rematch options → Play vs HolobotNet-v2 Transformer** plays against the exported 3-layer Multi-Head Self-Attention Entity-Transformer + Pointer policy (`ppo_v2_latest.npz`) offline using pure Python stdlib inference. [HolobotNet-v2 architecture](Simulator/docs/HOLOBOT_NET_V2.md)
- **Rematch options → Play vs Coordinated bot** starts a match against a bot that evaluates regular Cheer placement and Collab with the same rule. Its Cheer log shows the projected Back zone when a candidate is available.
- **Rematch options → Play vs Collab-aware bot** starts a match against the experimental Collab policy using your current deck and seed. The same menu switches back to the default Cheer-aware bot.
- **Rematch options → Demo · seed 42** restores the same opening. **Fresh shuffle** starts a different seed. Later outcomes depend on your choices.
- Archive buttons show the public archive in the hand strip. **Show hand** restores the normal view.

## Project files

| Location | Purpose |
|---|---|
| Assets/Scenes/MatchTable.unity | Playable Unity scene |
| Assets/Scripts | Board, English inspector and local process connection |
| Assets/StreamingAssets/Cards | The 23 Japanese card faces, English summaries and source URLs |
| Simulator | Start01 engine, existing policy, data, tests and the desktop bridge |
| Assets/Editor/WindowsBuild.cs | Windows x64 build and runtime packaging |
| Tools/Python | Windows interpreter and its included license |

On a system with Python 3.10+ available, run the simulator checks from `Simulator` with `python -m unittest discover -s tests -v`. On Windows the included interpreter can run the tests from that folder with `..\Tools\Python\python.exe -B -c "import sys,unittest;sys.path.insert(0,'.');unittest.main(module=None,argv=['unittest','discover','-s','tests','-v'])"`.

## Verification

The automated desktop tests replay seeds 0, 42 and 46 through the player's choices and compare the complete public event sequence with the original engine. They also check the opening hand, bot responses, stale input, hidden information, and canceling or confirming a Baton Pass. Seed 42 with the demonstration policy selecting both players' actions ends on turn 20 with AZKi winning.

All 258 simulator and desktop tests pass. These include duplicate hand cards, Art targets and Cheer placement from either seat, Life Cheer, effect-specific recipient restrictions and stale input.

The Unity client compiled against Unity managed assemblies. In an offline UI harness, C# board clicks from both seats submitted Art and Cheer choices through the project’s process connection. The layout checks covered 1280 × 720, 1600 × 900, 2400 × 1350 and 1024 × 768, including long hands and five populated opposing piles. TablePreview.png shows a seed-42 Art selection rendered offline using the Unity layout code. The updated layout still needs a visual check in the Windows Unity Editor or player.

## Bot comparison

In the original baseline, across 50 seeds played twice with the decks swapped between policies, the previous bot won 41 of 50 games as Sora and 50 of 50 as AZKi against random legal choices. The report includes the reproduction command and individual game results. [Start01 baseline](Simulator/docs/START01_BASELINE.md)

The revised bot explains each regular Cheer placement in the match log. It went 53–47 against the previous version across 50 fresh seeds played from both seats. [Replay findings and head-to-head results](Simulator/docs/CHEER_DECISIONS.md)

Against the original random opponent the Cheer-aware bot won 92/100 on the same seeds. The optional Collab-aware bot went 151–149 against the Cheer-aware bot across 150 additional seeds from both seats. [Collab replay review and opponent comparisons](Simulator/docs/COLLAB_DECISIONS.md)

The Coordinated bot went 96–104 against the Collab-aware bot on fresh seeds. The report includes replayed missed Arts and knockouts and per-deck outcomes. [Coordinated decisions](Simulator/docs/COORDINATED_DECISIONS.md)

The Life-aware bot went 109–91 against the Coordinated bot over 100 fresh deck-swapped seeds. The report includes Buzz Life payouts and missed winning turns. [Life-aware targeting and Sora’s SP](Simulator/docs/LIFE_DECISIONS.md)

The Defensive bot went 101–99 against Life-aware on 100 deck-swapped seeds. [Defensive decisions, costs and replay examples](Simulator/docs/DEFENSIVE_DECISIONS.md)

Bloom-aware went 114–86 against Defensive on 100 new deck-swapped seeds. Great PC picks reached Bloom more often, while fewer First Gravity picks used an Art in the measured window. [Search and Bloom results](Simulator/docs/BLOOM_DECISIONS.md)

The Limited Support bot went 103–97 against Bloom-aware on 100 fresh deck-swapped seeds. [Support timing and same-position replays](Simulator/docs/LIMITED_DECISIONS.md)

Start01 now has a paired turn-order benchmark. On fresh deals, Sora won 10/200 with Limited Support, 59/200 when always holding its regular Oshi skill, and 88/200 with selective transfers, all against Limited Support AZKi. [Turn order, Cheer transfers and replay evidence](Simulator/docs/TURN_ORDER_AND_CHEER.md)

The original Sora transfer bot remains the fixed benchmark for learning experiments. [SP timing replay study and paired results](Simulator/docs/SP_TIMING.md)

## Headless reinforcement learning

On Windows, run `Train_Start01.cmd 400` from this folder for the first training and validation run. [Setup, resuming and results](Simulator/docs/RL_START.md)

The locked `Start01` `v1` baseline (`71,825`-parameter masked-PPO MLP trained through 6.42M matches; selected 5.48M checkpoint evaluated on 1,600 held-out `--final` split games and integrated into the Unity table) is documented in [RL v1 baseline report](Simulator/docs/RL_V1_BASELINE_REPORT.md).

For multi-deck expansion (`Start01` + `hBP10+` custom decks across the open-ended hOCG card pool), run `Train_League_V2.cmd 20000` to train **`HolobotNet-v2`** (`604,801`-parameter PyTorch Entity-Set Transformer + Pointer Action-Scoring PPO with multi-worker PFSP league self-play). [HolobotNet-v2 architecture and hBP10 hook guide](Simulator/docs/HOLOBOT_NET_V2.md).
