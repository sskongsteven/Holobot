"""Pure helpers for the explicit BASIC rules profile (no card text)."""
from collections import Counter
COLORS = {'W':'White', 'G':'Green', 'R':'Red', 'B':'Blue', 'P':'Purple', 'Y':'Yellow'}


def can_pay_art(card, cost):
    if not isinstance(cost, str) or any(c not in COLORS and c != 'N' for c in cost):
        return False
    cheers = [c for c in card.attached if c.cardType == 'Cheer']
    required = Counter(COLORS[c] for c in cost if c != 'N')
    available = Counter(c.cheer_color for c in cheers)
    return len(cheers) >= len(cost) and all(available[c] >= n for c, n in required.items())


def art_damage(art, target):
    bonus = art.get('advantageAmount', 0) if art.get('advantage') in target.color else 0
    return max(0, art['damage'] + bonus)


def same_action(left, right):
    """Reject bool-as-int IDs/indices as well as extra/missing fields."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same_action(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(same_action(a,b) for a,b in zip(left,right))
    return left == right
