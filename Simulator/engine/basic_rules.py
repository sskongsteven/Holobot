"""Pure helpers for the explicit BASIC rules profile (no card text)."""
from collections import Counter
COLORS = {'W':'White', 'G':'Green', 'R':'Red', 'B':'Blue', 'P':'Purple', 'Y':'Yellow'}


def can_pay_art_colors(cost: str, cheer_color_sets: list[set[str]]) -> bool:
    """Check whether attached Cheers (each providing a set of effective colors) can pay an Art cost."""
    if not isinstance(cost, str) or any(c not in COLORS and c != 'N' for c in cost):
        return False
    if len(cheer_color_sets) < len(cost):
        return False
    needed = [COLORS[c] for c in cost if c != 'N']
    if not needed:
        return True
    # Exact small bipartite matching (len(needed) <= 6 in hOCG)
    used = [False] * len(cheer_color_sets)

    def backtrack(idx: int) -> bool:
        if idx == len(needed):
            return True
        col = needed[idx]
        for i, cset in enumerate(cheer_color_sets):
            if not used[i] and col in cset:
                used[i] = True
                if backtrack(idx + 1):
                    return True
                used[i] = False
        return False

    return backtrack(0)


def can_pay_art(card, cost):
    if not isinstance(cost, str) or any(c not in COLORS and c != 'N' for c in cost):
        return False
    cheers = [c for c in card.attached if c.cardType == 'Cheer']
    required = Counter(COLORS[c] for c in cost if c != 'N')
    available = Counter(c.cheer_color for c in cheers)
    return len(cheers) >= len(cost) and all(available[c] >= n for c, n in required.items())


def parse_baton_cost(cost, mod: int = 0) -> tuple[int, Counter]:
    """Parse Baton Pass cost (int colorless count or colored cost string like 'WN') with modifier.

    Rules 2.10.1, 8.7.2, 10.5.2. Returns (total_cheers_required, required_color_counts).
    """
    if type(cost) is int and cost >= 0:
        return max(0, cost + mod), Counter()
    if isinstance(cost, str) and all(c in COLORS or c == 'N' for c in cost):
        required = Counter(COLORS[c] for c in cost if c != 'N')
        colorless = sum(1 for c in cost if c == 'N')
        adj_colorless = max(0, colorless + mod)
        return sum(required.values()) + adj_colorless, required
    raise ValueError(f'Unsupported baton pass cost: {cost!r}')


def can_pay_baton(card, cost, mod: int = 0) -> bool:
    total, required = parse_baton_cost(cost, mod)
    cheers = [c for c in card.attached if c.cardType == 'Cheer']
    if len(cheers) < total:
        return False
    if not required:
        return True
    available = Counter(c.cheer_color for c in cheers)
    return all(available[col] >= n for col, n in required.items())


def valid_baton_payment(card, cheer_ids: list[int], cost, mod: int = 0) -> bool:
    total, required = parse_baton_cost(cost, mod)
    if len(cheer_ids) != total or len(set(cheer_ids)) != len(cheer_ids):
        return False
    cheer_map = {c.id: c for c in card.attached if c.cardType == 'Cheer'}
    if not all(cid in cheer_map for cid in cheer_ids):
        return False
    if not required:
        return True
    paid_colors = Counter(cheer_map[cid].cheer_color for cid in cheer_ids)
    return all(paid_colors[col] >= n for col, n in required.items())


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
