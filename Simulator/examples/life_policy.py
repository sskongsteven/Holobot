"""Choose Arts and Tokino Sora's SP from the acting seat's observation."""
from collections import Counter
from engine.start01_effects import AZKI, DESTINY, SYMPATHY
from examples.cheer_policy import art_options
from examples.coordinated_policy import CoordinatedPolicy

FRONT = ('Center', 'Collab')


class LifePolicy(CoordinatedPolicy):
    def __init__(self, catalog):
        super().__init__(catalog)
        self.buzz = {n for n in catalog.card_ids if catalog.definition(n)['is_buzz']}
        self.declare_cost = next(a['cost'] for a in catalog.raw_card('hSD01-002')['skills'] if not a['sp'])

    def plan(self, view, *, swap=None, sp=False, legal=None, preferred=None, remaining_hp=None):
        """Return the best guaranteed outcome (win, Life pressure, useful damage) and first attack."""
        pid = view['current_player_id']
        side = view['players'][pid]
        enemy = next(p for k,p in view['players'].items() if k!=pid)
        targets = dict(enemy['zones'])
        if swap:
            targets['Center'], targets[swap] = targets[swap], targets['Center']
        targets = {z:c for z,c in targets.items() if z in FRONT and c}
        if side['first_turn'] and pid==view['first_player_id']:
            if remaining_hp is not None:
                remaining_hp.update({z:c['hp']-c['damage'] for z,c in targets.items()})
            return (False,0,0), None
        zones = side['zones']
        effects = view['effect_state']
        can_declare = side['oshi']=='hSD01-002' and not effects['oshi_used'] and side['holopower_count']>=self.declare_cost
        has_azki = any(c and AZKI in c['name'] for c in zones.values())
        attacks = [] if legal is None else [a for a in legal if a['type']=='attack']
        if legal is None:
            for src in FRONT:
                member=zones[src]
                if not member or member['rested']:
                    continue
                colors=Counter(self.colors[a['card_number']] for a in member['attached'] if a.get('card_type')=='Cheer')
                for gap,_,index in art_options(member,colors):
                    if not gap:
                        attacks.extend(dict(type='attack',source=src,art_index=index-1,target=z) for z in targets)
        if preferred in attacks:
            attacks = [preferred] + [a for a in attacks if a!=preferred]
        hit_points = {z:c['hp']-c['damage'] for z,c in targets.items()}
        reward = {z:1+int(c['card_number'] in self.buzz) for z,c in targets.items()}
        stage_count=sum(bool(c) for c in enemy['zones'].values())
        strikes=[]
        for action in attacks:
            src=action['source']
            card=zones[src]
            art=card['arts'][action['art_index']]
            target=targets[action['target']]
            damage=art['damage']+effects['bonus_by_zone'].get(src,0)
            if art.get('advantage') in target['color']:
                damage+=art.get('advantageAmount',0)
            if sp and src=='Center' and 'White' in card['color']:
                damage+=50
            if SYMPATHY in art['effect_ids'] and has_azki:
                damage+=50
            strikes.append((action,damage,DESTINY in art['effect_ids']))

        def explore(choices, hp, lost, damage, declare):
            down=sum(v==0 for v in hp.values())
            win=lost>=enemy['life_count'] or down==stage_count
            score=(win,min(lost,enemy['life_count']),damage)
            best=score
            final_hp=hp
            first=None
            if not win:
                for action,power,destiny in choices:
                    z=action['target']
                    if hp[z]<=0:
                        continue
                    use_declare=destiny and declare
                    hit=min(hp[z],power+(100 if use_declare else 0))
                    after={**hp,z:hp[z]-hit}
                    remaining=[s for s in choices if s[0]['source']!=action['source']]
                    result,_,after_sequence=explore(remaining,after,lost+(reward[z] if after[z]==0 else 0),
                                     damage+hit,declare and not use_declare)
                    if result>best:
                        best,first,final_hp=result,action,after_sequence
            return best,first,final_hp
        score,first,final_hp=explore(strikes,hit_points,0,0,can_declare)
        if remaining_hp is not None:
            remaining_hp.update(final_hp)
        return score,first

    def choose(self, view, actions):
        baseline,reason=super().choose(view,actions)
        kind=baseline['type']
        if kind=='attack':
            score,attack=self.plan(view,legal=actions,preferred=baseline)
            if attack is not None:
                return attack,self.explain(score)
        side=view['players'][view['current_player_id']]
        if side['oshi']!='hSD01-001':
            return baseline,reason
        if baseline.get('step')=='swap':
            choice=max(actions,key=lambda a:self.plan(view,swap=a['zone'],sp=True)[0])
            score,_=self.plan(view,swap=choice['zone'],sp=True)
            return choice,f"Sora calls {choice['zone']} to Center. "+self.explain(score)
        if kind=='sp_oshi_skill':
            # Delay the once-per-game spend unless it improves winning or Life taken this turn.
            enemy=next(p for k,p in view['players'].items() if k!=view['current_player_id'])
            backs=[z for z,c in enemy['zones'].items() if z.startswith('Back') and c and enemy['zones']['Center']]
            best=max(self.plan(view,swap=z,sp=True)[0] for z in (backs or [None]))
            normal,_=self.plan(view)
            if not normal[0] and best[:2]>normal[:2]:
                return baseline,'Sora uses SP. '+self.explain(best)
            return super().choose(view,[a for a in actions if a['type']!='sp_oshi_skill'])
        return baseline,reason

    @staticmethod
    def explain(score):
        if score[0]:
            return 'The projected attack sequence can finish the match this turn.'
        return f'Projected attack sequence takes {score[1]} Life this turn.'
