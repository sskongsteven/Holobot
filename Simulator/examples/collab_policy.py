"""Rank a front row using payable Arts, public targets and the Center damage bonus."""
from collections import Counter
from engine.start01_effects import DANCE
from examples.cheer_policy import CheerPolicy, art_options


class CollabPolicy(CheerPolicy):
    def __init__(self, catalog):
        super().__init__(catalog)
        self.dance_members = {n for n in catalog.card_ids if DANCE in catalog.definition(n)['effect_ids']}

    def choose(self, view, actions):
        original, reason = super().choose(view, actions)
        if original['type'] != 'collab':
            return original, reason
        options = [a for a in actions if a['type']=='collab']
        if len(options)==1:
            return original, ''
        zone, _, reason = self.rank_fronts(view, [a['zone'] for a in options], original['zone'])
        return next(a for a in options if a['zone']==zone), reason

    def rank_fronts(self, view, candidates, preferred, entering=True):
        """Use the same calculation for a hypothetical placement and the real Main-phase choice."""
        pid = view['current_player_id']
        side = view['players'][pid]
        opponent = next(s for k,s in view['players'].items() if k!=pid)
        targets = [opponent['zones'][z] for z in ('Center','Collab') if opponent['zones'][z]]
        if (side['first_turn'] and pid==view['first_player_id']) or not targets:
            return preferred, (0,0), ''
        zones = side['zones']
        bonuses = view.get('effect_state', {}).get('bonus_by_zone', {})

        def damage(zone, extra=0):
            member = zones.get(zone)
            if not member or member['rested']:
                return [0]*len(targets)
            counts = Counter(self.colors[a['card_number']] for a in member['attached'] if a.get('card_type')=='Cheer')
            arts = [member['arts'][i-1] for gap,_,i in art_options(member,counts) if gap==0]
            return [max((art['damage'] + bonuses.get(zone,0) + extra +
                         (art.get('advantageAmount',0) if art.get('advantage') in target['color'] else 0)
                         for art in arts), default=0) for target in targets]

        center = damage('Center')
        boosted = damage('Center',20)
        remaining = [t['hp']-t['damage'] for t in targets]

        def rank(zone):
            dance = entering and zone is not None and zones[zone]['card_number'] in self.dance_members
            first = boosted if dance else center
            second = damage(zone)
            outcomes = []
            for i,left in enumerate(first):
                for j,right in enumerate(second):
                    if i==j:
                        total = left if left>=remaining[i] else left+right
                        outcomes.append((int(total>=remaining[i]),min(total,remaining[i])))
                    else:
                        outcomes.append((int(left>=remaining[i])+int(right>=remaining[j]),
                                         min(left,remaining[i])+min(right,remaining[j])))
            return max(outcomes), dance and first!=center

        ranked = [(zone,*rank(zone)) for zone in candidates]
        winner,best,bonus = max(ranked,key=lambda r:(r[1],r[0]==preferred))
        why = 'adds 20 to Center’s payable Art' if bonus else 'has the best projected attacks on the opposing front row'
        if winner==preferred and all(score==best for _,score,_ in ranked):
            why = 'keeps the previous choice because the projected attacks tie'
        return winner, best, f'Collab from {winner} · {why}.'
