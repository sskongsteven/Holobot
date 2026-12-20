"""Evaluate each regular Cheer placement with the same Collab ranking used in Main."""
from examples.collab_policy import CollabPolicy
from examples.cheer_policy import CheerPolicy
from examples.demo_start01_match import decide


class CoordinatedPolicy(CollabPolicy):
    def project(self, view, recipient):
        pid = view['current_player_id']
        side = view['players'][pid]
        zones = dict(side['zones'])
        member = zones[recipient]
        cheer = dict(card_type='Cheer', card_number=view['pending_cheer']['card_number'])
        zones[recipient] = dict(member, attached=[*member['attached'], cheer])
        projected_side = dict(side, zones=zones)
        projected_view = dict(view, players={**view['players'], pid:projected_side})
        if not zones.get('Collab'):
            choices = [dict(type='collab',zone=z) for z,c in zones.items()
                       if z.startswith('Back') and c and not c['rested']]
            if choices:
                preferred = decide(projected_view,choices,self.scores.__getitem__)['zone']
                zone,score,_ = self.rank_fronts(projected_view,[c['zone'] for c in choices],preferred)
                return zone,score
        # An occupied Collab keeps its existing bonuses and cannot trigger its entry effect again.
        current = 'Collab' if zones.get('Collab') else None
        _,score,_ = self.rank_fronts(projected_view,[current],current,entering=False)
        return None,score

    def choose(self, view, actions):
        if actions[0]['type']!='attach_cheer':
            return super().choose(view,actions)
        plans = {a['zone']:self.project(view,a['zone']) for a in actions}
        best = max(score for _,score in plans.values())
        tied = [a for a in actions if plans[a['zone']][1]==best]
        # Retain the established Cheer and future-Art preferences between equally valued fronts.
        action,reason = CheerPolicy.choose(self,view,tied)
        predicted,_ = plans[action['zone']]
        if predicted:
            color=self.colors[view['pending_cheer']['card_number']]
            reason=f"{color} Cheer → {action['zone']} · projected Collab from {predicted}."
        return action,reason
