# engine/deck_validator.py
from engine.db import get_card_raw_data
from engine.card import Card


def validate_and_prepare_deck(deck_list: dict, *, catalog=None) -> tuple:
    """
    Validates deck composition and converts it to Card objects.
    Returns: (oshi_card, main_deck, cheer_deck, is_valid, message)
    """
    # Explicit injection avoids replacing the global legacy database.
    if catalog is not None:
        from engine.catalog import CatalogError
        try:
            deck_list = catalog.expand_deck(deck_list)
        except CatalogError as exc:
            return None, [], [], False, str(exc)
    lookup = catalog.raw_card if catalog is not None else get_card_raw_data

    oshi_number = deck_list.get("oshi")
    main_numbers = deck_list.get("deck", [])
    cheer_numbers = deck_list.get("cheer", [])

    if not oshi_number:
        return None, [], [], False, "Missing Oshi card"
    oshi_info = lookup(oshi_number)
    if oshi_info.get("cardType") != "Oshi":
        return None, [], [], False, f"Card {oshi_number} is not a valid Oshi card"

    if len(main_numbers) != 50:
        return None, [], [], False, f"Invalid main deck size: {len(main_numbers)} (Expected: 50)"

    if len(cheer_numbers) != 20:
        return None, [], [], False, f"Invalid cheer deck size: {len(cheer_numbers)} (Expected: 20)"

    card_counts = {}
    for num in main_numbers:
        card_counts[num] = card_counts.get(num, 0) + 1
        raw_info = lookup(num)
        if not raw_info:
            return None, [], [], False, f"Main deck contains unknown card: {num}"

        if raw_info.get("cardType") in ["Oshi", "Cheer"]:
            return None, [], [], False, f"Main deck cannot contain Oshi or Cheer cards: {num}"

    for num, count in card_counts.items():
        raw_info = lookup(num)
        limit = raw_info.get("copy_limit", raw_info.get("cardLimit", 4))
        if limit == -1:
            limit = 50
        if type(limit) is not int or limit < 1:
            limit = 4
        if count > limit:
            return None, [], [], False, f"Card {num} exceeds the {limit}-copy limit (Found: {count})"

    for num in cheer_numbers:
        raw_info = lookup(num)
        if not raw_info or raw_info.get("cardType") != "Cheer":
            return None, [], [], False, f"Cheer deck contains non-Cheer card: {num}"

    runtime_id_counter = 1
    def make_card(number, runtime_id):
        if catalog is None:
            return Card(number, runtime_id)
        return Card(number, runtime_id, raw_data=lookup(number))

    oshi_card = make_card(oshi_number, runtime_id_counter)
    runtime_id_counter += 1

    main_deck = []
    for num in main_numbers:
        main_deck.append(make_card(num, runtime_id_counter))
        runtime_id_counter += 1

    cheer_deck = []
    for num in cheer_numbers:
        cheer_deck.append(make_card(num, runtime_id_counter))
        runtime_id_counter += 1

    return oshi_card, main_deck, cheer_deck, True, "Validation successful"

