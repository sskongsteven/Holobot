# engine/player_side.py
from __future__ import annotations

import random
from engine.card import Card
from engine.enums import BloomCode


class PlayerSide:
    def __init__(
            self,
            player_id: str,
            player_name: str,
            oshi_card: Card,
            main_deck: list[Card],
            cheer_deck: list[Card],
            rng: random.Random | None = None,
    ):
        self.player_id = player_id
        self.name = player_name
        self.oshi = oshi_card

        # Own the zone containers. Card instances must also be newly created
        # for each game; copying these lists does not clone the cards.
        self.deck = list(main_deck)
        self.cheer_deck = list(cheer_deck)

        self.rng = rng if rng is not None else random.Random()

        self.starting_hand_drawn = False
        self.mulligan_penalty_applied = False
        self.life_setup_complete = False
        self.hand = []
        self.life = []
        self.archive = []
        self.holopower = []
        self.revealed = []
        self.collab = None

        # Board positions storing Card objects directly (None represents empty zone)
        self.zones = {
            "Center": None,
            "Collab": None,
            "Back1": None,
            "Back2": None,
            "Back3": None,
            "Back4": None,
            "Back5": None,
            "Back6": None,
        }

        # Mulligan tracking variables
        self.forced_mulligan_count = 0
        self.voluntary_mulligan_performed = False

        # Game flow status flags
        self.is_turn = False
        self.first_turn = True
        self.preliminary_phase = True
        self.in_mulligans = True

        # Rule execution flags
        self.deck_out_triggered = False
        self.life_damage_failed = False

    def shuffle_deck(self):
        self.rng.shuffle(self.deck)

    def shuffle_cheer_deck(self):
        self.rng.shuffle(self.cheer_deck)

    def draw_card(self, count: int = 1) -> bool:
        """
        Perform a generic draw.

        Draw as many cards as possible. Return whether all requested
        cards were drawn. Failure does NOT itself cause a game loss.

        Rules: 1.3.2, 1.3.2.2, 5.7.1, 5.7.2.
        """
        if type(count) is not int:
            raise TypeError("Draw count must be an integer.")

        if count <= 0:
            return True

        drawn = min(count, len(self.deck))
        self.hand.extend(self.deck[:drawn])
        del self.deck[:drawn]

        return drawn == count

    def draw_for_hand_step(self) -> bool:
        """
        Execute only the mandatory one-card Hand Step draw.

        The game controller must end the game immediately if this
        returns False. Rule: 7.3.2.1.
        """
        if not self.deck:
            self.deck_out_triggered = True
            return False

        return self.draw_card(1)

    def setup_life_cards(self) -> bool:
        """
        Move Cheer cards to Life face down, once.

        The controller must call this after both players have
        completed setup placement. Rule: 6.2.1.11.

        List index zero represents the top of Life.
        """
        if not self.preliminary_phase:
            return False

        if self.life_setup_complete or self.life:
            return False

        if self.oshi is None or self.oshi.cardType != "Oshi":
            return False

        life_count = self.oshi.life

        if type(life_count) is not int or life_count < 0:
            raise ValueError("Oshi Life must be a non-negative integer.")

        if len(self.cheer_deck) < life_count:
            raise RuntimeError(
                "Invalid setup state: insufficient Cheer cards "
                "for starting Life."
            )

        cards = self.cheer_deck[:life_count]
        del self.cheer_deck[:life_count]

        for card in cards:
            card.trulyHide()

        self.life.extend(cards)
        self.life_setup_complete = True
        return True

    def take_life_damage_to_member(self, amount: int, target_zone_key: str) -> bool:
        """
        Takes life damage card-by-card. For each damage point, removes the top card from
        the life zone, flips it face up, and attaches it as a Cheer card to the
        Holomem in the chosen board zone.
        """
        if target_zone_key not in self.zones or self.zones[target_zone_key] is None:
            # Cannot attach to an empty zone or invalid zone
            return False

        target_member = self.zones[target_zone_key]

        for _ in range(amount):
            if not self.life:
                self.life_damage_failed = True
                return False

            # Pop life card (which is a Cheer card)
            cheer_card = self.life.pop(0)
            cheer_card.flipUp()

            # Attach the Cheer card directly to the chosen Holomem
            target_member.attach(cheer_card)

        return True

    def check_defeat_conditions(self) -> tuple[bool, str]:
        """
        Evaluates official defeat conditions according to Rules 11.2 & 1.2.1:
        1. Deck out: Attempted to draw from an empty deck during the Hand Step.
        2. Life Depleted: No cards remain in the Life Area when damage is processed.
        3. Stage Collapse: No Holomem present in any Stage position (Center, Collab, Backstage).
        """
        if self.deck_out_triggered:
            return True, "Deck out (Failed to draw from empty main deck)"

        if self.life_damage_failed:
            return True, "Life fully depleted under damage"

        if len(self.life) == 0 and not self.preliminary_phase:
            return True, "Life depleted (No cards remaining in Life Area)"

        # Check if any Holomem is placed on any Stage zone
        has_active_holomem = False
        if self.zones["Center"] is not None:
            has_active_holomem = True
        elif self.zones["Collab"] is not None:
            has_active_holomem = True
        else:
            for i in range(1, 7):
                if self.zones[f"Back{i}"] is not None:
                    has_active_holomem = True
                    break

        if not has_active_holomem and not self.preliminary_phase:
            return True, "Stage collapse (No Holomem present in any Stage position)"

        return False, ""

    def has_legal_hand(self) -> bool:
        """Checks if hand contains at least one Debut (Level 0) Holomem card."""
        for card in self.hand:
            if card.cardType == "Holomem" and card.level == 0:
                return True
        return False

    def draw_starting_hand(self) -> bool:
        """
        Draw the initial seven cards once.

        The controller must already have shuffled the decks and
        determined who goes first. Rules: 6.2.1.2–6.2.1.6.
        """
        if not self.preliminary_phase or not self.in_mulligans:
            return False

        if self.starting_hand_drawn or self.hand:
            return False

        if len(self.deck) < 7:
            raise RuntimeError(
                "Invalid setup state: fewer than seven cards "
                "available for the initial hand."
            )

        self.forced_mulligan_count = 0
        self.voluntary_mulligan_performed = False

        self.draw_card(7)
        self.starting_hand_drawn = True
        return True

    def must_lose_for_failed_mulligans(self) -> bool:
        """
        Evaluate during the forced-mulligan hand check, after the
        required hand reveal.

        Reaching six redraws alone is NOT a loss. The current hand
        must still lack a Debut Holomem. Rule: 6.2.1.9.1.
        """
        return (
                self.preliminary_phase
                and self.in_mulligans
                and self.starting_hand_drawn
                and not self.has_legal_hand()
                and self.forced_mulligan_count >= 6
        )

    def execute_forced_mulligan(self) -> bool:
        """
        Perform one required redraw.

        Before calling:
        - the controller must be in the forced-mulligan phase;
        - the current hand must have been revealed;
        - any loss under 6.2.1.9.1 must have been handled.

        Rules: 6.2.1.9–6.2.1.9.2.1.
        """
        if not self.preliminary_phase or not self.in_mulligans:
            return False

        if not self.starting_hand_drawn:
            return False

        if len(self.hand) != 7 or self.has_legal_hand():
            return False

        if self.must_lose_for_failed_mulligans():
            return False

        self.deck.extend(self.hand)
        self.hand.clear()
        self.shuffle_deck()
        self.draw_card(7)

        self.forced_mulligan_count += 1
        return True

    def execute_voluntary_mulligan(self) -> bool:
        """
        Perform the optional seven-card redraw once.

        The controller must allow this only during the voluntary
        mulligan phase, in first-player order.
        Rules: 6.2.1.7–6.2.1.7.1.
        """
        if not self.preliminary_phase or not self.in_mulligans:
            return False

        if not self.starting_hand_drawn:
            return False

        if self.voluntary_mulligan_performed:
            return False

        # A voluntary redraw cannot follow a forced redraw.
        if self.forced_mulligan_count != 0:
            return False

        if len(self.hand) != 7:
            return False

        self.deck.extend(self.hand)
        self.hand.clear()
        self.shuffle_deck()
        self.draw_card(7)

        self.voluntary_mulligan_performed = True
        return True

    def place_center_member(self, card: Card) -> bool:
        """
        Place a Debut Holomem face down during setup.

        The controller must enforce the Center-placement timing.
        Rule: 6.2.1.10.1.
        """
        if not self.preliminary_phase or self.in_mulligans:
            return False

        if self.zones["Center"] is not None:
            return False

        if self.mulligan_penalty_applied:
            return False

        if (
                card not in self.hand
                or card.cardType != "Holomem"
                or card.level != 0
        ):
            return False

        self.hand.remove(card)
        self.zones["Center"] = card

        card.onstage = True
        card.unrest()
        card.flipDown()
        return True

    def apply_mulligan_penalty(
            self,
            cards_to_bottom: list[Card],
    ) -> bool:
        """
        Return exactly the forced-redraw count to the deck bottom.

        Selection order is the resulting top-to-bottom order within
        the returned group. Validate everything before moving cards.

        Rule: 6.2.1.10.2.
        """
        if not self.preliminary_phase or self.in_mulligans:
            return False

        if self.mulligan_penalty_applied:
            return False

        selected = list(cards_to_bottom)

        if len(selected) != self.forced_mulligan_count:
            return False

        # A physical card cannot be selected twice.
        if len({id(card) for card in selected}) != len(selected):
            return False

        if any(card not in self.hand for card in selected):
            return False

        for card in selected:
            self.hand.remove(card)

        self.deck.extend(selected)
        self.mulligan_penalty_applied = True
        return True





    def deploy_member(self, card, zone):
        """Controller validates legality before zone movement."""
        self.hand.remove(card)
        self.zones[zone] = card
        card.onstage = True
        card.unrest()
        card.flipUp()

    def can_bloom_on_stage(
            self,
            card: Card,
            zone: str,
            *,
            entered_this_turn=(),
            allow_skip: bool = False,
            allow_instant: bool = False,
    ) -> bool:
        """Validate official Bloom legality (Rules 5.14.1, 5.28.1, 2.11.2.4).

        Even 'Bloom one more time' (5.28.1 / allow_instant) cannot bypass first_turn (5.14.1.1).
        """
        if self.first_turn:
            return False
        old = self.zones.get(zone)
        if old is None or old.cardType != "Holomem":
            return False
        if not allow_instant and old.id in entered_this_turn:
            return False
        code = card.can_bloom(old)
        if code == BloomCode.OK:
            return True
        if code == BloomCode.Instant:
            return bool(allow_instant)
        if code == BloomCode.Skip:
            return bool(allow_skip)
        return False

    def bloom_member(
            self,
            card,
            zone,
            *,
            entered_this_turn=(),
            allow_skip: bool = False,
            allow_instant: bool = False,
            validate: bool = False,
    ):
        if validate and not self.can_bloom_on_stage(
                card, zone, entered_this_turn=entered_this_turn,
                allow_skip=allow_skip, allow_instant=allow_instant,
        ):
            raise ValueError(f"Illegal Bloom onto {zone}: {card.number}")
        self.hand.remove(card)
        card.bloom(self.zones[zone])
        card.flipUp()
        self.zones[zone] = card

    def leave_stage_to(self, zone: str, destination: str = "hand") -> list[Card]:
        """Remove a stage Holomem to hand/deck; archive all stacked/attached cards (Rule 4.4.7)."""
        card = self.zones.get(zone)
        if card is None:
            return []
        self.zones[zone] = None
        archived = [*card.onTopOf, *card.attached]
        card.onTopOf = []
        card.attached = []
        card.onstage = False
        card.unrest()
        card.attachedTo = card.id
        if card.cardType == "Holomem":
            card.clear_damage()
            card.clear_extra_hp()
            card.bloomed_this_turn = False
        if destination == "hand":
            card.flipUp()
            self.hand.append(card)
        elif destination == "deck_top":
            card.flipDown()
            self.deck.insert(0, card)
        elif destination == "deck_bottom":
            card.flipDown()
            self.deck.append(card)
        elif destination == "archive":
            self.archive_cards([card])
        else:
            raise ValueError(f"Unknown leave_stage destination: {destination!r}")
        if archived:
            self.archive_cards(archived)
        return archived

    def return_to_debut(self, zone: str, destination: str = "hand") -> list[Card]:
        """Return a Bloomed Holomem to its underlying Debut card (Rule 5.15 / Debutに戻す)."""
        card = self.zones.get(zone)
        if card is None or not card.onTopOf:
            return []
        debut_idx = None
        for i in range(len(card.onTopOf) - 1, -1, -1):
            if card.onTopOf[i].cardType == "Holomem" and card.onTopOf[i].level == 0:
                debut_idx = i
                break
        if debut_idx is None:
            return []
        debut = card.onTopOf[debut_idx]
        removed = [card, *card.onTopOf[:debut_idx]]
        remaining_under = card.onTopOf[debut_idx + 1:]
        was_rested = card.rested
        debut.onTopOf = remaining_under
        debut.attached = []
        for att in card.attached:
            debut.attach(att)
        card.attached = []
        card.onTopOf = []
        debut.damage = card.damage
        debut.extra_hp = card.extra_hp
        debut.onstage = True
        debut.flipUp()
        if was_rested:
            debut.rest()
        else:
            debut.unrest()
        self.zones[zone] = debut
        if destination == "archive":
            self.archive_cards(removed)
        else:
            for c in removed:
                c.onstage = False
                c.unrest()
                c.attachedTo = c.id
                if c.cardType == "Holomem":
                    c.clear_damage()
                    c.clear_extra_hp()
                    c.bloomed_this_turn = False
                if destination == "hand":
                    c.flipUp()
                elif destination in ("deck_top", "deck_bottom"):
                    c.flipDown()
                else:
                    raise ValueError(f"Unknown return_to_debut destination: {destination!r}")
            if destination == "hand":
                self.hand.extend(removed)
            elif destination == "deck_top":
                self.deck[:0] = removed
            elif destination == "deck_bottom":
                self.deck.extend(removed)
        return removed

    def move_member(self, source, target):
        self.zones[source], self.zones[target] = self.zones[target], self.zones[source]

    def archive_cards(self, cards):
        for card in cards:
            card.onstage = False
            card.flipUp()
            card.unrest()
            card.attachedTo = card.id
            if card.cardType == "Holomem":
                card.clear_damage()
                card.clear_extra_hp()
                card.bloomed_this_turn = False
            self.archive.append(card)

    def down_member(self, zone):
        """Archive the complete Bloom stack and attachments (11.3-11.4)."""
        card = self.zones[zone]
        self.zones[zone] = None
        moved = [card, *card.onTopOf, *card.attached]
        card.onTopOf = []
        card.attached = []
        self.archive_cards(moved)
        return moved

    def pay_holopower(self, cost):
        if len(self.holopower) < cost:
            raise ValueError('Insufficient holo Power')
        spent = [self.holopower.pop() for _ in range(cost)]
        self.archive_cards(spent)
        return [card.number for card in spent]

    def begin_support(self, card):
        self.hand.remove(card)
        card.flipUp()
        self.revealed.append(card)

    def finish_support(self, runtime_id):
        card = next(c for c in self.revealed if c.id == runtime_id)
        self.revealed.remove(card)
        self.archive_cards([card])

    def attach_support(self, card: Card, zone: str):
        """Attach a Tool, Mascot, or Fan Support card from hand onto an onstage Holomem."""
        host = self.zones.get(zone)
        if host is None or host.cardType != "Holomem":
            raise ValueError(f"Cannot attach Support to invalid zone {zone!r}")
        self.hand.remove(card)
        card.flipUp()
        host.attach(card)

    def shuffle_hand_into_deck(self):
        self.deck.extend(self.hand)
        self.hand.clear()
        self.shuffle_deck()

    def take_into_hand(self, source, card):
        source.remove(card)
        card.flipUp()
        self.hand.append(card)

    def hand_to_power(self, card):
        self.hand.remove(card)
        card.trulyHide()
        self.holopower.append(card)

    def send_cheer(self, source, card, zone):
        source.remove(card)
        card.flipUp()
        self.zones[zone].attach(card)

    def resolve_look(self, looked_ids, take, bottom):
        cards = {c.id:c for c in self.deck[:len(looked_ids)]}
        del self.deck[:len(looked_ids)]
        taken = [cards[i] for i in take]
        self.hand.extend(taken)
        self.deck.extend(cards[i] for i in bottom)
        return taken
