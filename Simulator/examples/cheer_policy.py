"""Choose a regular Cheer recipient using the acting player's observation and printed card data."""
from collections import Counter
from engine.basic_rules import COLORS
from examples.demo_start01_match import decide


def art_options(member, available):
    """Return the additional Cheer needed, printed damage and Art number for every Art."""
    result = []
    for index, art in member['arts'].items():
        cost = art['cost']
        matching = Counter(COLORS[c] for c in cost if c != 'N')
        missing = max(len(cost) - sum(available.values()), sum((matching - available).values()))
        result.append((missing, art['damage'], index + 1))
    return result


def payable_damage(options):
    return max((damage for gap,damage,_ in options if gap==0), default=0)


class CheerPolicy:
    def __init__(self, catalog):
        cards = {n: catalog.definition(n) for n in catalog.card_ids}
        self.colors = {n: c['colors'][0].title() for n, c in cards.items() if c['card_type'] == 'cheer'}
        self.scores = {n: (c['hp'] or 0) + 2*max((a['base_damage'] for a in c['arts']), default=0)
                       for n, c in cards.items()}

    def choose(self, view, actions):
        baseline = decide(view, actions, self.scores.__getitem__)
        if baseline['type'] != 'attach_cheer':
            return baseline, ''
        pid = view['current_player_id']
        side = view['players'][pid]
        zones = side['zones']
        color = self.colors[view['pending_cheer']['card_number']]
        can_attack = not (side['first_turn'] and pid == view['first_player_id'])
        cheer = {z: Counter(self.colors[c['card_number']] for c in member['attached']
                            if c.get('card_type') == 'Cheer')
                 for z, member in zones.items() if member}
        ready_backs = [z for z in cheer if z.startswith('Back') and not zones[z]['rested']]

        # Cost data stays keyed by physical zone, including for duplicate holomem.
        before = {z: art_options(zones[z], counts) for z, counts in cheer.items()}
        after = {z: art_options(zones[z], counts + Counter([color])) for z, counts in cheer.items()}

        def evaluate(target):
            front = [z for z in ('Center','Collab') if z in cheer and not zones[z]['rested']]
            if 'Collab' not in cheer and ready_backs:
                # The existing Main-phase policy sends the most-attached ready Back member to Collab.
                projected = max(ready_backs, key=lambda z: (len(zones[z]['attached']) + (z==target),
                                                            self.scores[zones[z]['card_number']]))
                front.append(projected)
            damage = sum(payable_damage(after[z] if z==target else before[z]) for z in front) if can_attack else 0
            progress = [(gap, dmg, index) for (old,_,_), (gap,dmg,index) in zip(before[target],after[target])
                        if gap < old]
            best_ready_before = payable_damage(before[target])
            future = max(((1/(1+gap), dmg) for gap,dmg,_ in progress if dmg>best_ready_before), default=(0,0))
            score = (damage, future, target==baseline['zone'])
            unlocked = [a for a in progress if a[0]==0 and a[1]>best_ready_before]
            if can_attack and target in front and unlocked:
                index = max(unlocked, key=lambda a:a[1])[2]
                effect = f'pays for Art {index}' + (' if it enters Collab' if target.startswith('Back') else ' this turn')
            elif progress:
                gap, _, index = min(progress, key=lambda a:(a[0], -a[1]))
                effect = f'pays for Art {index}' if not gap else f'leaves Art {index} {gap} Cheer short'
            else:
                effect = 'adds a reserve Cheer to this holomem'
            return score, f'{color} Cheer → {target}: {effect}.'

        ranked = [(action, *evaluate(action['zone'])) for action in actions]
        action, _, reason = max(ranked, key=lambda row: row[1])
        return action, reason
