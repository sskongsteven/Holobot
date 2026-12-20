# engine/db.py
import os
import json

# Global database dict
_CARD_DATABASE = {}


def initialize_database():
    """
    Loads cardData.json from the data folder into memory.
    """
    global _CARD_DATABASE
    # Find the data/cardData.json file relative to the project root
    base_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.normpath(os.path.join(base_dir, "../data/cardData.json"))

    if not os.path.exists(json_path):
        raise FileNotFoundError(f"Missing official cardData.json at: {json_path}. Please place the JSON file there.")

    with open(json_path, 'r', encoding='utf-8') as file:
        _CARD_DATABASE = json.load(file)
    print(f" -> hololive OCG Database successfully loaded. Total cards: {len(_CARD_DATABASE)}")


def get_card_raw_data(card_number: str) -> dict:
    """
    Fetches raw static dictionary of a card by its number (e.g., 'hBP01-009').
    """
    if not _CARD_DATABASE:
        initialize_database()
    return _CARD_DATABASE.get(card_number, {})

