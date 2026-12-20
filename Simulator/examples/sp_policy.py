"""Time Sora's SP using public attacks, exposed attackers and a possible next-turn Buzz pull."""
from itertools import product
from examples.sora_transfer_policy import SoraTransferPolicy


class SPPolicy(SoraTransferPolicy):
    def buzz_reserve(self, view, stage, defending):
        # Forecast one regular Cheer and a single ready Back entering Collab next turn.
        # Opponent replies and hidden Blooms can remove this opportunity.
        pid=view['current_player_id']
        side=view['players'][pid]
        enemy=next(p for k,p in view['players'].items() if k!=pid)
        targets=[c for z,c in defending.items() if z.startswith('Back') and c and c['card_number'] in self.buzz]
        if not targets or enemy['life_count']<2 or not stage['Center']:
            return 0
        center=dict(stage['Center'],rested=False)
        partners=[None]+[dict(c,rested=False) for z,c in stage.items() if z.startswith('Back') and c]
        colors=list(self.colors) if side['cheer_deck_count'] else [None]
        best=0
        for target in targets:
            # A legal non-Buzz cover could remove the two-Life payout before Sora's next turn.
            cover=any(self.printed[n]['cardType']=='Holomem' and self.printed[n].get('level') in (1,2)
                      and n not in self.buzz and self.compatible(dict(card_number=n),target)
                      for n in self.lists[enemy['oshi']])
            successes=0
            for color in colors:
                possible=False
                for partner,recipient in product(partners,('Center','Collab')):
                    if recipient=='Collab' and not partner:
                        continue
                    # Only the named Buzz is scored. Preserve Back names for conditional Arts.
                    zones={**stage,'Center':center,'Collab':partner}
                    if color:
                        member=zones[recipient]
                        zones[recipient]=dict(member,attached=[*member['attached'],dict(card_type='Cheer',card_number=color)])
                    foe=dict(enemy,zones={'Center':target,'Collab':None})
                    later=dict(view,players={pid:dict(side,zones=zones,first_turn=False),enemy['player_id']:foe},
                               effect_state={**view['effect_state'],'bonus_by_zone':{}})
                    if self.plan(later,sp=True)[0][1]>=2:
                        possible=True
                        break
                successes+=possible
            best=max(best,(95 if cover else 150)*successes/len(colors))
        return best

    def sp_line(self, view, zone, spend):
        pid=view['current_player_id']
        side=view['players'][pid]
        enemy=next(p for k,p in view['players'].items() if k!=pid)
        surviving=dict(enemy['zones'])
        if zone:
            surviving['Center'],surviving[zone]=surviving[zone],surviving['Center']
        remaining={}
        (win,life,damage),_=self.plan(view,swap=zone,sp=spend,remaining_hp=remaining)
        removed=0
        for z,hp in remaining.items():
            c=surviving[z]
            if hp<=0:
                removed+=self.readiness(c)
                surviving[z]=None
            else:
                surviving[z]=dict(c,damage=c['hp']-hp)
        if win:
            return (True,0),life
        replies=[surviving] if surviving['Center'] else [
            dict(surviving,Center=c,**{z:None}) for z,c in surviving.items() if z.startswith('Back') and c]
        risk=max((self.reply_cost(view,side,dict(enemy,zones=r),side['zones'])[0] for r in replies),default=0)
        score=160*life+0.45*damage+0.4*removed-risk
        if not spend:
            score+=30
            if risk<1000:
                score+=self.buzz_reserve(view,side['zones'],surviving)
        return (False,score),life

    def choose(self, view, actions):
        pid=view['current_player_id']
        if view['players'][pid]['oshi']!='hSD01-001':
            return super().choose(view,actions)
        if actions[0].get('step')=='swap':
            move=max(actions,key=lambda a:self.sp_line(view,a['zone'],True)[0])
            return move,f"Pull {move['zone']} to Center after comparing the available Arts and AZKi’s reply."
        action,reason=super().choose(view,actions)
        sp=next((a for a in actions if a['type']=='sp_oshi_skill'),None)
        if not sp or action['type'] not in ('end_main','oshi_skill','sp_oshi_skill'):
            return action,reason
        enemy=next(p for k,p in view['players'].items() if k!=pid)
        backs=[z for z,c in enemy['zones'].items() if z.startswith('Back') and c and enemy['zones']['Center']]
        hold,_=self.sp_line(view,None,False)
        best=max(self.sp_line(view,z,True)[0] for z in backs or [None])
        if best>hold:
            return sp,'Use Sora’s SP after comparing the pull with keeping it for a later turn.'
        if action==sp:
            return super().choose(view,[a for a in actions if a!=sp])
        return action,reason
