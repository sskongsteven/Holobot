# engine/enums.py
from enum import IntEnum


class BloomCode(IntEnum):
    OK = 0
    Instant = 1
    Skip = 2
    No = 3


class Fuda(IntEnum):
    deck = 0
    cheerDeck = 1
    archive = 2
    holopower = 3


class TurnPhase(IntEnum):
    RESET = 0
    DRAW = 1
    CHEER = 2
    MAIN = 3
    PERFORMANCE = 4
    END = 5
