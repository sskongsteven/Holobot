"""AZKi die declarations and SP recovery using the acting player's observation."""
from engine.start01_effects import DESTINY, MAP, FUTURE
from examples.sora_transfer_policy import SoraTransferPolicy


class AzkiPolicy(SoraTransferPolicy):
    def destiny_line(self,view,extra,paid):
        pid=view['current_player_id']
        side=view['players'][pid]
        enemy=next(p for k,p in view['players'].items() if k!=pid)
        attack=view['pending_art']
        src,z=attack['source'],attack['target']
        art=side['zones'][src]['arts'][attack['art_index']]
        target=enemy['zones'][z]
        damage=art['damage']+view['effect_state']['bonus_by_zone'].get(src,0)+extra
        if art.get('advantage') in target['color']:
            damage+=art.get('advantageAmount',0)
        remaining=target['hp']-target['damage']
        down=damage>=remaining
        taken=1+int(target['card_number'] in self.buzz) if down else 0
        targets=dict(enemy['zones'])
        targets[z]=None if down else dict(target,damage=target['damage']+damage)
        if taken>=enemy['life_count'] or not any(targets.values()):
            return True,min(taken,enemy['life_count'])
        used={src}
        for event in reversed(view['public_events']):
            if event['type']=='turn_started':
                break
            if event['type']=='attack' and event['player_id']==pid:
                used.add(event['source'])
        stage={zone:dict(c,rested=True) if zone in used and c else c for zone,c in side['zones'].items()}
        projection=dict(view,players={pid:dict(side,zones=stage),enemy['player_id']:dict(enemy,zones=targets,
                        life_count=enemy['life_count']-taken)},
                        effect_state={**view['effect_state'],'oshi_used':paid or view['effect_state']['oshi_used']})
        (win,more,_),_=self.plan(projection)
        return win,taken+more

    def recovery(self,view,zone,paid):
        pid=view['current_player_id']
        side=view['players'][pid]
        archive=[dict(card_type='Cheer',card_number=n) for n in side['archive'] if n in self.colors]
        host=side['zones'][zone]
        new=dict(host,attached=[*host['attached'],*archive])
        stage={**side['zones'],zone:new}
        projected=dict(view,players={**view['players'],pid:dict(side,zones=stage,
                       holopower_count=side['holopower_count']-(0 if paid else self.sp_cost))})
        now=self.offense(projected,stage)
        access=1 if zone=='Center' else 0.4 if zone=='Collab' else 0.7
        future=access*(self.forecast_art(new,side)-self.forecast_art(host,side))
        return now,future

    def __init__(self,catalog):
        super().__init__(catalog)
        self.sp_cost=next(s['cost'] for s in self.printed['hSD01-002']['skills'] if s['sp'])

    def choose(self,view,actions):
        side=view['players'][view['current_player_id']]
        if side['oshi']!='hSD01-002':
            return super().choose(view,actions)
        step=actions[0].get('step')
        if step=='roll':
            natural=next((a for a in actions if a.get('roll') and 'declare' not in a),None)
            declare=next((a for a in actions if a.get('declare')==1),None)
            if natural and declare:
                eid=view['pending_choice']['effect_id']
                if eid==DESTINY:
                    guaranteed=self.destiny_line(view,100,True)
                    possible=[self.destiny_line(view,extra,False) for extra in (0,50,100)]
                    if guaranteed>=max(possible) and guaranteed>min(possible):
                        return declare,'Declare 1 to secure a Down or finish the match with the remaining Arts.'
                if eid in (DESTINY,MAP,FUTURE):
                    return natural,'Roll naturally and keep the three Holo Power.'
        if step=='green_target':
            return max(actions,key=lambda a:self.recovery(view,a['zone'],True)), 'Recover archived Cheer for a payable Art.'
        action,reason=super().choose(view,actions)
        if action['type']!='sp_oshi_skill':
            return action,reason
        greens=[z for z,c in side['zones'].items() if c and 'Green' in c['color']]
        if greens and any(n in self.colors for n in side['archive']):
            base=self.offense(view,side['zones'])
            now,future=max(self.recovery(view,z,False) for z in greens)
            if not base[0] and (now[:2]>base[:2] or (now[:2]==base[:2] and now[2]-base[2]+0.6*future>=18)):
                return action,'Spend SP to restore Cheer for the current or following attack.'
        return super().choose(view,[a for a in actions if a!=action])
