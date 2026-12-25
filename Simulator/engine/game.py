# engine/game.py
from __future__ import annotations

import random
from copy import deepcopy
from enum import Enum
from typing import Any

from engine.enums import TurnPhase, BloomCode
from engine.basic_rules import (
    COLORS, can_pay_art, art_damage, same_action,
    parse_baton_cost, can_pay_baton, valid_baton_payment,
)
from engine.player_side import PlayerSide
from engine.start01_effects import Effects, ALIASES, SORA, AZKI, BOUND, POOL


class GamePhase(str, Enum):
    NOT_STARTED = "not_started"
    CHOOSE_FIRST = "choose_first"
    VOLUNTARY_MULLIGAN = "voluntary_mulligan"
    CENTER = "center"
    PENALTY = "penalty"
    BACK = "back"
    FIRST_TURN_PENDING = "first_turn_pending"
    PLAYING = "playing"
    GAME_OVER = "game_over"


# Compatibility for existing setup clients; new code should use GamePhase.
SetupPhase = GamePhase


class Game:
    """
    Single controller for setup and complete BASIC matches.

    BASIC disables card text, Support and Oshi skills. Printed stats, Arts
    costs, colour bonuses and the Buzz two-Life trait remain. This is not
    a full official-rules simulator.

    Construct a NEW Game with NEW PlayerSide/Card instances for each match.
    """

    def __init__(
            self,
            player_a: PlayerSide,
            player_b: PlayerSide,
            seed: int | None = None,
            rules_mode: str = "basic",
    ):
        if player_a is player_b:
            raise ValueError("A game requires two different PlayerSide objects.")

        if player_a.player_id == player_b.player_id:
            raise ValueError("Player IDs must be different.")

        if rules_mode not in ("basic", "setup_preview", "start01", "full"):
            raise ValueError("Unknown game profile.")
        self.rules_mode = rules_mode
        self.effects = Effects() if rules_mode in ("start01", "full") else None
        self.pending_choice = None
        self.collab_used = False
        self.baton_used = False
        self.entered_this_turn = set()
        self.attacked_zones = set()
        self.attacked_members = set()
        self.player_a = player_a
        self.player_b = player_b
        self.players = {
            player_a.player_id: player_a,
            player_b.player_id: player_b,
        }

        self.rng = random.Random(seed)

        self.phase = GamePhase.NOT_STARTED
        self.chooser_id: str | None = None
        self.first_player_id: str | None = None
        self.second_player_id: str | None = None

        self.setup_player_index = 0

        self.current_turn = 0
        self.turn_phase: TurnPhase | None = None
        self.active_player: PlayerSide | None = None
        self.passive_player: PlayerSide | None = None

        self.game_over = False
        self.winner: str | None = None
        self.end_reason: str | None = None

        # Revealed Cheer remains on top of its deck until a target is chosen.
        self.pending_cheer = None

        # Only deliberately public information is recorded here.
        self.public_events: list[dict[str, Any]] = []

    def _ordered_players(self) -> tuple[PlayerSide, PlayerSide]:
        if self.first_player_id is None or self.second_player_id is None:
            raise RuntimeError("The first player has not been chosen.")

        return (
            self.players[self.first_player_id],
            self.players[self.second_player_id],
        )

    @property
    def current_player_id(self) -> str | None:
        if self.phase == GamePhase.CHOOSE_FIRST:
            return self.chooser_id

        if self.phase in (
                GamePhase.VOLUNTARY_MULLIGAN,
                GamePhase.CENTER,
                GamePhase.PENALTY,
                GamePhase.BACK,
        ):
            return self._ordered_players()[self.setup_player_index].player_id

        if self.phase == GamePhase.PLAYING:
            if self.pending_choice is not None:
                return self.pending_choice["player_id"]
            return self.active_player.player_id

        return None

    @staticmethod
    def _is_debut(card: Any) -> bool:
        return card.cardType == "Holomem" and card.level == 0

    @staticmethod
    def _is_setup_back_member(card: Any) -> bool:
        return card.cardType == "Holomem" and card.level in (0, -1)

    @staticmethod
    def _stage_count(side: PlayerSide) -> int:
        return sum(card is not None for card in side.zones.values())

    @staticmethod
    def _card_from_hand(side: PlayerSide, card_id: Any):
        if type(card_id) is not int:
            raise ValueError("card_id must be an integer.")

        matches = [card for card in side.hand if card.id == card_id]
        if len(matches) != 1:
            raise ValueError("card_id must identify exactly one card in your hand.")

        return matches[0]

    def _check_fresh_side(self, side: PlayerSide) -> None:
        """
        Reject reused or partially initialized matches before shuffling.
        Deck composition should also be checked by the deck validator.
        """
        if side.oshi is None or side.oshi.cardType != "Oshi":
            raise ValueError(f"{side.player_id}: invalid Oshi card.")

        if len(side.deck) != 50 or len(side.cheer_deck) != 20:
            raise ValueError(
                f"{side.player_id}: expected 50 main and 20 Cheer cards."
            )

        if self.rules_mode == "basic" and any(card.cardType != "Holomem" for card in side.deck):
            raise ValueError(f"{side.player_id}: BASIC decks require only Holomem; Support cards are disabled.")
        if any(card.cardType not in ("Holomem", "Support") for card in side.deck):
            raise ValueError(f"{side.player_id}: invalid main-deck card type.")

        if any(card.cardType != "Cheer" for card in side.cheer_deck):
            raise ValueError(f"{side.player_id}: invalid Cheer-deck card type.")

        if (
                side.hand
                or side.life
                or side.archive
                or side.holopower
                or side.revealed
                or any(card is not None for card in side.zones.values())
                or side.starting_hand_drawn
                or side.life_setup_complete
                or not side.preliminary_phase
        ):
            raise ValueError(
                f"{side.player_id}: PlayerSide must be fresh for a new game."
            )

        # IDs need only be unique within this player: the other player's
        # deck validator may also assign IDs starting at 1.
        cards = [side.oshi, *side.deck, *side.cheer_deck]
        if len({id(card) for card in cards}) != len(cards):
            raise ValueError(f"{side.player_id}: Card objects are reused.")

        if len({card.id for card in cards}) != len(cards):
            raise ValueError(f"{side.player_id}: duplicate runtime card IDs.")

    def start(self) -> None:
        """
        Shuffle both decks, then randomly choose the player who decides
        who goes first. Rules 6.2.1.2–6.2.1.5.
        """
        if self.phase != GamePhase.NOT_STARTED:
            raise RuntimeError("This Game has already started.")

        # Perform checks for both players before changing either side.
        self._check_fresh_side(self.player_a)
        self._check_fresh_side(self.player_b)
        first_cards = {id(c) for c in [self.player_a.oshi, *self.player_a.deck, *self.player_a.cheer_deck]}
        second_cards = {id(c) for c in [self.player_b.oshi, *self.player_b.deck, *self.player_b.cheer_deck]}
        if first_cards & second_cards:
            raise ValueError("Players cannot share physical Card instances.")
        self._validate_basic_metadata()
        if self.effects:
            cards = [card for side in self.players.values()
                     for card in [side.oshi, *side.deck, *side.cheer_deck]]
            if self.rules_mode == 'start01':
                for card in cards:
                    expected = {eid for eid in BOUND if eid.split('.')[0] == card.number}
                    if (card.dataset_id != 'holobot_start01' or card.number not in POOL
                        or set(card.effect_ids) != expected or not getattr(card, 'bindings_verified', False)):
                        raise ValueError(f'Unverified Start01 definition: {card.number}')
            else:
                import engine.expansion_effects  # noqa: F401 - register modular expansion handlers
                from engine.effect_registry import EFFECT_REGISTRY
                for card in cards:
                    for eid in getattr(card, 'effect_ids', ()):
                        if eid not in EFFECT_REGISTRY:
                            raise ValueError(f'Unbound effect {eid} on {card.number}')
            for card in cards:
                if ALIASES in card.effect_ids:
                    card.name.extend([SORA, AZKI])
        self.public_events.append({"type": "rules_profile", "mode": self.rules_mode,
                                   "card_text_effects": bool(self.effects), "support_and_oshi_skills": bool(self.effects)})

        # Use one seeded RNG for reproducible setup. Each side's shuffle
        # method already uses side.rng.
        self.player_a.rng = self.rng
        self.player_b.rng = self.rng

        for side in (self.player_a, self.player_b):
            side.shuffle_deck()
            side.shuffle_cheer_deck()
            side.oshi.flipUp()

        self.chooser_id = self.rng.choice(
            [self.player_a.player_id, self.player_b.player_id]
        )
        self.phase = GamePhase.CHOOSE_FIRST

        self.public_events.append({
            "type": "choose_first_player",
            "chooser_id": self.chooser_id,
        })

    def legal_actions(self, player_id: str) -> list[dict[str, Any]]:
        """
        Return action descriptions for the implemented phases.

        Penalty selections are represented as a parameterized action,
        rather than enumerating every combination and ordering.
        """
        if player_id not in self.players:
            raise ValueError("Unknown player ID.")
        if player_id != self.current_player_id:
            return []

        if self.phase == GamePhase.PLAYING:
            return self._turn_legal_actions()

        if self.phase == GamePhase.CHOOSE_FIRST:
            return [
                {"type": "choose_first", "first_player_id": side.player_id}
                for side in (self.player_a, self.player_b)
            ]

        if self.phase == GamePhase.VOLUNTARY_MULLIGAN:
            return [
                {"type": "voluntary_mulligan", "redraw": False},
                {"type": "voluntary_mulligan", "redraw": True},
            ]

        side = self.players[player_id]

        if self.phase == GamePhase.CENTER:
            choices = [{"type": "choose_center", "card_id": card.id}
                       for card in side.hand if self._is_debut(card)]
            return choices or [{"type": "choose_center", "card_id": None}]

        if self.phase == GamePhase.PENALTY:
            return [{
                "type": "choose_penalty",
                "count": side.forced_mulligan_count,
                "candidate_card_ids": [card.id for card in side.hand],
                "instruction": (
                    "Submit ordered_card_ids containing exactly count "
                    "distinct cards from your hand."
                ),
            }]

        if self.phase == GamePhase.BACK:
            actions = [{"type": "finish_back"}]

            if self._stage_count(side) >= 6:
                return actions

            empty_zones = [
                zone for zone in side.zones
                if zone.startswith("Back") and side.zones[zone] is None
            ]

            actions.extend(
                {
                    "type": "place_back",
                    "card_id": card.id,
                    "zone": zone,
                }
                for card in side.hand
                if self._is_setup_back_member(card)
                for zone in empty_zones
            )
            return actions

        return []

    def apply_action(self, player_id: str, action: dict[str, Any]) -> None:
        if player_id not in self.players:
            raise ValueError("Unknown player ID.")
        if self.phase in (
                GamePhase.NOT_STARTED,
                GamePhase.FIRST_TURN_PENDING,
                GamePhase.GAME_OVER,
        ):
            raise NotImplementedError(
                f"No player actions are implemented for phase {self.phase.value}."
            )

        if player_id != self.current_player_id:
            raise ValueError("It is not this player's decision.")

        if not isinstance(action, dict):
            raise ValueError("Action must be a dictionary.")

        if self.phase == GamePhase.PLAYING:
            self._apply_turn_action(action)
            return

        action_type = action.get("type")
        if self.phase != GamePhase.PENALTY:
            if not any(same_action(action, a) for a in self.legal_actions(player_id)):
                raise ValueError("Illegal setup action or malformed schema.")
        elif set(action) != {"type", "ordered_card_ids"}:
            raise ValueError("Submit choose_penalty with ordered_card_ids only.")

        if self.phase == GamePhase.CHOOSE_FIRST:
            if action_type != "choose_first":
                raise ValueError("Expected choose_first.")

            first_id = action.get("first_player_id")
            if first_id not in self.players:
                raise ValueError("Choose one of the two player IDs.")

            self.first_player_id = first_id
            self.second_player_id = next(
                pid for pid in self.players if pid != first_id
            )
            self.active_player, self.passive_player = self._ordered_players()

            self.public_events.append({
                "type": "first_player_selected",
                "first_player_id": first_id,
            })

            # Rule 6.2.1.6: both draw before either mulligan decision.
            for side in self._ordered_players():
                if not side.draw_starting_hand():
                    raise RuntimeError("Initial hand draw was rejected.")

            self.setup_player_index = 0
            self.phase = GamePhase.VOLUNTARY_MULLIGAN
            return

        side = self.players[player_id]

        if self.phase == GamePhase.VOLUNTARY_MULLIGAN:
            if (
                    action_type != "voluntary_mulligan"
                    or type(action.get("redraw")) is not bool
            ):
                raise ValueError("Expected voluntary_mulligan with redraw bool.")

            if action["redraw"] and not side.execute_voluntary_mulligan():
                raise RuntimeError("Voluntary mulligan was rejected.")

            self.public_events.append({
                "type": "voluntary_mulligan_decision",
                "player_id": player_id,
                "redraw": action["redraw"],
            })

            if self.setup_player_index == 0:
                self.setup_player_index = 1
            else:
                self._resolve_forced_mulligans()

                if not self.game_over:
                    for player in self._ordered_players():
                        player.in_mulligans = False

                    self.setup_player_index = 0
                    self.phase = GamePhase.CENTER
            return

        if self.phase == GamePhase.CENTER:
            if action_type != "choose_center":
                raise ValueError("Expected choose_center.")

            card_id = action.get("card_id")

            if card_id is not None:
                card = self._card_from_hand(side, card_id)

                if not self._is_debut(card):
                    raise ValueError("Center setup requires a Debut Holomem.")

                if not side.place_center_member(card):
                    raise RuntimeError("Center placement was rejected.")

            elif any(self._is_debut(card) for card in side.hand):
                raise ValueError("Choose a Debut holomem for Center.")
            self.public_events.append({
                "type": "center_decision",
                "player_id": player_id,
                "placed": card_id is not None,
                # The card remains face down and is not identified here.
            })
            self.phase = GamePhase.PENALTY
            return

        if self.phase == GamePhase.PENALTY:
            if action_type != "choose_penalty":
                raise ValueError("Expected choose_penalty.")

            selected_ids = action.get("ordered_card_ids")
            if not isinstance(selected_ids, list):
                raise ValueError("ordered_card_ids must be a list.")

            if any(type(card_id) is not int for card_id in selected_ids):
                raise ValueError("Each selected card ID must be an integer.")

            if len(set(selected_ids)) != len(selected_ids):
                raise ValueError("A card cannot be selected twice.")

            # Resolve and validate the entire selection before mutation.
            selected = [
                self._card_from_hand(side, card_id)
                for card_id in selected_ids
            ]

            if len(selected) != side.forced_mulligan_count:
                raise ValueError(
                    "Penalty selection must equal forced mulligan count."
                )

            if not side.apply_mulligan_penalty(selected):
                raise RuntimeError("Mulligan penalty was rejected.")

            self.public_events.append({
                "type": "mulligan_penalty",
                "player_id": player_id,
                "count": len(selected),
                # Neither card identities nor their chosen order are public.
            })
            self.phase = GamePhase.BACK
            return

        if self.phase == GamePhase.BACK:
            if action_type == "finish_back":
                if self.setup_player_index == 0:
                    self.setup_player_index = 1
                    self.phase = GamePhase.CENTER
                else:
                    self._complete_setup()
                return

            if action_type != "place_back":
                raise ValueError("Expected place_back or finish_back.")

            zone = action.get("zone")
            if (
                    not isinstance(zone, str)
                    or not zone.startswith("Back")
                    or zone not in side.zones
                    or side.zones[zone] is not None
            ):
                raise ValueError("Choose an empty Back zone.")

            if self._stage_count(side) >= 6:
                raise ValueError("The stage already has six Holomem.")

            card = self._card_from_hand(side, action.get("card_id"))
            if not self._is_setup_back_member(card):
                raise ValueError(
                    "Setup Back placement requires a Debut or Spot Holomem."
                )

            side.hand.remove(card)
            side.zones[zone] = card
            card.onstage = True
            card.unrest()
            card.flipDown()

            self.public_events.append({
                "type": "back_placement",
                "player_id": player_id,
                "zone": zone,
                # Still face down; do not expose the card identity.
            })
            return

        raise RuntimeError(f"Unhandled setup phase: {self.phase}")

    def _resolve_forced_mulligans(self) -> None:
        """
        Repeatedly check both players in first-player order.

        A player loses only if their CURRENT revealed hand still has no
        Debut and their forced-redraw counter was already six.
        Rules 6.2.1.9–6.2.1.9.3.
        """
        while True:
            someone_revealed = False

            for side in self._ordered_players():
                if side.has_legal_hand():
                    continue

                someone_revealed = True

                # Record the actual hand revealed at this point, not the
                # replacement hand drawn afterward.
                self.public_events.append({
                    "type": "forced_mulligan_reveal",
                    "player_id": side.player_id,
                    "cards": [card.number for card in side.hand],
                    "forced_redraws_so_far": side.forced_mulligan_count,
                })

                if side.must_lose_for_failed_mulligans():
                    other = (
                        self.player_b if side is self.player_a
                        else self.player_a
                    )
                    self.game_over = True
                    self.winner = other.player_id
                    self.end_reason = "Failed forced mulligans"
                    self.phase = GamePhase.GAME_OVER
                    return

                if not side.execute_forced_mulligan():
                    raise RuntimeError("Required forced mulligan was rejected.")

                self.public_events.append({
                    "type": "forced_mulligan_redraw",
                    "player_id": side.player_id,
                    "forced_redraws": side.forced_mulligan_count,
                })

            if not someone_revealed:
                return

    def _complete_setup(self) -> None:
        first, second = self._ordered_players()

        # Preflight both sides before moving Life cards on either side.
        for side in (first, second):
            life_count = side.oshi.life

            if type(life_count) is not int or life_count < 0:
                raise ValueError("Oshi Life must be a nonnegative integer.")

            if len(side.cheer_deck) < life_count:
                raise RuntimeError(
                    f"{side.player_id}: insufficient Cheer for setup Life."
                )

        for side in (first, second):
            if not side.setup_life_cards():
                raise RuntimeError("Life setup was rejected.")

        # Rule 6.2.1.12: Pre-game setup hooks execute after Life placement and before revealing stage Holomem.
        if self.effects:
            self.effects.on_pre_game(self)

        # Rule 6.2.1.12: reveal the face-down setup Holomem.
        for side in (first, second):
            for zone, card in side.zones.items():
                if card is not None:
                    card.flipUp()
                    self.public_events.append({
                        "type": "setup_member_revealed",
                        "player_id": side.player_id,
                        "zone": zone,
                        "card_number": card.number,
                    })

            side.preliminary_phase = False

        if self.effects:
            self.effects._recompute_stage_hp(self)

        # These conditions are checked once setup is complete.
        # In particular, deliberately placing no stage member is not
        # silently treated as a playable game state.
        first_defeated, first_reason = first.check_defeat_conditions()
        second_defeated, second_reason = second.check_defeat_conditions()

        if first_defeated or second_defeated:
            self.game_over = True
            self.phase = GamePhase.GAME_OVER

            if first_defeated and second_defeated:
                self.winner = "Draw"
                self.end_reason = (
                    f"{first.player_id}: {first_reason}; "
                    f"{second.player_id}: {second_reason}"
                )
            elif first_defeated:
                self.winner = second.player_id
                self.end_reason = first_reason
            else:
                self.winner = first.player_id
                self.end_reason = second_reason

            return

        if self.rules_mode == "setup_preview":
            # This is an integration boundary, not a new gameplay rule. Reuse
            # baseline setup (6.2) and stop before any unsupported effect play.
            self.phase = GamePhase.FIRST_TURN_PENDING
            self.public_events.append({"type": "setup_preview_complete",
                "reason": "Turn play blocked: card effect handlers are not implemented."})
            return

        # Rule 6.2.1.13. The first player's Reset Step is skipped
        # under 7.2.1. The caller now advances the mandatory Hand Step.
        self.current_turn = 1
        self.turn_phase = TurnPhase.DRAW
        first.is_turn = True
        second.is_turn = False
        self.phase = GamePhase.PLAYING

    def _turn_legal_actions(self) -> list[dict[str, Any]]:
        if self.effects and self.effects.answers:
            return deepcopy(self.effects.answers)
        if self.pending_choice is not None:
            return self._choice_actions()
        if self.turn_phase == TurnPhase.DRAW:
            return [{"type": "draw_step"}]
        if self.turn_phase == TurnPhase.CHEER:
            if self.pending_cheer is None:
                return [{"type": "reveal_cheer"}]
            return [
                {"type": "attach_cheer", "zone": zone}
                for zone, card in self.active_player.zones.items()
                if card is not None and card.cardType == "Holomem"
            ]
        return self._basic_legal_actions()

    def _finish_game(self, winner: str, reason: str) -> None:
        self.game_over = True
        self.winner = winner
        self.end_reason = reason
        self.phase = GamePhase.GAME_OVER
        self.pending_choice = None
        self.pending_cheer = None
        for side in self.players.values():
            side.is_turn = False
        self.public_events.append({
            "type": "game_over", "winner": winner, "reason": reason,
        })

    def _apply_turn_action(self, action: dict[str, Any]) -> None:
        if self.effects and self.effects.answers:
            self.effects.choose(self, action)
            return
        if not self.effects and action.get("type") in ("play_support", "attach_support", "oshi_skill", "sp_oshi_skill", "stage_skill", "activate_skill"):
            raise NotImplementedError("Card effects, Support and Oshi skills are disabled in BASIC mode.")
        self._validate_turn_action(action)
        if self.pending_choice is not None:
            self._apply_choice(action)
            return
        if self.turn_phase not in (TurnPhase.DRAW, TurnPhase.CHEER):
            self._apply_basic_action(action)
            return

        side = self.active_player
        if action["type"] == "draw_step":
            # Only this mandatory draw causes deck-out (7.3.2.1).
            if not side.draw_for_hand_step():
                self._finish_game(self.passive_player.player_id, "Deck out during Hand Step")
                return
            self.public_events.append({
                "type": "hand_step_draw", "player_id": side.player_id, "count": 1,
            })
            self.turn_phase = TurnPhase.CHEER
            return

        if action["type"] == "reveal_cheer":
            # An empty Cheer deck does not cause defeat (1.3.2, 7.4.2).
            if not side.cheer_deck:
                self.public_events.append({
                    "type": "cheer_deck_empty", "player_id": side.player_id,
                })
                self.turn_phase = TurnPhase.MAIN
                return
            self.pending_cheer = side.cheer_deck[0]
            self.pending_cheer.flipUp()
            self.public_events.append({
                "type": "cheer_revealed", "player_id": side.player_id,
                "card_number": self.pending_cheer.number,
            })
            # Pause AFTER revealing so the player can use its colour to choose.
            return

        # Target and phase were validated before removing or attaching anything.
        cheer = side.cheer_deck.pop(0)
        side.zones[action["zone"]].attach(cheer)
        self.pending_cheer = None
        self.public_events.append({
            "type": "cheer_attached", "player_id": side.player_id,
            "card_number": cheer.number, "zone": action["zone"],
        })
        self.turn_phase = TurnPhase.MAIN

    def observation_for(self, player_id: str) -> dict[str, Any]:
        """
        A detached player view; hidden identities never enter public events.

        Both players can see zone counts and the public event log.
        Neither sees either Life area's contents. A player sees their
        own hand and their own face-down setup cards.
        """
        if player_id not in self.players:
            raise ValueError("Unknown player ID.")

        viewer = self.players[player_id]

        def side_view(side: PlayerSide) -> dict[str, Any]:
            own_side = side is viewer

            zones = {}
            for zone, card in side.zones.items():
                if card is None:
                    zones[zone] = None
                elif card.faceDown and not own_side:
                    zones[zone] = {"face_down": True}
                else:
                    zones[zone] = {
                        "card_id": card.id if own_side else None,
                        "card_number": card.number,
                        "face_down": card.faceDown,
                        "rested": card.rested,
                        "damage": getattr(card, "damage", 0),
                        "name": list(card.name),
                        "level": getattr(card, "level", None),
                        "hp": getattr(card, "hp", 0) + getattr(card, "extra_hp", 0),
                        "color": list(card.color),
                        "arts": deepcopy(getattr(card, "arts", {})),
                        "stack": [c.number for c in card.onTopOf],
                        "bloomed_this_turn": getattr(card, "bloomed_this_turn", False),
                        "entered_this_turn": card.id in self.entered_this_turn,
                        "attached": [
                            {"face_down": True} if att.faceDown else
                            {"card_number": att.number, "card_type": att.cardType,
                             **({"card_id": att.id} if own_side and self.effects else {})}
                            for att in card.attached
                        ],
                    }

            return {
                "player_id": side.player_id,
                "oshi": side.oshi.number,
                "deck_count": len(side.deck),
                "cheer_deck_count": len(side.cheer_deck),
                "life_count": len(side.life),
                "hand_count": len(side.hand),
                "holopower_count": len(side.holopower),
                "archive": [c.number for c in side.archive],
                "first_turn": side.first_turn,
                "hand": (
                    [
                        {"card_id": card.id, "card_number": card.number}
                        for card in side.hand
                    ]
                    if own_side else None
                ),
                "zones": zones,
                "forced_mulligan_count": side.forced_mulligan_count,
            }

        return {
            "phase": self.phase.value,
            "turn_phase": self.turn_phase.name if self.turn_phase is not None else None,
            "current_turn": self.current_turn,
            "collab_used": self.collab_used,
            "at_implementation_boundary": (
                self.rules_mode == "setup_preview" and self.phase == GamePhase.FIRST_TURN_PENDING),
            "rules_mode": self.rules_mode,
            "card_effects_enabled": bool(self.effects),
            **({"effect_state": {"limited_used": self.effects.limited, "oshi_used": self.effects.normal_used,
                "sp_used_by": sorted(self.effects.sp_used), "bonus_by_zone": {
                    z: self.effects.effective_bonus_for(self.active_player, z)
                    for z, c in self.active_player.zones.items() if c}
                    if self.active_player else {}}} if self.effects else {}),
            "active_player_id": self.active_player.player_id if self.active_player else None,
            "pending_choice": deepcopy(self.pending_choice),
            # The declared Art and target are public while its effect awaits a decision.
            "pending_art": (dict(self.effects.frame['attack']) if self.effects and
                            self.effects.frame.get('attack') else None),
            "pending_cheer": (
                {"card_number": self.pending_cheer.number}
                if self.pending_cheer is not None else None
            ),
            "current_player_id": self.current_player_id,
            "first_player_id": self.first_player_id,
            "game_over": self.game_over,
            "winner": self.winner,
            "end_reason": self.end_reason,
            "players": {
                pid: side_view(side)
                for pid, side in self.players.items()
            },
            "public_events": deepcopy(self.public_events),
        }

    def _validate_basic_metadata(self):
        for side in self.players.values():
            for card in side.deck:
                if card.cardType == "Support" and self.rules_mode != "basic":
                    continue
                if card.level not in (-1, 0, 1, 2) or type(card.hp) is not int or card.hp <= 0:
                    raise ValueError(f"Unsupported BASIC character stats: {card.number}")
                try:
                    parse_baton_cost(card.baton_pass_cost)
                except ValueError as exc:
                    raise ValueError(f"Unsupported baton cost: {card.number}") from exc
                for index, art in card.arts.items():
                    cost = art.get("cost")
                    if (type(index) is not int or type(art.get("damage")) is not int
                            or art["damage"] < 0 or not isinstance(cost, str)
                            or any(c not in COLORS and c != "N" for c in cost)
                            or type(art.get("advantageAmount", 0)) is not int
                            or art.get("advantage") not in (None, *COLORS.values())):
                        raise ValueError(f"Unsupported BASIC Art metadata: {card.number}/{index}")

    def _event(self, kind, **fields):
        self.public_events.append({"type": kind, **fields})

    @staticmethod
    def _backs(side):
        return [(z, c) for z, c in side.zones.items() if z.startswith("Back") and c is not None]

    def _center_candidates(self, side):
        backs = self._backs(side)
        return [(z, c) for z, c in backs if not c.rested] or backs

    def _basic_legal_actions(self):
        side = self.active_player
        if self.turn_phase == TurnPhase.RESET:
            return [{"type": "reset_step"}]
        if self.turn_phase == TurnPhase.END:
            if side.zones["Center"] is None and self._center_candidates(side):
                return [{"type": "promote_center", "zone": z} for z, _ in self._center_candidates(side)]
            return [{"type": "end_turn"}]
        if self.turn_phase == TurnPhase.MAIN:
            actions = [{"type": "end_main"}]
            if self._stage_count(side) < 6:
                actions.extend({"type": "deploy", "card_id": c.id, "zone": z}
                               for c in side.hand if self._is_setup_back_member(c)
                               for z, occupied in side.zones.items()
                               if z.startswith("Back") and occupied is None)
            if not side.first_turn:
                actions.extend({"type": "bloom", "card_id": new.id, "zone": z}
                               for new in side.hand if new.cardType == "Holomem" and new.level in (1, 2)
                               for z, old in side.zones.items() if old is not None
                               and old.id not in self.entered_this_turn
                               and not old.bloomed_this_turn and new.can_bloom(old) == BloomCode.OK)
            if not self.collab_used and side.zones["Collab"] is None:
                actions.extend({"type": "collab", "zone": z} for z, c in self._backs(side) if not c.rested)
            center = side.zones["Center"]
            if center is not None and not center.rested and not self.baton_used:
                cheers = [c.id for c in center.attached if c.cardType == "Cheer"]
                bp_mod = self.effects.compute_baton_cost_mod(self, side, "Center") if self.effects else 0
                if can_pay_baton(center, center.baton_pass_cost, bp_mod):
                    total_bp, req_bp = parse_baton_cost(center.baton_pass_cost, bp_mod)
                    extra_bp = {"color_cost": dict(req_bp)} if req_bp else {}
                    actions.extend({"type": "baton_pass", "zone": z, "cost": total_bp,
                                    "candidate_cheer_ids": cheers, **extra_bp}
                                   for z, c in self._backs(side) if not c.rested)
            if self.effects:
                actions.extend(self.effects.main_actions(self))
            return actions
        if self.turn_phase == TurnPhase.PERFORMANCE:
            actions = [{"type": "end_performance"}]
            for source in ("Center", "Collab"):
                card = side.zones[source]
                if (card is None or card.rested or source in self.attacked_zones
                        or card.id in self.attacked_members):
                    continue
                for index, art in card.arts.items():
                    can_pay = (
                        self.effects.can_pay_art(self, side, source, index)
                        if self.effects else can_pay_art(card, art.get("cost"))
                    )
                    if can_pay:
                        targets = [t for t in ("Center", "Collab") if self.passive_player.zones[t] is not None]
                        if self.effects:
                            for t in self.effects.extra_attack_targets(self, side, source, index):
                                if t not in targets and self.passive_player.zones.get(t) is not None:
                                    targets.append(t)
                        actions.extend({"type": "attack", "source": source, "art_index": index, "target": target}
                                       for target in targets)
            return actions
        return []

    def _validate_turn_action(self, action):
        actions = self._turn_legal_actions()
        if action.get("type") == "baton_pass":
            if set(action) != {"type", "zone", "cheer_ids"}:
                raise ValueError("Submit baton_pass with zone and cheer_ids.")
            ids = action["cheer_ids"]
            desc = next((a for a in actions if a["type"] == "baton_pass" and a["zone"] == action["zone"]), None)
            center = self.active_player.zones["Center"]
            bp_mod = self.effects.compute_baton_cost_mod(self, self.active_player, "Center") if self.effects else 0
            if (desc is None or center is None or type(ids) is not list or any(type(i) is not int for i in ids)
                    or len(set(ids)) != len(ids) or len(ids) != desc["cost"]
                    or not set(ids).issubset(desc["candidate_cheer_ids"])
                    or not valid_baton_payment(center, ids, center.baton_pass_cost, bp_mod)):
                raise ValueError("Invalid baton target or Cheer payment.")
        elif not any(same_action(action, candidate) for candidate in actions):
            raise ValueError("Illegal action for the current step or pending choice.")

    def _apply_basic_action(self, action):
        side = self.active_player
        kind = action["type"]
        if kind == "reset_step":
            # Rule 7.2: ready first (unless locked by hBP10-095), then move old Collab back resting.
            skip_unrest = self.effects.skip_unrest_next_reset.pop(side.player_id, set()) if self.effects else set()
            for card in side.zones.values():
                if card is not None:
                    if card.id not in skip_unrest:
                        card.unrest()
                    for attached in card.attached:
                        attached.unrest()
            if side.zones["Collab"] is not None:
                back = next(z for z, c in side.zones.items() if z.startswith("Back") and c is None)
                side.move_member("Collab", back)
                side.zones[back].rest()
                self._event("collab_returned_rested", player_id=side.player_id, zone=back)
            self._event("reset_completed", player_id=side.player_id)
            if side.zones["Center"] is None and self._center_candidates(side):
                self.pending_choice = {"kind": "promote_center", "player_id": side.player_id}
            else:
                self.turn_phase = TurnPhase.DRAW
        elif kind == "promote_center":
            self._promote(side, action["zone"])
        elif kind == "end_turn":
            self._event("turn_ended", player_id=side.player_id, turn=self.current_turn)
            side.first_turn = False
            side.is_turn = False
            self.active_player, self.passive_player = self.passive_player, side
            self.active_player.is_turn = True
            self.current_turn += 1
            if self.effects: self.effects.reset_turn()
            self.collab_used = self.baton_used = False
            self.entered_this_turn.clear()
            self.attacked_zones.clear()
            self.attacked_members.clear()
            for player in self.players.values():
                for card in player.zones.values():
                    if card is not None:
                        card.bloomed_this_turn = False
            self.turn_phase = TurnPhase.DRAW if self.active_player.first_turn else TurnPhase.RESET
            if self.effects:
                self.effects.reset_shields_for(self.active_player.player_id)
                self.effects.sync_stage_hp(self)
            self._event("turn_started", player_id=self.active_player.player_id,
                        turn=self.current_turn, reset_skipped=self.active_player.first_turn)
        elif kind == "deploy":
            card = self._card_from_hand(side, action["card_id"])
            side.deploy_member(card, action["zone"])
            self.entered_this_turn.add(card.id)
            self._event("member_deployed", player_id=side.player_id, zone=action["zone"], card_number=card.number)
            if self.effects:
                self.effects.on_deploy(self, action["zone"], card)
        elif kind == "bloom":
            card = self._card_from_hand(side, action["card_id"])
            old = side.zones[action["zone"]]
            side.bloom_member(card, action["zone"])
            if self.effects and old.id in self.effects.bonuses:
                self.effects.bonuses[card.id] = self.effects.bonuses.pop(old.id)
            if self.effects and self.effects.chicken_venue_pending.get(side.player_id) == old.id:
                self.effects.chicken_venue_pending[side.player_id] = card.id
            if self.effects and old.level == 0 and card.level == 1:
                self.effects.debut_to_1st_this_turn.add(card.id)
            self._event("member_bloomed", player_id=side.player_id, zone=action["zone"],
                        previous_card=old.number, card_number=card.number, damage=card.damage)
            if self.effects:
                self.effects.on_bloom(self, action["zone"], card, old)
        elif kind == "collab":
            powered = bool(side.deck)
            if powered:
                power = side.deck.pop(0)
                power.trulyHide()
                side.holopower.append(power)
            side.move_member(action["zone"], "Collab")
            self.collab_used = True
            self._event("collab", player_id=side.player_id, source=action["zone"],
                        card_number=side.zones["Collab"].number, holopower_added=int(powered))
            if self.effects:
                self.effects.sync_stage_hp(self)
                from engine.effect_registry import EFFECT_REGISTRY
                collab_host = side.zones.get('Collab')
                if collab_host is not None:
                    for eid in collab_host.effect_ids:
                        spec = EFFECT_REGISTRY.get(eid)
                        if eid.endswith('.collab') or (spec and spec.trigger == 'collab'):
                            self.effects.trigger_queue.append((eid, {'zone': 'Collab', 'host_id': collab_host.id}))
                    for att in list(collab_host.attached):
                        if att.cardType == 'Support' and att.number == 'hBP07-106' and collab_host.has_name('大神ミオ'):
                            if 'hBP07-106.collab' in EFFECT_REGISTRY:
                                self.effects.trigger_queue.append(
                                    ('hBP07-106.collab', {'zone': 'Collab', 'host_id': collab_host.id, 'att_id': att.id})
                                )
                    self.effects._pump_triggers(self)
        elif kind == "attach_support":
            card = self._card_from_hand(side, action['card_id'])
            side.attach_support(card, action['zone'])
            if card.limited: self.effects.limited = True
            self._event('support_attached', player_id=side.player_id, zone=action['zone'],
                        card_number=card.number, support_type=getattr(card, 'supportType', 'Support'))
            self.effects.on_support_attached(self, action['zone'], card)
        elif kind == "play_support":
            card = self._card_from_hand(side, action['card_id'])
            if 'cheer_id' in action:
                host = side.zones[action['source']]
                cheer = next(c for c in host.attached if c.id == action['cheer_id'])
                host.attached.remove(cheer)
                side.archive_cards([cheer])
                self._event('support_cost', player_id=side.player_id, zone=action['source'], card_number=cheer.number)
            side.begin_support(card)
            if card.limited: self.effects.limited = True
            self.effects.begin(self, card.effect_ids[0], support=card.id)
        elif kind in ('oshi_skill', 'sp_oshi_skill', 'stage_skill'):
            suffix = '.stage_skill' if kind == 'stage_skill' else ('.oshi' if kind == 'oshi_skill' else '.sp_oshi')
            skill = next(
                (k for k in side.oshi.skills if (
                    (kind == 'stage_skill' and k.get('stageSkill')) or
                    (kind == 'sp_oshi_skill' and k.get('sp') and not k.get('stageSkill')) or
                    (kind == 'oshi_skill' and not k.get('sp') and not k.get('stageSkill'))
                )),
                None,
            )
            eid = skill['effect_id'] if skill else (side.oshi.number + suffix)
            self.effects.pay_skill(self,eid)
            self.effects.begin(self,eid)
        elif kind == "baton_pass":
            center = side.zones["Center"]
            paid = [c for c in center.attached if c.id in action["cheer_ids"]]
            center.attached[:] = [c for c in center.attached if c not in paid]
            side.archive_cards(paid)
            side.move_member("Center", action["zone"])
            self.baton_used = True
            if self.effects:
                self.effects.sync_stage_hp(self)
            self._event("baton_pass", player_id=side.player_id, zone=action["zone"],
                        archived_cheer=[c.number for c in paid])
        elif kind == "end_main":
            # 7.6.1: only the starting player's first Performance is skipped.
            skipped = side.first_turn and side.player_id == self.first_player_id
            self.turn_phase = TurnPhase.END if skipped else TurnPhase.PERFORMANCE
            self._event("main_completed", player_id=side.player_id, performance_skipped=skipped)
            if not skipped and self.effects:
                self.effects.on_performance_start(self)
        elif kind == "end_performance":
            self.turn_phase = TurnPhase.END
            self._event("performance_completed", player_id=side.player_id)
            if self.effects:
                self.effects.on_performance_end(self)
        elif kind == "attack":
            attacker = side.zones[action["source"]]
            target = self.passive_player.zones[action["target"]]
            # Rules 9.2.1.3-9.2.1.5 / 12.3.3.2: Lock attacker & target identity at Art declaration.
            self.attacked_zones.add(action["source"])
            self.attacked_members.add(attacker.id)
            if self.effects:
                self.effects.art_used_names.update(attacker.name)
                self.effects.art_used_names.update(getattr(attacker, "extraNames", ()))
                effect_ids = attacker.arts[action['art_index']]['effect_ids']
                if effect_ids:
                    self.effects.begin(self, effect_ids[0], attack=dict(action),
                                       attacker_id=attacker.id, target_id=target.id)
                else:
                    self.effects.damage(self, action)
            else:
                self._deal_attack(action)

    def _deal_attack(self, action, extra_damage=0):
        side = self.active_player
        attacker = side.zones[action['source']]
        defender = self.passive_player
        target = defender.zones[action["target"]]
        base_d = int(attacker.arts[action["art_index"]].get("damage", 0) or 0)
        with_adv = art_damage(attacker.arts[action["art_index"]], target)
        weak_d = with_adv - base_d
        damage = max(0, with_adv + extra_damage)
        target.add_damage(damage)
        self.attacked_zones.add(action["source"])
        self.attacked_members.add(attacker.id)
        self._event("attack", player_id=side.player_id, source=action["source"],
                    attacker=attacker.number, art_index=action["art_index"],
                    target_player=defender.player_id, target=action["target"],
                    target_card=target.number, damage=damage, base_damage=base_d,
                    weakness_bonus=weak_d, bonus=extra_damage,
                    total_damage=target.damage, hp=target.hp + target.extra_hp)
        # No attack text can produce additional targets in BASIC.
        if target.damage >= target.hp + target.extra_hp:
            if self.effects:
                # hBP07-027 Ookami Mio 1st Art 1 ([Center] only): draw 1 when this Art Downs an opposing Holomem
                if attacker.number == 'hBP07-027' and action['source'] == 'Center' and action['art_index'] == 0:
                    self.effects.draw(self, 1)
                self.effects.check_timing(self)
                if not self.effects.frame and not self.pending_choice:
                    self.effects._flush_deferred_life(self)
            else:
                life_damage = 2 if target.buzz else 1
                archived = defender.down_member(action["target"])
                self._event("member_down", player_id=defender.player_id, zone=action["target"],
                            card_number=target.number, archived=[c.number for c in archived], life_damage=life_damage)
                # Defeat and orphan cleanup precede Life transfer (11.2-11.5).
                if not self._check_basic_defeat():
                    self.pending_choice = {"kind": "attach_life", "player_id": defender.player_id,
                                           "remaining": life_damage}
                    self._reveal_life()

    def _check_basic_defeat(self):
        losers = [(p, p.check_defeat_conditions()[1]) for p in self.players.values()
                  if p.check_defeat_conditions()[0]]
        if not losers:
            return False
        if len(losers) == 2:
            self._finish_game("Draw", "; ".join(f"{p.player_id}: {why}" for p, why in losers))
        else:
            loser, reason = losers[0]
            self._finish_game(next(pid for pid in self.players if pid != loser.player_id), reason)
        return True

    def _choice_actions(self):
        choice = self.pending_choice
        side = self.players[choice["player_id"]]
        if choice["kind"] == "promote_center":
            return [{"type": "promote_center", "zone": z} for z, _ in self._center_candidates(side)]
        return [{"type": "attach_life", "zone": z} for z, card in side.zones.items() if card is not None]

    def _promote(self, side, zone):
        side.move_member(zone, "Center")
        self._event("center_promoted", player_id=side.player_id, source=zone,
                    card_number=side.zones["Center"].number, rested=side.zones["Center"].rested)

    def _reveal_life(self):
        side = self.players[self.pending_choice["player_id"]]
        card = side.life[0]
        card.flipUp()
        self.pending_choice["card_number"] = card.number
        self._event("life_revealed", player_id=side.player_id, card_number=card.number)

    def _apply_choice(self, action):
        choice = self.pending_choice
        side = self.players[choice["player_id"]]
        if choice["kind"] == "promote_center":
            self._promote(side, action["zone"])
            self.pending_choice = None
            self.turn_phase = TurnPhase.DRAW
            return
        card = side.life[0]
        side.take_life_damage_to_member(1, action["zone"])
        self._event("life_attached", player_id=side.player_id, zone=action["zone"],
                    card_number=card.number, life_remaining=len(side.life))
        choice["remaining"] -= 1
        if self._check_basic_defeat():
            return
        if choice["remaining"]:
            self._reveal_life()
        else:
            self.pending_choice = None
            if self.effects:
                self.effects.check_timing(self)
                self.effects._flush_deferred_life(self)
                if not self.pending_choice and self.effects.trigger_queue:
                    self.effects._pump_triggers(self)
