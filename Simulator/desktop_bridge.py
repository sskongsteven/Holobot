"""Private local stdio session used by the Unity table. No network or server setup."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))  # also needed with the isolated Windows interpreter
from examples.cheer_policy import CheerPolicy
from examples.collab_policy import CollabPolicy
from examples.coordinated_policy import CoordinatedPolicy
from examples.life_policy import LifePolicy
from examples.defensive_policy import DefensivePolicy
from examples.bloom_policy import BloomPolicy
from examples.limited_policy import LimitedPolicy
from examples.sora_transfer_policy import SoraTransferPolicy
from examples.sp_policy import SPPolicy
from examples.azki_policy import AzkiPolicy
from examples.ppo_policy import PPOPolicy
from examples.ppo_v2_policy import PPOV2Policy
from examples.demo_start01_setup import make_game

DECK_NAMES = {'A': 'Sora', 'B': 'AZKi'}
LABELS = {
    'end_main': 'Finish Main', 'end_performance': 'Finish Performance',
    'finish_back': 'Finish placing Back holomem', 'choose_first': 'Go first',
    'choose_center': 'Set Center', 'place_back': 'Set', 'deploy': 'Deploy',
    'bloom': 'Bloom', 'promote_center': 'Promote to Center', 'collab': 'Collab',
    'attach_life': 'Attach Life Cheer', 'attach_cheer': 'Attach Cheer',
    'play_support': 'Play', 'oshi_skill': 'Use Oshi skill', 'sp_oshi_skill': 'Use SP Oshi skill',
    'baton_pass': 'Baton Pass', 'roll': 'Roll the die', 'green_target': 'Choose green holomem',
    'search': 'Search', 'look_power': 'Take from Holo Power', 'replace_power': 'Put in Holo Power',
    'recover_cheer': 'Recover Cheer', 'green_cheer': 'Recover Cheer', 'paint': 'Recover Cheer',
    'send_top': 'Send Cheer', 'reattach': 'Move Cheer', 'swap': 'Swap opposing Center',
    'move_back': 'Move to Back', 'look_and_order': 'Inspect cards and choose their order',
    'choose_penalty': 'Choose cards to return', 'attack': 'Attack',
}
def words(value):
    return str(value or '').replace('_', ' ').strip().capitalize()

def side_view(side):
    slots = []
    for zone, c in side['zones'].items():
        item = dict(zone=zone)
        if c:
            item.update(number=c.get('card_number',''), hidden=c.get('face_down',False),
                        rested=c.get('rested',False), hp=c.get('hp',0), damage=c.get('damage',0),
                        attachments=[a.get('card_number','') for a in c.get('attached',[])])
        slots.append(item)
    return dict(oshi=side['oshi'], hand=[c['card_number'] for c in side['hand'] or []],
                count=side['hand_count'], deck=side['deck_count'], cheer=side['cheer_deck_count'],
                life=side['life_count'], power=side['holopower_count'], archive=side['archive'], slots=slots)

def event_line(e, names):
    kind=e['type']
    who=DECK_NAMES.get(e.get('player_id'),'')
    number=e.get('card_number') or e.get('attacker') or ''
    card=names.get(number,number)
    zone=e.get('zone') or e.get('target') or ''
    if zone.startswith('Back'):
        zone='Back'
    if kind=='attack':
        return f"{who} attacked {zone} with {card} for {e['damage']} damage."
    if kind=='first_player_selected':
        first=DECK_NAMES[e['first_player_id']]
        return f'{first} will play first.'
    if kind=='voluntary_mulligan_decision':
        return who+(' redrew the opening hand.' if e['redraw'] else ' kept the opening hand.')
    if kind=='center_decision':
        return f'{who} set a face-down Center.' if e['placed'] else f'{who} left Center empty.'
    if kind=='back_placement':
        return f'{who} placed a face-down Back holomem.'
    if kind in ('effect_draw','hand_step_draw'):
        return f"{who} drew {e['count']}."
    if kind=='die_roll':
        return f"{who} rolled {e['rolled']} (result {e['result']})."
    if kind in ('oshi_skill_used','effect_started'):
        num,_,ability=e['effect_id'].partition('.')
        return f"{who} activated {names.get(num,num)} ({ability.replace('_',' ')})."
    if kind=='game_over':
        return e['reason']
    details=' · '.join(t for t in (card,zone) if t)
    return ' '.join(filter(None,(who,words(kind),details)))

class Match:
    def __init__(self, seed, names, paced=False, human='A', policy='cheer'):
        if human not in DECK_NAMES:
            raise ValueError('Choose Sora (A) or AZKi (B).')
        self.human=human
        self.bot='B' if human=='A' else 'A' 
        self.paced=paced
        self.bot_message=""
        self.board_events = []
        self.names=names
        self.seed=seed
        self.game,catalog=make_game(seed, rules_mode='start01')
        policies={'cheer': CheerPolicy, 'collab': CollabPolicy, 'coordinated': CoordinatedPolicy, 'life': LifePolicy, 'defense': DefensivePolicy, 'bloom': BloomPolicy, 'limited': LimitedPolicy, 'transfer': SoraTransferPolicy, 'sp': SPPolicy, 'azki': AzkiPolicy, 'ppo': PPOPolicy, 'ppo_v2': PPOV2Policy}
        if policy not in policies:
            raise ValueError('Unknown bot policy')
        self.policy=policies[policy](catalog)
        self.scores=self.policy.scores
        self.bot_reasons={}
        self.version=0
        self.draft=None
        self.bot_steps=0
        self.game.start()
        self.advance()

    def apply_table_action(self, pid, action):
        start = len(self.game.public_events)
        self.game.apply_action(pid, action)
        if not self.paced:
            return
        for event in self.game.public_events[start:]:
            kind = event['type']
            if kind not in ('attack', 'life_attached', 'cheer_attached', 'effect_cheer'):
                continue
            actor = 'own/' if event['player_id'] == self.human else 'opponent/'
            if kind == 'attack':
                defender = 'own/' if event['target_player'] == self.human else 'opponent/'
                self.board_events.append(dict(kind='attack', source=actor + event['source'],
                    target=defender + event['target'], damage=event['damage'], art=event['art_index'] + 1))
            else:
                origin = 'Life' if kind == 'life_attached' else 'Cheer'
                if kind == 'effect_cheer':
                    step = action.get('step')
                    if step == 'reattach':
                        origin = action['source']
                    elif step in ('green_cheer', 'paint', 'recover_cheer'):
                        origin = 'Archive'
                self.board_events.append(dict(kind='cheer', source=actor + origin,
                    target=actor + event['zone'], number=event['card_number']))

    def apply_bot_choice(self, options):
        action, reason = self.policy.choose(self.game.observation_for(self.bot), options)
        start = len(self.game.public_events)
        self.apply_table_action(self.bot, action)
        self.bot_steps += 1
        if reason:
            # Attach the public rationale to this exact event, including in an unpaced match.
            trigger = {'attach_cheer':('cheer_attached',), 'collab':('collab',),
                       'attack':('attack','effect_started'), 'sp_oshi_skill':('oshi_skill_used',),
                       'oshi_skill':('oshi_skill_used',), 'reattach':('effect_cheer',), 'play_support':('effect_started',), 'search':('revealed_to_hand',), 'bloom':('member_bloomed',), 'baton_pass':('baton_pass',), 'roll':('die_roll',), 'swap':('oshi_swap',)}.get(action.get('step',action['type']), ())
            for i in range(start, len(self.game.public_events)):
                if self.game.public_events[i]['type'] in trigger:
                    self.bot_reasons[i] = reason
                    break

    def public_lines(self, events, start=0):
        lines = []
        for i in range(start, len(events)):
            if events[i]['type'] != 'effect_resolved':
                lines.append(event_line(events[i], self.names))
                if i in self.bot_reasons:
                    lines.append(self.bot_reasons[i])
        return lines

    def advance(self):
        while not self.game.game_over:
            pid=self.game.current_player_id
            options=self.game.legal_actions(pid)
            if pid==self.bot:
                if self.paced:
                    break
                self.apply_bot_choice(options)
                continue
            elif len(options)==1 and options[0]['type'] in ('draw_step','reset_step','reveal_cheer','end_turn'):
                action=options[0]
            elif options[0]['type']=='choose_penalty' and options[0]['count']==0:
                action=dict(type='choose_penalty',ordered_card_ids=[])
            else:
                break
            self.apply_table_action(pid,action)

    def tick(self, version):
        if version != self.version or self.game.game_over or self.game.current_player_id != self.bot:
            raise ValueError('Stale bot step')
        start=len(self.game.public_events)
        options=self.game.legal_actions(self.bot)
        self.board_events = []
        self.apply_bot_choice(options)
        # Only describe public events. Private card numbers and private selections stay in Python.
        lines=self.public_lines(self.game.public_events, start)
        self.bot_message='  •  '.join(lines) or f'{DECK_NAMES[self.bot]} is resolving a choice.'
        self.advance()
        self.version+=1
        return self.snapshot()

    def zone_label(self, zone, owner):
        if not zone.startswith('Back'):
            return zone
        zones=self.view['players'][owner]['zones']
        occupied=[k for k,c in zones.items() if k.startswith('Back') and c]
        if zone not in occupied:
            return 'Back'
        number=zones[zone].get('card_number')
        name=self.names.get(number,'Face-down holomem')
        return f'{name} (Back, {zone[4:]} from left)'

    def prepare(self):
        self.view=self.game.observation_for(self.human)
        side=self.view['players'][self.human]
        self.hand_keys = {c['card_id']: f'hand/{i}' for i, c in enumerate(side['hand'])}
        self.ids={c['card_id']:c['card_number'] for c in side['hand']}
        for c in side['zones'].values():
            if c:
                self.ids.update({a['card_id']:a['card_number'] for a in c.get('attached',[]) if a.get('card_id') is not None})
        self.legal=self.game.legal_actions(self.human)
        self.commands=[]
        self.buttons=[]

    def table_cards(self, action):
        # Keys describe locations in the human observation for this decision only.
        kind = action.get('step', action['type'])
        zone = action.get('zone')
        if kind == 'attack':
            return ['own/' + action['source'], 'opponent/' + action['target']]
        if kind == 'reattach':
            return list(dict.fromkeys(['own/' + action['source'], 'own/' + zone]))
        if kind == 'baton_pass':
            return ['own/Center', 'own/' + zone]
        if kind == 'swap':
            return ['opponent/' + zone]
        if kind in ('oshi_skill', 'sp_oshi_skill'):
            return ['own/Oshi']
        if kind == 'move_back':
            return ['own/Collab']
        keys = []
        hand_key = self.hand_keys.get(action.get('card_id'))
        if hand_key:
            keys.append(hand_key)
        if action.get('source'):
            keys.append('own/' + action['source'])
        if zone and self.view['players'][self.human]['zones'].get(zone):
            keys.append('own/' + zone)
        return keys

    def button(self,label,cmd,number='',cards=()):
        option = dict(label=label, number=number, cards=list(cards))
        if cmd[0] == "cancel":
            option["cancelSelection"] = True
        if cmd[0] == 'action' and cmd[1]['type'] == 'sp_oshi_skill':
            option['spSkill'] = True
        if cmd[0] == 'action' and cmd[1]['type'] == 'attack':
            option['art'] = cmd[1]['art_index'] + 1
        if cmd[0] == 'action':
            action=cmd[1]
            if action['type'] in ('end_main','end_performance'):
                option['phaseEnd']=action['type']
            if action.get('step')=='look_and_order':
                option['inspect']=True
        self.buttons.append(option)
        self.commands.append(cmd)

    def label(self,a):
        kind=a.get('step',a['type'])
        number=a.get('card_number') or self.ids.get(a.get('card_id'),'')
        name=self.names.get(number,number)
        if kind=='choose_first':
            return ('Play first' if a['first_player_id']==self.human else f'Let {DECK_NAMES[self.bot]} play first'),''
        if kind=='voluntary_mulligan':
            return ('Redraw opening hand' if a['redraw'] else 'Keep opening hand'),''
        if kind=='choose_center' and not number:
            return 'Leave Center empty',''
        if 'card_id' in a and a['card_id'] is None:
            return 'Skip selection',''
        if kind=='roll':
            return ('Declare '+str(a['declare']) if 'declare' in a else 'Roll the die' if a['roll'] else 'Skip roll'),''
        if kind=='move_back' and not a.get('zone'):
            return 'Stay in Collab',''
        label=LABELS.get(kind,words(kind))
        if number:
            label+=f' {name} ({number})'
        if 'source' in a:
            label+=' · '+self.zone_label(a['source'],self.human)
        if 'cheer_id' in a:
            label+=' · '+self.names.get(self.ids.get(a['cheer_id']),'Cheer')+' #'+str(a['cheer_id'])
        if 'art_index' in a:
            label+=f" Art {a['art_index']+1} → {a['target']}"
        if a.get('zone'):
            label+=' → '+self.zone_label(a['zone'],self.bot if kind=='swap' else self.human)
        return label,number

    def draft_options(self):
        d=self.draft
        a=d['action']
        mode=d['mode']
        def offer_id(cid,verb):
            num=self.ids[cid]
            key = pick_keys.get(cid)
            self.button(f'{verb} {self.names.get(num,num)} ({num}) · #{cid}', ('pick',cid), num,
                        [key] if key else [])
        pick_keys = self.hand_keys if mode == 'choose_penalty' else {}
        if mode in ('take','bottom'):
            looked=[c['card_id'] for c in a['looked']]
            pick_keys = {cid: f'inspected/{i}' for i, cid in enumerate(looked)}
            self.ids.update({c['card_id']:c['card_number'] for c in a['looked']})
            left=[cid for cid in looked if cid not in d['take']+d['bottom']]
            if mode=='take':
                for cid in left:
                    if cid in a['eligible'] and len(d['take'])<a['max_take']:
                        offer_id(cid,'Take')
                self.button('Finish choosing cards for hand',('order',None))
                prompt=f"Choose up to {a['max_take']} for your hand. Selected {len(d['take'])}."
            else:
                for cid in left:
                    offer_id(cid,'Place next')
                self.button('Confirm bottom order' if not left else 'Keep remaining order and confirm',('finish',left))
                prompt='Choose bottom cards in order, nearest the top first.'
        else:
            cost=a['count'] if mode=='choose_penalty' else a['cost']
            ids=a['candidate_card_ids'] if mode=='choose_penalty' else a['candidate_cheer_ids']
            if len(d['take'])==cost:
                self.button('Confirm selection',('finish',[]))
            else:
                for cid in ids:
                    if cid not in d['take']:
                        offer_id(cid,'Select')
            prompt=f"Select {cost} {'hand cards in bottom order' if mode=='choose_penalty' else 'Cheer to archive'}. Selected {len(d['take'])}."
        self.button('Cancel selection',('cancel',None))
        return prompt

    def snapshot(self):
        self.prepare()
        v=self.view
        pending=v.get('pending_choice') or {}
        prompt='Choose your next action.'
        if self.draft:
            prompt=self.draft_options()
        else:
            empty_back=next((z for z,c in v['players'][self.human]['zones'].items() if z.startswith('Back') and not c),None)
            for a in self.legal:
                if (a['type'] in ('place_back','deploy') or a.get('step')=='move_back') and a.get('zone') and a['zone']!=empty_back:
                    continue
                label,number=self.label(a)
                self.button(label,('action',a),number,self.table_cards(a))
            if pending.get('effect_id'):
                prompt=f"{pending['effect_id']} · {words(pending.get('step'))}"
            elif self.legal:
                prompt={'voluntary_mulligan':'Keep this opening hand or redraw it.',
                        'choose_center':'Choose a Debut holomem for Center.',
                        'choose_first':'Choose who takes the first turn.',
                        'finish_back':'Place your starting Back holomem, then finish.',
                        'attach_cheer':'Choose a holomem for the revealed Cheer.',
                        'attach_life':'Choose a holomem for the revealed Life Cheer.'}.get(self.legal[0]['type'],prompt)
        pending_card=(v.get('pending_cheer') or {}).get('card_number') or pending.get('card_number')
        revealed_cheer = ''
        if self.legal and not self.draft:
            decision = self.legal[0].get('step', self.legal[0]['type'])
            if decision in ('attach_cheer', 'attach_life'):
                revealed_cheer = pending_card or ''
            elif decision == 'send_top':
                revealed_cheer = next((e['card_number'] for e in reversed(v['public_events'])
                                       if e['type'] == 'effect_cheer_revealed' and e['player_id'] == self.human), '')
        if pending_card:
            prompt+=' '+self.names.get(pending_card,pending_card)
        inspected=[]
        draft_selected=[]
        if self.draft:
            inspected=[c['card_number'] for c in self.draft['action'].get('looked',[])]
            picked_ids = set(self.draft['take'] + self.draft['bottom'])
            if inspected:
                draft_selected = [f'inspected/{i}' for i, c in enumerate(self.draft['action']['looked'])
                                  if c['card_id'] in picked_ids]
            elif self.draft['mode']=='choose_penalty':
                draft_selected = [key for cid,key in self.hand_keys.items() if cid in picked_ids]
            picked=self.draft['bottom'] if self.draft['mode']=='bottom' else self.draft['take']
            if picked:
                prompt+='  '+', '.join(self.names.get(self.ids[cid],self.ids[cid]) for cid in picked)
        self.drop_actions=[]
        drops=[]
        if not self.draft:
            for action in self.legal:
                if action['type'] not in ('choose_center','place_back','deploy','bloom'):
                    continue
                hand=self.hand_keys.get(action.get('card_id'))
                if hand:
                    drops.append(dict(hand=hand,zone='own/'+action.get('zone','Center')))
                    self.drop_actions.append(action)
        mode=self.draft['mode'] if self.draft else pending.get('step','')
        picker=mode if mode in ('take','bottom','search','look_power','replace_power','paint','green_cheer') and self.legal else ''
        title=self.names.get(pending.get('effect_id','').split('.')[0],'Choose a card')
        ordered=[]
        if picker=='bottom':
            ids=[card['card_id'] for card in self.draft['action']['looked']]
            ordered=[ids.index(cid) for cid in self.draft['bottom']]
        return dict(drops=drops,picker=picker,pickerTitle=title,pickOrder=ordered,humanName=DECK_NAMES[self.human],botName=DECK_NAMES[self.bot],botPending=not v['game_over'] and v['current_player_id']==self.bot,botMessage=self.bot_message,inspected=inspected,draftSelected=draft_selected,version=self.version,seed=self.seed,turn=v['current_turn'],phase=words(v['turn_phase'] or v['phase']),
                    active=DECK_NAMES.get(v['active_player_id'],'Setup'),gameOver=v['game_over'],
                    result={'A':'Sora wins','B':'AZKi wins','Draw':'Draw'}.get(v['winner'],''),
                    reason=v['end_reason'] or '',botSteps=self.bot_steps,prompt=prompt,options=self.buttons,
                    boardEvents=list(self.board_events),revealedCheer=revealed_cheer,
                    human=side_view(v['players'][self.human]),bot=side_view(v['players'][self.bot]),
                    log=self.public_lines(v['public_events'])[-50:])

    def drop(self,version,index):
        if version!=self.version or type(index) is not int or not 0<=index<len(self.drop_actions):
            raise ValueError('This drop is no longer available.')
        self.board_events=[]
        self.apply_table_action(self.human,self.drop_actions[index])
        self.advance()
        self.version+=1
        return self.snapshot()

    def choose(self,version,index):
        if version!=self.version or type(index) is not int or not 0<=index<len(self.commands):
            raise ValueError('This choice is no longer available.')
        self.board_events = []
        command,value=self.commands[index]
        action=None
        if command=='action':
            mode=value.get('step',value['type'])
            if mode in ('look_and_order','choose_penalty','baton_pass'):
                self.draft=dict(action=value,mode='take' if mode=='look_and_order' else mode,take=[],bottom=[])
            else:
                action=value
        elif command=='cancel':
            self.draft=None
        elif command=='order':
            self.draft['mode']='bottom'
        elif command=='pick':
            self.draft['bottom' if self.draft['mode']=='bottom' else 'take'].append(value)
        else:
            d=self.draft
            a=d['action']
            if d['mode']=='bottom':
                action=dict(type='effect_choice',step='look_and_order',take=d['take'],bottom=d['bottom']+value)
            elif d['mode']=='baton_pass':
                action=dict(type='baton_pass',zone=a['zone'],cheer_ids=d['take'])
            else:
                action=dict(type='choose_penalty',ordered_card_ids=d['take'])
        if action is not None:
            self.apply_table_action(self.human,action)
            self.draft=None
            self.advance()
        self.version+=1
        return self.snapshot()

def serve():
    assets=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/'Assets/StreamingAssets/Cards/cards.json'
    names={c['card_id']:c['display_name_en'] for c in json.loads(assets.read_text(encoding='utf8'))['cards']}
    match=None
    for line in sys.stdin:
        try:
            req=json.loads(line.lstrip("\ufeff"))
            if req['cmd']=='start':
                match=Match(int(req['seed']),names,paced=req.get("paced",False),human=req.get("human","A"),policy=req.get("policy","cheer"))
                reply=match.snapshot()
            elif req['cmd']=='tick' and match and match.paced:
                reply=match.tick(req['version'])
            elif req['cmd']=='drop' and match:
                reply=match.drop(req['version'],req['index'])
            elif req['cmd']=='choose' and match:
                reply=match.choose(req['version'],req['index'])
            else:
                raise ValueError('Start a match first.')
        except (ValueError,KeyError,IndexError) as exc:
            reply=dict(error=str(exc))
        print(json.dumps(reply,ensure_ascii=True,separators=(',',':')),flush=True)

if __name__=='__main__':
    serve()
