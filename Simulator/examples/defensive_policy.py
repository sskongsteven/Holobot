"""Compare legal Center plays using visible threats and the cost of sustaining Arts."""
from collections import Counter
from itertools import combinations, product

from engine.start01_effects import ALIASES, AZKI, DESTINY, SORA, SYMPATHY
from examples.cheer_policy import art_options
from examples.life_policy import LifePolicy


class DefensivePolicy(LifePolicy):
    def __init__(self, catalog):
        super().__init__(catalog)
        self.printed = {n: catalog.raw_card(n) for n in catalog.card_ids}
        self.pull_cost = next(s['cost'] for s in self.printed['hSD01-001']['skills'] if s['sp'])

    def cheers(self, member):
        return Counter(self.colors[c['card_number']] for c in member['attached'] if c.get('card_type') == 'Cheer')

    def readiness(self, member):
        # Discount an Art that still needs a Cheer; unaffordable finishers contribute little.
        options = art_options(member, self.cheers(member))
        return max((damage / (1 + gap)**2 for gap, damage, _ in options), default=0)

    def pay(self, member, action):
        eligible = set(action['candidate_cheer_ids'])
        best = None
        seen = set()
        for cards in combinations([c for c in member['attached'] if c.get('card_id') in eligible], action['cost']):
            colors = tuple(sorted(c['card_number'] for c in cards))
            if colors in seen:
                continue
            seen.add(colors)
            ids = [c['card_id'] for c in cards]
            kept = dict(member, attached=[c for c in member['attached'] if c.get('card_id') not in ids])
            counts = self.cheers(kept)
            # With two Green already attached, either Start01 Cheer completes GGN.
            next_arts = [art_options(kept, counts + Counter([color])) for color in set(self.colors.values())]
            followup = sum(max((d for gap,d,_ in opts if gap==0), default=0) for opts in next_arts)
            rank = (self.readiness(kept), followup)
            if best is None or rank > best[0]:
                best = rank, kept, ids
        return best[1:]

    def bloom(self, member, hand_card):
        number = hand_card['card_number']
        raw = self.printed[number]
        names = list(raw['name'])
        if ALIASES in raw['effect_ids']:
            names.extend([SORA, AZKI])
        extra_hp = member['hp'] - self.printed[member['card_number']]['hp']
        return dict(member, **hand_card, name=names, color=raw['color'], level=raw['level'],
                    hp=raw['hp'] + extra_hp, arts={a['artIndex']: a for a in raw['arts']},
                    stack=[member['card_number'], *member['stack']], bloomed_this_turn=True)

    def reply_cost(self, view, side, enemy, zones):
        """Worst visible reply: two Arts, one regular Cheer total, optional public Sora pull."""
        attackers = enemy['zones']
        center = attackers['Center']
        if not center:
            return 0, False
        backs = [c for z,c in attackers.items() if z.startswith('Back') and c]
        has_azki = any(c and AZKI in c['name'] for c in attackers.values())
        cheer_budget = int(enemy['cheer_deck_count'] > 0)
        exposed = [z for z in ('Center','Collab') if zones[z]]
        reserve = [z for z in zones if z.startswith('Back') and zones[z]]
        # Cache printed/payment arithmetic across possible Collab partners and pull targets.
        hits = {}
        def strikes(attacker, target, bonus, declare):
            key = (attacker['card_number'], tuple(sorted(self.cheers(attacker).items())),
                   tuple(target['color']), bonus, declare)
            if key not in hits:
                best = [0, 0]
                for gap, _, index in art_options(attacker, self.cheers(attacker)):
                    if gap > cheer_budget:
                        continue
                    art = attacker['arts'][index-1]
                    damage = art['damage'] + bonus
                    if art.get('advantage') in target['color']:
                        damage += art.get('advantageAmount', 0)
                    if SYMPATHY in art['effect_ids'] and has_azki:
                        damage += 50
                    if declare and DESTINY in art['effect_ids']:
                        damage += 100
                    best[gap] = max(best[gap], damage)
                hits[key] = best
            return hits[key]

        worst, center_threatened = 0, False
        stake = {z: (1 + int(c['card_number'] in self.buzz), self.readiness(c)) for z,c in zones.items() if c}
        stage_count = len(stake)
        for partner in [None, *backs]:
            power = enemy['holopower_count'] + int(bool(partner and enemy['deck_count']))
            can_pull = (enemy['oshi'] == 'hSD01-001' and enemy['player_id'] not in view['effect_state']['sp_used_by']
                        and power >= self.pull_cost)
            declare = enemy['oshi'] == 'hSD01-002' and power >= self.declare_cost
            fronts = [(exposed, False)]
            if can_pull:
                fronts.extend(([z for z in exposed if z != 'Center'] + [pulled], True)
                              for pulled in reserve)
                if not reserve:
                    fronts.append((exposed, True))
            for targets, sp in fronts:
                bonus = 20 if partner and partner['card_number'] in self.dance_members else 0
                if sp and 'White' in center['color']:
                    bonus += 50
                # The AZKi declaration is available for only one source.
                partner_destiny = partner and any(DESTINY in art['effect_ids'] for art in partner['arts'].values())
                allocations = [(declare, False)]
                if declare and partner_destiny:
                    allocations.append((False, True))
                for center_declare, partner_declare in allocations:
                    first = [(z, g, d) for z in targets for g,d in enumerate(strikes(center,zones[z],bonus,center_declare)) if d]
                    second = [(z, g, d) for z in targets
                              for g,d in enumerate(strikes(partner,zones[z],0,partner_declare)) if d] if partner else []
                    for a,b in product([(None,0,0), *first], [(None,0,0), *second]):
                        if a[1]+b[1] > cheer_budget:
                            continue
                        life = downs = 0
                        lost_value = 0
                        for z in {a[0], b[0]} - {None}:
                            damage = (a[2] if a[0]==z else 0) + (b[2] if b[0]==z else 0)
                            if damage >= zones[z]['hp'] - zones[z]['damage']:
                                downs += 1
                                life += stake[z][0]
                                lost_value += 0.65 * stake[z][1] + 6 * zones[z]['level']
                                center_threatened |= z == 'Center'
                        terminal = life >= side['life_count'] or downs == stage_count
                        worst = max(worst, 150*life + lost_value + 1000*terminal)
        return worst, center_threatened

    @staticmethod
    def retired_zone(view):
        for event in reversed(view['public_events']):
            if event['type'] == 'turn_started':
                break
            if event['type'] == 'baton_pass' and event['player_id'] == view['current_player_id']:
                return event['zone']
        return None

    def main_choice(self, view, actions):
        return super().choose(view, actions)

    def choose(self, view, actions):
        if not any(a['type']=='end_main' for a in actions):
            return super().choose(view, actions)
        pid = view['current_player_id']
        side = view['players'][pid]
        enemy = next(p for key,p in view['players'].items() if key!=pid)
        zones = side['zones']
        center = zones['Center']
        retired = self.retired_zone(view)
        if retired and any(a['type']=='collab' and a['zone']==retired for a in actions):
            # The old Center can still come back to Collab for a visible winning attack.
            stage = dict(zones, Collab=zones[retired], **{retired:None})
            buffs = dict(view['effect_state']['bonus_by_zone'])
            buffs['Collab'] = buffs.pop(retired,0)
            if stage['Collab']['card_number'] in self.dance_members:
                buffs['Center'] = buffs.get('Center',0)+20
            projected = dict(view, players={**view['players'],pid:dict(side,zones=stage)},
                             effect_state={**view['effect_state'],'bonus_by_zone':buffs})
            if self.plan(projected)[0][0]:
                return next(a for a in actions if a['type']=='collab' and a['zone']==retired), 'Collab can finish the match.'
            actions = [a for a in actions if not (a['type']=='collab' and a['zone']==retired)]
        baseline, reason = self.main_choice(view, actions)
        if (not center or center['level'] < 1 or baseline['type'] not in ('collab','bloom','end_main')
                or not any(a['type']=='baton_pass' or (a['type']=='bloom' and a['zone']=='Center') for a in actions)):
            return baseline, reason
        _, threatened = self.reply_cost(view,side,enemy,zones)
        if not threatened:
            return baseline, reason
        collabs = [a['zone'] for a in actions if a['type']=='collab']
        def score(stage, bonuses, cost=0, protect=None):
            stage = dict(stage)
            projected = dict(view, players={**view['players'], pid:dict(side,zones=stage)},
                             effect_state={**view['effect_state'], 'bonus_by_zone':dict(bonuses)})
            choices = [z for z in collabs if z!=protect and stage[z] and not stage[z]['rested']]
            if choices and not stage['Collab']:
                choice,_,_ = self.rank_fronts(projected, choices, choices[0])
                stage['Collab'],stage[choice] = stage[choice],None
                buffs = projected['effect_state']['bonus_by_zone']
                buffs['Collab'] = buffs.pop(choice,0)
                if stage['Collab']['card_number'] in self.dance_members:
                    buffs['Center'] = buffs.get('Center',0)+20
            remaining = {}
            (win, life, damage),_ = self.plan(projected, remaining_hp=remaining)
            if win:
                return (True, 0)
            surviving = dict(enemy['zones'])
            for zone,hp in remaining.items():
                if hp==0:
                    surviving[zone] = None
            if surviving['Center']:
                replies = [surviving]
            else:
                # Reset readies Back members before the previous Collab returns resting.
                replies = [dict(surviving, Center=c, **{z:None}) for z,c in surviving.items()
                           if z.startswith('Back') and c]
            exposure = max((self.reply_cost(view,side,dict(enemy,zones=r),stage)[0]
                            for r in replies), default=0)
            sustained = sum(self.readiness(c) for c in stage.values() if c)
            return (win, 160*life + damage + 0.35*sustained - exposure - 8*cost)
        bonuses = view['effect_state']['bonus_by_zone']
        best = score(zones,bonuses)
        move = None
        hand = {c['card_id']:c for c in side['hand']}
        for a in actions:
            proposed = dict(zones)
            if a['type']=='bloom' and a['zone']=='Center':
                proposed['Center'] = self.bloom(center,hand[a['card_id']])
                rank = score(proposed,bonuses)
                action = a
            elif a['type']=='baton_pass':
                z = a['zone']
                kept, ids = self.pay(center,a)
                proposed['Center'],proposed[z] = zones[z],kept
                buffs = {**bonuses,'Center':bonuses.get(z,0),z:bonuses.get('Center',0)}
                rank = score(proposed,buffs,len(ids),z)
                action = dict(type='baton_pass',zone=z,cheer_ids=ids)
            else:
                continue
            if rank > best:
                best, move = rank, action
        if move:
            if move['type']=='baton_pass':
                remaining = center['hp']-center['damage']
                return move, (f"Center has {remaining} HP left. Pay {len(move['cheer_ids'])} Cheer "
                              f"to move it to {move['zone']} and bring the replacement to Center.")
            new_top = hand[move['card_id']]['card_number']
            if center['card_number'] in self.buzz and new_top not in self.buzz:
                return move, 'Bloom covers Buzz. A Down now costs one Life.'
            return move, 'Bloom at Center keeps attached Cheer for the new Arts.'
        if baseline['type']=='bloom' and baseline['zone']=='Center':
            return self.main_choice(view,[a for a in actions if not (a['type']=='bloom' and a['zone']=='Center')])
        return baseline, reason
