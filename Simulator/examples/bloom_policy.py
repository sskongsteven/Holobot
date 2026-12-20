"""Rank a Bloom and its host from the searching player's visible information."""
from collections import Counter
from engine.start01_effects import ALIASES, AZKI, SORA
from examples.cheer_policy import art_options, payable_damage
from examples.defensive_policy import DefensivePolicy


class BloomPolicy(DefensivePolicy):
    def compatible(self, card, host):
        raw = self.printed[card['card_number']]
        names = set(raw['name'])
        if ALIASES in raw['effect_ids']:
            names.update((SORA, AZKI))
        return (host['level'] >= 0 and 0 <= raw['level']-host['level'] <= 1
                and host['damage'] < raw['hp'] and bool(names.intersection(host['name'])))

    def forecast_art(self, member, side):
        counts = self.cheers(member)
        if not side['cheer_deck_count']:
            return payable_damage(art_options(member, counts))
        # Both Start01 lists contain White and Green. Compare both without consulting deck order.
        colors = sorted(set(self.colors.values()))
        return sum(payable_damage(art_options(member, counts+Counter([c]))) for c in colors)/len(colors)

    def offense(self, view, zones, *, return_collab=False):
        pid = view['current_player_id']
        side = view['players'][pid]
        possible = [None]
        if not view['collab_used'] and not zones['Collab']:
            retired = self.retired_zone(view)
            possible += [z for z,c in zones.items() if z.startswith('Back') and z!=retired and c and not c['rested']]
        best = (False,0,0)
        best_zone = None
        for z in possible:
            stage = dict(zones)
            bonus = dict(view['effect_state']['bonus_by_zone'])
            if z:
                stage['Collab'], stage[z] = stage[z], None
                bonus['Collab'] = bonus.pop(z,0)
                if stage['Collab']['card_number'] in self.dance_members:
                    bonus['Center'] = bonus.get('Center',0)+20
            projection = dict(view,players={**view['players'],pid:dict(side,zones=stage)},
                              effect_state={**view['effect_state'],'bonus_by_zone':bonus})
            result,_ = self.plan(projection)
            if result>best:
                best,best_zone=result,z
        return (best,best_zone) if return_collab else best

    def rank_host(self, view, card, zone, host, now, base):
        side = view['players'][view['current_player_id']]
        top = self.bloom(host,card)
        outcome = self.offense(view,{**side['zones'],zone:top}) if now else base
        # Current Collab will return resting next turn. A reserve competes for one Collab slot.
        access = 1 if zone=='Center' else 0.3 if zone=='Collab' else 0.75
        future_top = self.forecast_art(top,side)
        future_host = self.forecast_art(host,side)
        if now and top['level']==1:
            # Playing a 1st now can unlock a held 2nd at the next Bloom window.
            seconds = {c['card_number']:c for c in side['hand'] if self.printed[c['card_number']].get('level')==2}
            for second in seconds.values():
                if self.compatible(second,top):
                    future_top = max(future_top,self.forecast_art(self.bloom(top,second),side))
                if self.compatible(second,host):
                    future_host = max(future_host,self.forecast_art(self.bloom(host,second),side))
        future = access*(future_top-future_host)
        remaining = top['hp']-top['damage']
        durability = (min(150,remaining)-min(150,host['hp']-host['damage']))/4
        # A vulnerable Buzz exposes a second Life. Preserve the option to avoid the Bloom.
        liability = int(top['card_number'] in self.buzz)-int(host['card_number'] in self.buzz)
        risk = liability * (35 if remaining<=100 else 12)
        development = future + durability - risk
        if not now:
            development *= 0.65
        value = outcome[2]-base[2] + development
        return (int(outcome[0])-int(base[0]), outcome[1]-base[1], value)

    def search(self, view, actions):
        side = view['players'][view['current_player_id']]
        base = self.offense(view,side['zones'])
        held = {c['card_number'] for c in side['hand']}
        ranked = {}
        def rank(card):
            n = card.get('card_number')
            if not n:
                return (-2, -2, -2, -2)
            if n in ranked:
                return ranked[n]
            values = []
            for z,host in side['zones'].items():
                if not host:
                    continue
                now = not (side['first_turn'] or host['entered_this_turn'] or host['bloomed_this_turn'])
                if self.compatible(card,host):
                    values.append(self.rank_host(view,card,z,host,now,base))
                # A known 1st in hand can be the bridge to this 2nd next turn.
                if self.printed[n]['level']==2 and now:
                    for mid in side['hand']:
                        raw = self.printed[mid['card_number']]
                        if raw.get('level')!=1 or not self.compatible(mid,host):
                            continue
                        bridge = self.bloom(host,mid)
                        if self.compatible(card,bridge):
                            values.append(self.rank_host(view,card,z,bridge,False,base))
            if self.printed[n]['level']==1 and sum(bool(c) for c in side['zones'].values())<6:
                for early in side['hand']:
                    raw = self.printed[early['card_number']]
                    if raw.get('level')==0:
                        member = dict(early,**{k:raw[k] for k in ('level','hp','name','color')},
                                      damage=0,attached=[],stack=[],arts={i:a for i,a in enumerate(raw['arts'])})
                        if self.compatible(card,member):
                            values.append(self.rank_host(view,card,'Back',member,False,base))
            # A spare copy has less marginal value when the same play is already in hand.
            win,life,value = max(values,default=(0,0,-100))
            ranked[n] = (win if n not in held else 0,life if n not in held else 0,
                         value if n not in held else min(0,value)-5, self.scores[n])
            return ranked[n]
        move = max(actions,key=rank)
        return move,'Searched for a Bloom using host timing, attached Cheer and available Arts.' if move.get('card_number') else ''

    def pay_for_search(self, view, actions, baseline):
        side = view['players'][view['current_player_id']]
        stage = side['zones']
        options = [a for a in actions if a['type']=='play_support' and a['card_id']==baseline['card_id']]
        best = None
        move = None
        for a in options:
            z = a['source']
            host = stage[z]
            kept = dict(host,attached=[c for c in host['attached'] if c.get('card_id')!=a['cheer_id']])
            projected = {**stage,z:kept}
            future_loss = self.forecast_art(host,side)-self.forecast_art(kept,side)
            score = (*self.offense(view,projected), -future_loss)
            if best is None or score>best:
                best,move=score,a
        if not best[0] and self.offense(view,stage)[0]:
            others = [a for a in actions if not (a['type']=='play_support' and 'cheer_id' in a)]
            if others:
                return super().main_choice(view,others)
        return move,''

    def ordinary_main(self, view, actions):
        move,reason = super().main_choice(view,actions)
        if move['type']=='play_support' and 'cheer_id' in move:
            return self.pay_for_search(view,actions,move)
        return move,reason

    def main_choice(self, view, actions):
        baseline,reason = self.ordinary_main(view,actions)
        if baseline['type']!='bloom':
            return baseline,reason
        side = view['players'][view['current_player_id']]
        hand = {c['card_id']:c for c in side['hand']}
        base = self.offense(view,side['zones'])
        best = (0,0,0)
        move = None
        seen = set()
        for a in actions:
            if a['type']!='bloom':
                continue
            card,z = hand[a['card_id']],a['zone']
            key = card['card_number'],z
            if key in seen:
                continue
            seen.add(key)
            score = self.rank_host(view,card,z,side['zones'][z],True,base)
            if score>best:
                best,move=score,a
        if move:
            return move, f"Bloom at {move['zone']} for the current attack or the next turn’s Cheer."
        others = [a for a in actions if a['type']!='bloom']
        return self.ordinary_main(view,others) if others else (baseline,reason)

    def choose(self, view, actions):
        if actions[0].get('step')=='search':
            return self.search(view,actions)
        return super().choose(view,actions)
