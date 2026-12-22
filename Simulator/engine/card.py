# engine/card.py
from copy import deepcopy
from engine.db import get_card_raw_data
from engine.enums import BloomCode


class Card:
    def __init__(self, card_number: str, runtime_id: int, art_index: int = 0, *, raw_data=None):
        self.number = card_number
        self.art_index = art_index
        self.id = runtime_id  # Unique runtime instance ID (e.g., 1 to 71)

        # Runtime states
        self.attached = []  # Attached Cheers or Tool/Support cards
        self.onTopOf = []   # Underneath cards (for Bloom stacks)
        self.attachedTo = runtime_id
        self.rested = False
        self.faceDown = False
        self.trulyHidden = False
        self.onstage = False
        self.error = False

        # Initialize default values to prevent AttributeError
        self.cardType = "Unknown"
        self.name = ["Unnamed"]
        self.color = []
        self.tags = []
        self.extraNames = []
        self.cheer_color = "COLORLESS"

        # Robust case-insensitive check for legacy test scripts using "Cheer"
        if str(card_number).strip().lower() == "cheer":
            self.cardType = "Cheer"
            self.name = ["Cheer"]
            self.color = []
            self.cheer_color = "COLORLESS"
            return

        # Definitions may be shared; all mutable instance metadata must be private.
        raw_info = deepcopy(get_card_raw_data(card_number) if raw_data is None else raw_data)
        if not raw_info:
            print(f" [Warning] Card {card_number} not found in database.")
            self.error = True
            return

        self.cardType = raw_info.get("cardType", "Unknown")  # "Oshi", "Holomem", "Support", "Cheer"
        self.effect_ids = raw_info.get("effect_ids", [])
        self.effect_definitions = raw_info.get("effect_definitions", [])
        self.dataset_id = raw_info.get("dataset_id")
        self.bindings_verified = raw_info.get("bindings_verified", False)
        self.name = raw_info.get("name", ["Unnamed"])
        self.tags = raw_info.get("tags", [])
        self.extraNames = raw_info.get("extraNames", [])
        self.copy_limit = raw_info.get("copy_limit", raw_info.get("cardLimit", 4))

        # Parse color data (handles both list ["White"] and string "White").
        # Rule 2.4.2.1-2.4.2.3: Colorless ("無色") is NOT a color; strip sentinel values.
        color_data = raw_info.get("color", [])
        if isinstance(color_data, list):
            self.color = [c for c in color_data if isinstance(c, str) and c.upper() != "COLORLESS"]
        elif isinstance(color_data, str) and color_data and color_data.upper() != "COLORLESS":
            self.color = [color_data]
        else:
            self.color = []

        # Parse type-specific static attributes
        if self.cardType == "Oshi":
            self.life = raw_info.get("life", 5)
            self.skills = raw_info.get("skills", [])
            self.skill_cost = 0
            self.spskill_cost = 0
            for skill in self.skills:
                if not skill.get("stageSkill", False):
                    if skill.get("sp", False):
                        self.spskill_cost = skill.get("cost", 0)
                    else:
                        self.skill_cost = skill.get("cost", 0)

        elif self.cardType == "Holomem":
            self.bloomed_this_turn = False
            self.level = raw_info.get("level", 0)  # 0: Debut, 1: 1st, 2: 2nd, -1: Spot
            self.buzz = bool(raw_info.get("buzz", False))
            self.cannot_bloom = bool(raw_info.get("cannot_bloom", False))
            self.hp = raw_info.get("hp", 100)
            self.damage = 0
            self.offered_damage = 0
            self.extra_hp = 0
            self.baton_pass_cost = raw_info.get("batonPassCost", 1)
            self.default_baton_pass_cost = self.baton_pass_cost
            # Preserve the supplied metadata. These fields do not, by
            # themselves, implement an effect.
            self.effects = raw_info.get("effects", [])
            self.effect_marker = raw_info.get("effect")

            # Parse attacks (Arts)
            self.arts = {}

            for art in raw_info.get("arts", []):
                art_idx = art.get("artIndex", 0)

                if art_idx in self.arts:
                    raise ValueError(
                        f"Duplicate Arts index {art_idx} on {card_number}"
                    )

                # Retain advantage, advantageAmount, and future metadata.
                self.arts[art_idx] = dict(art)

        elif self.cardType == "Support":
            self.limited = bool(raw_info.get("limited", False))
            self.supportType = raw_info.get("supportType", "Event")  # "Item", "Event", "Tool", "Mascot", "Fan"

        elif self.cardType == "Cheer":
            self.cheer_color = self.color[0] if self.color else "COLORLESS"

    # --- Core Gameplay Helper Methods ---
    def is_color(self, color_name: str) -> bool:
        return color_name in self.color

    def is_colorless(self) -> bool:
        return len(self.color) == 0

    def shares_color(self, other_card) -> bool:
        """Rule 2.4.2.1 / 2.4.4: Colorless cards never share a color with any card."""
        return bool(set(self.color) & set(other_card.color))

    def has_name(self, name_check: str) -> bool:
        return name_check in self.name or name_check in self.extraNames

    def has_tag(self, tag_check: str) -> bool:
        return tag_check in self.tags

    def add_damage(self, amount: int):
        self.damage += amount
        if self.damage < 0:
            self.damage = 0

    def clear_damage(self):
        self.damage = 0

    def add_extra_hp(self, amount: int):
        self.extra_hp += amount
        if self.extra_hp < 0:
            self.extra_hp = 0

    def clear_extra_hp(self):
        self.extra_hp = 0

    def rest(self):
        if not self.rested:
            self.rested = True
            for card in self.onTopOf:
                card.rest()

    def unrest(self):
        if self.rested:
            self.rested = False
            for card in self.onTopOf:
                card.unrest()

    def has_name_in_common(self, other_card) -> bool:
        for n in (*self.name, *self.extraNames):
            if other_card.has_name(n):
                return True
        return False

    def can_bloom(self, other_card) -> BloomCode:
        # Rule 2.11.2.4: Spot (level == -1) and non-Spot Holomem with cannot_bloom cannot be Bloomed onto.
        if (self.cardType == "Holomem" and self.level > 0 and
                other_card.cardType == "Holomem" and other_card.level >= 0 and
                not getattr(other_card, "cannot_bloom", False) and
                self.has_name_in_common(other_card) and other_card.damage < self.hp):

            if other_card.level <= self.level:
                difference = self.level - other_card.level
                if difference <= 1:
                    if other_card.bloomed_this_turn:
                        return BloomCode.Instant
                    else:
                        return BloomCode.OK
                else:
                    return BloomCode.Skip
        return BloomCode.No

    def playOnTopOf(self, other_card):
        if other_card.rested:
            self.rest()
        self.onTopOf.append(other_card)
        self.onTopOf.extend(other_card.onTopOf)
        other_card.onTopOf = []
        for att in other_card.attached:
            self.attach(att)
        other_card.attached = []
        other_card.clear_damage()

    def bloom(self, other_card):
        self.damage = other_card.damage
        self.extra_hp = other_card.extra_hp
        self.playOnTopOf(other_card)
        self.bloomed_this_turn = True
        self.onstage = True
        other_card.onstage = False

    def unbloom(self):
        if len(self.onTopOf) == 0:
            return None
        new_card = self.onTopOf.pop(0)
        new_card.onTopOf = self.onTopOf
        self.onTopOf = []
        for att in self.attached:
            new_card.attach(att)
        self.attached = []
        new_card.damage = self.damage
        new_card.extra_hp = self.extra_hp
        new_card.onstage = True
        self.clear_damage()
        self.clear_extra_hp()
        self.unrest()
        self.onstage = False
        return new_card

    def attach(self, other_card):
        other_card.unrest()
        self.attached.append(other_card)
        other_card.attachedTo = self.id

    def flipUp(self):
        self.faceDown = False
        self.trulyHidden = False

    def flipDown(self):
        self.faceDown = True

    def trulyHide(self):
        self.flipDown()
        self.trulyHidden = True

