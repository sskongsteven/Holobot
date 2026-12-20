"""Choose a Limited Support from the acting player's observation and registered deck list."""
from collections import Counter
from math import comb
from itertools import combinations

from engine.start01_effects import ALIASES, AZKI, SORA
from examples.bloom_policy import BloomPolicy

NODOKA, MANAGER, GREAT_PC, FIRST_GRAVITY = ('hSD01-016','hSD01-017','hSD01-019','hSD01-021')


def hit_chance(total, copies, draws):
    draws = min(draws,total)
    if not draws or not copies:
        return 0.0
    return 1 - comb(total-copies,draws)/comb(total,draws)


class LimitedPolicy(BloomPolicy):
    def __init__(self, catalog):
        super().__init__(catalog)
        self.lists = {oshi:Counter(cards) for oshi,cards in catalog.registered_main_lists.items()}
        self.gravity = {n for n,r in self.printed.items() if r['cardType']=='Holomem'
                        and (SORA in r['name'] or AZKI in r['name'] or ALIASES in r['effect_ids'])}

    def options(self, side, actions):
        owned = {c['card_id']:c['card_number'] for c in side['hand']}
        return [(a,owned[a['card_id']]) for a in actions if a['type']=='play_support'
                and self.printed[owned[a['card_id']]].get('limited')]

    def unknown(self, side):
        seen = Counter(c['card_number'] for c in side['hand'])
        seen.update(side['archive'])
        for host in side['zones'].values():
            if host:
                seen.update([host['card_number'],*host['stack']])
                seen.update(c['card_number'] for c in host['attached'] if 'card_number' in c)
        return self.lists[side['oshi']]-seen

    def card_values(self, view, side, base):
        """Estimate a new copy's value for the visible board, in common heuristic units."""
        stage = side['zones']
        occupied = sum(bool(c) for c in stage.values())
        values = {}
        for n in self.lists[side['oshi']]:
            raw = self.printed[n]
            level = raw.get('level')
            if level is None:
                values[n] = 10 if raw.get('limited') else 13
            elif level<=0:
                values[n] = (40 if occupied<=2 else 18 if occupied<6 else 3)
                if level<0:
                    values[n] *= 0.7
            else:
                ranks = []
                card = dict(card_id=-1,card_number=n)
                for z,host in stage.items():
                    if host and self.compatible(card,host):
                        now = not (side['first_turn'] or host['entered_this_turn'] or host['bloomed_this_turn'])
                        win,life,development = self.rank_host(view,card,z,host,now,base)
                        ranks.append(12 + 220*win + 65*life + 0.7*development)
                values[n] = max([5,*ranks])
        return values

    @staticmethod
    def draw_value(pool, draws, values, kept, eligible=None):
        total = sum(pool.values())
        draws = min(total,draws)
        if not total:
            return 0
        result = 0
        for n,count in pool.items():
            if eligible is not None and n not in eligible:
                continue
            any_copy = hit_chance(total,count,draws)
            expected = draws*count/total
            first = 0.30 if kept[n] else 1
            result += values[n]*(first*any_copy+0.25*(expected-any_copy))
        return result

    def pair_bonus(self, pool, draws, kept, side):
        # When building a thin stage, a compatible Debut/1st pair is worth more than two singles.
        if sum(bool(c) for c in side['zones'].values())>2 or any(
                self.printed[n].get('level') in (0,1) for n in kept):
            return 0
        total=sum(pool.values())
        draws=min(total,draws)
        if draws<2:
            return 0
        def family(name,level):
            return {n for n in pool if self.printed[n].get('level')==level and
                    (name in self.printed[n]['name'] or ALIASES in self.printed[n]['effect_ids'])}
        def all_present(groups):
            # Inclusion-exclusion counts overlapping SorAZ names only once.
            result=1.0
            for size in range(1,len(groups)+1):
                for subset in combinations(groups,size):
                    excluded=sum(pool[n] for n in set.union(*subset))
                    result+=(-1)**size*comb(total-excluded,draws)/comb(total,draws)
            return result
        sora=(family(SORA,0),family(SORA,1))
        azki=(family(AZKI,0),family(AZKI,1))
        return 65*(all_present(sora)+all_present(azki)-all_present(sora+azki))

    def great_value(self, view, side, action, pool, kept, original):
        pid = view['current_player_id']
        z = action['source']
        stage = dict(side['zones'])
        host = stage[z]
        stage[z] = dict(host,attached=[c for c in host['attached'] if c.get('card_id')!=action['cheer_id']])
        after_side = dict(side,zones=stage)
        projected = dict(view,players={**view['players'],pid:after_side})
        after = self.offense(projected,stage)
        values = self.card_values(projected,after_side,after)
        eligible = [n for n in pool if self.printed[n].get('level') in (1,2) and n not in self.buzz]
        # Chance at least one of the best k copies is in Deck, allowing for hidden Holo Power.
        total = sum(pool.values())
        rewards = sorted(((values[n]*(0.30 if kept[n] else 1),pool[n]) for n in eligible),reverse=True)
        expected = seen = chance = 0
        for value,count in rewards:
            seen += count
            new_chance = hit_chance(total,seen,side['deck_count'])
            expected += value*(new_chance-chance)
            chance = new_chance
        payment = (original[1]-after[1])*65 + (original[2]-after[2])*0.7
        payment += max(0,self.forecast_art(host,side)-self.forecast_art(stage[z],side))*0.4
        return expected-payment-8-(65*chance if side['deck_count']==1 else 0)

    def decide_support(self, view, options):
        side = view['players'][view['current_player_id']]
        pool = self.unknown(side)
        hand = Counter(c['card_number'] for c in side['hand'])
        base = self.offense(view,side['zones'])
        values = self.card_values(view,side,base)
        deck = side['deck_count']
        best,move = 10,None  # Keep a Limited for a later turn if it has little immediate utility.
        cache = set()
        for action,number in options:
            kept = hand-Counter([number])
            payment = None
            if number==GREAT_PC:
                host = side['zones'][action['source']]
                color = next(c['card_number'] for c in host['attached'] if c.get('card_id')==action['cheer_id'])
                payment = (action['source'],color)
            key = number,payment
            if key in cache:
                continue
            if number==GREAT_PC:
                score = self.great_value(view,side,action,pool,kept,base)
            elif number==MANAGER:
                available = deck + sum(kept.values())
                draws = min(5,available)
                # The shuffled cards leave hand before drawing; charge the useful options being returned.
                retain = sum(values[n]*(1+0.3*(count-1)) for n,count in kept.items())
                empty_hand = dict(side,hand=[])
                fresh = dict(view,players={**view['players'],side['player_id']:empty_hand})
                fresh_values = self.card_values(fresh,empty_hand,base)
                score = self.draw_value(pool+kept,draws,fresh_values,Counter())-retain
                score += self.pair_bonus(pool+kept,draws,Counter(),side)
                if draws==available:
                    score -= 65
            elif number==NODOKA:
                score = self.draw_value(pool,min(deck,3),values,kept)
                score += self.pair_bonus(pool,min(deck,3),kept,side)
                if deck<=3:
                    score -= 65
            elif number==FIRST_GRAVITY:
                score = self.draw_value(pool,min(deck,4),values,kept,self.gravity)
                score += self.pair_bonus(pool,min(deck,4),kept,side)
                # Looking only removes eligible cards actually taken; the rest go to the bottom.
                if deck<=4:
                    eligible_count=sum(pool[n] for n in self.gravity)
                    total=sum(pool.values())
                    if total>=deck and deck:
                        score -= 65*comb(eligible_count,deck)/comb(total,deck)
            cache.add(key)
            if score>best:
                best,move = score,action
        return move

    def choose(self, view, actions):
        if not any(a['type']=='end_main' for a in actions):
            return super().choose(view,actions)
        side = view['players'][view['current_player_id']]
        limited = self.options(side,actions)
        if not limited:
            return super().choose(view,actions)
        score,collab = self.offense(view,side['zones'],return_collab=True)
        if score[0]:
            finish = next((a for a in actions if a['type']=='collab' and a['zone']==collab),None)
            if finish is None:
                finish = next(a for a in actions if a['type']=='end_main')
            return finish,'The visible attack sequence can finish the match.'
        baseline,reason = super().choose(view,actions)
        if baseline['type'] in ('bloom','deploy','baton_pass'):
            return baseline,reason
        reserved = [a for a,_ in limited]
        if baseline['type']=='play_support' and baseline not in reserved:
            return baseline,reason
        move = self.decide_support(view,limited)
        if move:
            number = next(n for a,n in limited if a==move)
            return move,{NODOKA:'Draw three while keeping the current hand.',
                         MANAGER:'Refresh the hand with Manager.',
                         FIRST_GRAVITY:'Look for stage and Bloom options with First Gravity.',
                         GREAT_PC:'Pay Cheer to search for a specific Bloom.'}[number]
        return super().choose(view,[a for a in actions if a not in reserved])
