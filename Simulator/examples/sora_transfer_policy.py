"""Compare Sora's regular Oshi transfers on the acting player's visible stage."""
from examples.limited_policy import LimitedPolicy


class SoraTransferPolicy(LimitedPolicy):
    @staticmethod
    def visible_transfers(stage):
        return [dict(type='effect_choice',step='reattach',source=src,cheer_id=c['card_id'],zone=dst)
                for src,host in stage.items() if host for c in host['attached'] if c.get('card_type')=='Cheer'
                for dst,target in stage.items() if target]

    def best_transfer(self, view, choices, paid):
        side=view['players'][view['current_player_id']]
        stage=side['zones']
        base=self.offense(view,stage)
        hold=next((a for a in choices if a['source']==a['zone']),None) if paid else None
        best,choice=(*base,0),hold
        if base[0]:
            return choice,base
        # Keep one Holo Power unless there is a tangible improvement to the current offense.
        reserve=(side['player_id'] not in view['effect_state']['sp_used_by'] and
                 side['holopower_count']==self.pull_cost)
        cost=0 if paid else 20 if reserve else 10
        seen=set()
        for action in choices:
            src,dst=action['source'],action['zone']
            if src==dst:
                continue
            cheer=next(c for c in stage[src]['attached'] if c.get('card_id')==action['cheer_id'])
            key=(src,dst,cheer['card_number'])
            if key in seen:
                continue
            seen.add(key)
            projected=dict(stage)
            projected[src]=dict(stage[src],attached=[c for c in stage[src]['attached'] if c!=cheer])
            projected[dst]=dict(stage[dst],attached=[*stage[dst]['attached'],cheer])
            win,life,damage=self.offense(view,projected)
            # Compare colour-specific development on both hosts between equivalent immediate attacks.
            development=sum(self.forecast_art(projected[z],side)-self.forecast_art(stage[z],side) for z in (src,dst))
            rank=(win,life,damage-cost,development)
            if rank>best:
                choice,best=action,rank
        return choice,best[:3]

    def choose(self, view, actions):
        if actions[0].get('step')=='reattach':
            move,score=self.best_transfer(view,actions,paid=True)
            if move is None:
                move=actions[0]
            if move['source']==move['zone']:
                return move,'Leave the Cheer attached to preserve the current Arts.'
            return move,f"Move Cheer from {move['source']} to {move['zone']}. "+self.explain(score)
        action,reason=super().choose(view,actions)
        if action['type']!='oshi_skill':
            return action,reason
        side=view['players'][view['current_player_id']]
        if side['oshi']!='hSD01-001':
            return action,reason
        move,score=self.best_transfer(view,self.visible_transfers(side['zones']),paid=False)
        if move:
            return action,'Use Sora’s regular Oshi skill. '+self.explain(score)
        return super().choose(view,[a for a in actions if a['type']!='oshi_skill'])
