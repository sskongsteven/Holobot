import json
from pathlib import Path
import unittest

from desktop_bridge import Match
from examples.demo_start01_match import decide
from examples.demo_start01_setup import make_game

class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path(__file__).resolve().parents[2]/'Assets/StreamingAssets/Cards/cards.json'
        cls.names={c['card_id']:c['display_name_en'] for c in json.loads(p.read_text(encoding='utf8'))['cards']}

    def test_opening_and_stale_input(self):
        m=Match(42,self.names)
        opening=m.snapshot()
        self.assertEqual((opening['botSteps'],len(opening['human']['hand']),opening['bot']['hand']),(1,7,[]))
        center=m.choose(0,0)
        self.assertEqual(center['botSteps'],2)
        self.assertTrue(any('Set Center' in b['label'] for b in center['options']))
        with self.assertRaises(ValueError): m.choose(0,0)
        self.assertEqual(center,m.snapshot())

    def compare_match(self,seed,paced=False,human="A",policy="cheer"):
        from examples.cheer_policy import CheerPolicy
        reference,catalog=make_game(seed,rules_mode='start01')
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
        bot_policy={"ppo_v2":PPOV2Policy,"ppo":PPOPolicy,"azki":AzkiPolicy,"sp":SPPolicy,"transfer":SoraTransferPolicy,"limited":LimitedPolicy,"bloom":BloomPolicy,"defense":DefensivePolicy,"life":LifePolicy,"cheer":CheerPolicy,"collab":CollabPolicy,"coordinated":CoordinatedPolicy}[policy](catalog)
        def reference_action(pid, legal):
            view = reference.observation_for(pid)
            if pid == human:
                return decide(view, legal, bot_policy.scores.__getitem__)
            return bot_policy.choose(view, legal)[0]
        reference.start()
        m=Match(seed,self.names,paced=paced,human=human,policy=policy)
        state=m.snapshot()
        def press(command):
            nonlocal state
            state=m.choose(state['version'],m.commands.index(command))
        while not m.game.game_over:
            if state['botPending'] and paced:
                before=state['botSteps']
                version=state['version']
                self.assertEqual(state['options'],[])
                state=m.tick(version)
                self.assertEqual(state['botSteps'],before+1)
                self.assertTrue(state['botMessage'])
                with self.assertRaises(ValueError): m.tick(version)
                continue
            placements=[cmd[1] for cmd in m.commands if cmd[0]=='action' and cmd[1]['type'] in ('place_back','deploy')]
            self.assertEqual(len(placements),len({a['card_id'] for a in placements}))
            if placements:
                empty=next(z for z,c in m.view['players'][human]['zones'].items() if z.startswith('Back') and not c)
                self.assertTrue(all(a['zone']==empty for a in placements))
            # The desktop automatically advances forced engine housekeeping and the opposing seat.
            while not reference.game_over:
                pid=reference.current_player_id
                legal=reference.legal_actions(pid)
                if pid==human and legal and legal==m.legal and reference.public_events==m.game.public_events:
                    break
                reference.apply_action(pid,reference_action(pid, legal))
            self.assertFalse(reference.game_over)
            self.assertFalse(state['bot']['hand'])
            for zone in state['bot']['slots']:
                if zone.get('hidden'): self.assertFalse(zone.get('number'))
            action=decide(reference.observation_for(human),legal,m.scores.__getitem__)
            reference.apply_action(human,action)
            if action in m.legal:
                press(('action',action))
            elif action['type']=='choose_penalty':
                press(('action',m.legal[0]))
                for cid in action['ordered_card_ids']: press(('pick',cid))
                press(('finish',[]))
            elif action.get('step')=='look_and_order':
                press(('action',m.legal[0]))
                self.assertEqual(len(state['inspected']),len(m.legal[0]['looked']))
                for cid in action['take']: press(('pick',cid))
                if m.draft and m.draft['mode'] == 'take':
                    press(('order',None))
                for cid in action['bottom']: press(('pick',cid))
                press(('finish',[]))
            else:
                self.fail(action)
        while not reference.game_over:
            pid=reference.current_player_id
            reference.apply_action(pid,reference_action(pid, reference.legal_actions(pid)))
        self.assertEqual(m.game.public_events,reference.public_events)
        self.assertEqual(state['options'],[])
        self.assertEqual(state['turn'], reference.current_turn)
        self.assertEqual(state['result'], {'A':'Sora wins','B':'AZKi wins','Draw':'Draw'}[reference.winner])

    def test_optional_collab_bot_matches_the_engine_from_either_seat(self):
        for human in ('A','B'):
            with self.subTest(human=human):
                self.compare_match(42,paced=True,human=human,policy='collab')

    def test_coordinated_matches_reference_for_each_seat(self):
        for human in ('A','B'):
            with self.subTest(human=human):
                self.compare_match(42,paced=True,human=human,policy='coordinated')

    def test_life_policy_matches_reference_from_either_seat(self):
        for human in ('A','B'):
            with self.subTest(human=human):
                self.compare_match(42,paced=True,human=human,policy='life')

    def test_defensive_policy_matches_reference_from_either_seat(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(6001,paced=True,human=seat,policy='defense')

    def test_bloom_policy_matches_reference_from_either_seat(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(7001,paced=True,human=seat,policy='bloom')

    def test_limited_bot_matches_engine_in_both_seats(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(8100,paced=True,human=seat,policy='limited')

    def test_sora_transfer_bot_matches_engine_in_both_seats(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(9200,paced=True,human=seat,policy='transfer')

    def test_sp_timing_bot_matches_engine_in_both_seats(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(10200,paced=True,human=seat,policy='sp')

    def test_azki_oshi_bot_matches_engine_in_both_seats(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(11203,paced=True,human=seat,policy='azki')

    def test_ppo_bot_matches_engine_in_both_seats(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(42,paced=True,human=seat,policy='ppo')

    def test_ppo_v2_transformer_bot_matches_engine_in_both_seats(self):
        for seat in ('A','B'):
            with self.subTest(human=seat):
                self.compare_match(42,paced=True,human=seat,policy='ppo_v2')

    def test_hand_copy_and_bloom_target(self):
        from tests.test_start01_effects import EffectsTests
        fixture = EffectsTests()
        match = Match(42, self.names)
        match.game = fixture.board()
        fixture.stage(3, 'Back1')
        first, second = fixture.hand(13), fixture.hand(13)
        state = match.snapshot()
        selected = [i for i, opt in enumerate(state['options'])
                    if set(opt['cards']) == {'hand/1', 'own/Back1'}]
        self.assertEqual(len(selected), 1)
        self.assertEqual(state['human']['hand'][0], state['human']['hand'][1])
        match.choose(state['version'], selected[0])
        self.assertIn(first, fixture.s.hand)
        self.assertIs(fixture.s.zones['Back1'], second)

    def test_attack_filters_separate_seats_and_targets(self):
        from engine.enums import TurnPhase
        from tests.test_start01_effects import EffectsTests
        for seat in ('A', 'B'):
            with self.subTest(seat=seat):
                fixture = EffectsTests()
                match = Match(42, self.names, human=seat)
                match.game = fixture.board(seat)
                fixture.stage(3, 'Collab', fixture.opp)
                for color in ('White', 'Green', 'White'):
                    cheer = next(c for c in fixture.s.cheer_deck if c.cheer_color == color)
                    fixture.s.send_cheer(fixture.s.cheer_deck, cheer, 'Center')
                match.game.turn_phase = TurnPhase.PERFORMANCE
                state = match.snapshot()
                for target in ('Center', 'Collab'):
                    keys = ['own/Center', 'opponent/' + target]
                    eligible = [i for i,opt in enumerate(state['options']) if opt['cards'] == keys]
                    self.assertTrue(eligible)
                    self.assertTrue(all(match.commands[i][1]['target'] == target for i in eligible))
                self.assertFalse(state['bot']['hand'])

    def test_private_inspection_keys_follow_physical_copies(self):
        from tests.test_start01_effects import EffectsTests
        fixture = EffectsTests()
        match = Match(42, self.names)
        match.game = fixture.board()
        support = fixture.hand(18)
        top = [fixture.take(n) for n in (16, 3, 16, 8, 12)]
        fixture.s.deck[:0] = top
        fixture.do('play_support', card_id=support.id)
        match.snapshot()
        def press(command):
            return match.choose(match.version, match.commands.index(command))
        state = press(('action', match.legal[0]))
        keys = [opt['cards'] for opt in state['options'] if opt['cards']]
        self.assertEqual(keys, [['inspected/0'], ['inspected/2']])
        cancel = [i for i,o in enumerate(state['options']) if o.get('cancelSelection')]
        self.assertEqual(cancel,[match.commands.index(('cancel',None))])
        state = press(('pick', top[2].id))
        self.assertEqual(state['draftSelected'], ['inspected/2'])
        state = press(('order', None))
        self.assertEqual(state['draftSelected'], ['inspected/2'])
        self.assertEqual([opt['cards'] for opt in state['options'] if opt['cards']],
                         [['inspected/0'], ['inspected/1'], ['inspected/3'], ['inspected/4']])
        state = press(('cancel', None))
        self.assertFalse(state['inspected'])
        self.assertEqual(state['draftSelected'], [])
        self.assertEqual(match.game.legal_actions(fixture.opp.player_id), [])

    def test_cancel_and_pay_baton_cost(self):
        from tests import test_start01_effects
        fixture=test_start01_effects.EffectsTests()
        game=fixture.board()
        promoted=fixture.stage(4,'Back1')
        side=fixture.s
        host=side.zones['Center']
        paid=side.cheer_deck[0]
        side.send_cheer(side.cheer_deck,paid,'Center')
        m=Match(42,self.names)
        m.game=game
        state=m.snapshot()
        action=next(a for a in m.legal if a['type']=='baton_pass')
        def press(cmd):
            return m.choose(m.version,m.commands.index(cmd))
        press(('action',action))
        press(('pick',paid.id))
        restored=press(('cancel',None))
        self.assertEqual(state['options'],restored['options'])
        self.assertIn(paid,host.attached)
        press(('action',action))
        press(('pick',paid.id))
        press(('finish',[]))
        self.assertIs(side.zones['Center'],promoted)
        self.assertIn(paid,side.archive)

    def test_seeded_games(self):
        for seed in [0,42,46]:
            with self.subTest(seed=seed): self.compare_match(seed)

    def test_paced_match(self):
        self.compare_match(42,paced=True)

    def test_direct_revealed_cheer_and_life_for_either_seat(self):
        from engine.enums import TurnPhase
        from tests.test_start01_effects import EffectsTests
        for seat in ('A', 'B'):
            for source in ('cheer', 'life'):
                with self.subTest(seat=seat, source=source):
                    fixture = EffectsTests()
                    match = Match(42, self.names, paced=True, human=seat)
                    match.game = fixture.board(seat)
                    back = fixture.stage(3, 'Back1')
                    self.assertEqual(match.snapshot()['revealedCheer'], '')
                    if source == 'cheer':
                        match.game.turn_phase = TurnPhase.CHEER
                        card = fixture.s.cheer_deck[0]
                        fixture.do('reveal_cheer')
                    else:
                        card = fixture.s.life[0]
                        match.game.pending_choice = dict(kind='attach_life', player_id=seat, remaining=1)
                        match.game._reveal_life()
                    before = match.snapshot()
                    self.assertEqual(before['revealedCheer'], card.number)
                    self.assertEqual([o['cards'] for o in before['options']], [['own/Center'], ['own/Back1']])
                    observer = Match(42, self.names, paced=True, human=fixture.opp.player_id)
                    observer.game = match.game
                    self.assertEqual(observer.snapshot()['revealedCheer'], '')
                    match.choose(before['version'], 1)
                    with self.assertRaises(ValueError):
                        match.choose(before['version'], 1)
                    self.assertEqual(back.attached.count(card), 1)
                    self.assertEqual(match.snapshot()['revealedCheer'], '')

    def test_direct_effect_cheer_only_offers_eligible_back_members(self):
        from tests.test_start01_effects import EffectsTests
        fixture = EffectsTests()
        match = Match(42, self.names, paced=True, human='B')
        match.game = fixture.board('B')
        fixture.power(3)
        target = fixture.stage(8, 'Back2')
        fixture.collab(9)
        self.assertEqual(match.snapshot()['revealedCheer'], '')
        card = fixture.s.cheer_deck[0]
        fixture.do('effect_choice', declare=4)
        state = match.snapshot()
        self.assertEqual(state['revealedCheer'], card.number)
        self.assertEqual([option['cards'] for option in state['options']], [['own/Back2']])
        match.choose(state['version'], 0)
        self.assertIn(card, target.attached)

    def test_public_cheer_follows_its_host_for_both_seats(self):
        from tests.test_start01_effects import EffectsTests
        fixture = EffectsTests()
        game = fixture.board()
        fixture.stage(3, 'Back1')
        side = fixture.s
        for color in ('White', 'Green', 'White'):
            cheer = next(c for c in side.cheer_deck if c.cheer_color == color)
            side.send_cheer(side.cheer_deck, cheer, 'Center')
        def assert_stage(center, back):
            for seat in ('A', 'B'):
                match = Match(42, self.names, paced=True, human=seat)
                match.game = game
                view = match.snapshot()
                slots = view['human' if seat == 'A' else 'bot']['slots']
                by_zone = {s['zone']: s.get('attachments', []) for s in slots}
                self.assertCountEqual(by_zone['Center'], center)
                self.assertCountEqual(by_zone['Back1'], back)
                self.assertEqual(view['bot']['hand'], [])
        white, green = 'hY01-001', 'hY02-001'
        assert_stage([white, green, white], [])
        host = side.zones['Center']
        paid = next(c for c in host.attached if c.cheer_color == 'Green')
        side.send_cheer(host.attached, paid, 'Back1')
        assert_stage([white, white], [green])

    def test_sp_badge_tracks_the_legal_skill_for_each_seat(self):
        from tests.test_start01_effects import EffectsTests
        for seat in ('A', 'B'):
            fixture = EffectsTests()
            match = Match(42, self.names, paced=True, human=seat)
            match.game = fixture.board(seat)
            self.assertFalse(any(o.get('spSkill') for o in match.snapshot()['options']))
            fixture.power(6)
            view = match.snapshot()
            marked = [i for i, o in enumerate(view['options']) if o.get('spSkill')]
            self.assertEqual(len(marked), 1)
            self.assertEqual(match.commands[marked[0]], ('action', {'type': 'sp_oshi_skill'}))
            after = match.choose(view['version'], marked[0])
            self.assertFalse(any(o.get('spSkill') for o in after['options']))

    def test_attack_picker_and_resolved_damage_use_the_same_target(self):
        from engine.enums import TurnPhase
        from tests.test_start01_effects import EffectsTests
        for seat in ('A', 'B'):
            fixture = EffectsTests()
            match = Match(42, self.names, paced=True, human=seat)
            match.game = fixture.board(seat)
            fixture.stage(5, 'Center')
            fixture.stage(3, 'Collab', fixture.opp)
            for color in ('White', 'Green'):
                cheer = next(c for c in fixture.s.cheer_deck if c.cheer_color == color)
                fixture.s.send_cheer(fixture.s.cheer_deck, cheer, 'Center')
            match.game.turn_phase = TurnPhase.PERFORMANCE
            view = match.snapshot()
            options = [(i, o) for i, o in enumerate(view['options']) if o.get('art')]
            self.assertEqual({(o['art'], tuple(o['cards'])) for _, o in options},
                             {(art, ('own/Center', 'opponent/'+target))
                              for art in (1, 2) for target in ('Center', 'Collab')})
            i = next(i for i, o in options if o['art'] == 2 and o['cards'][1] == 'opponent/Collab')
            result = match.choose(view['version'], i)
            attack = next(e for e in reversed(match.game.public_events) if e['type'] == 'attack')
            self.assertEqual(result['boardEvents'], [dict(kind='attack', source='own/Center',
                             target='opponent/Collab', damage=attack['damage'], art=2)])
            self.assertGreater(attack['damage'], 0)
            with self.assertRaises(ValueError):
                match.choose(view['version'], i)
            self.assertEqual(result, match.snapshot())

    def test_cheer_transfer_animation_obeys_public_visibility_and_version(self):
        from tests.test_start01_effects import EffectsTests
        fixture = EffectsTests()
        match = Match(42, self.names, paced=True)
        match.game = fixture.board()
        fixture.stage(8,'Back1')
        fixture.power(2)
        cheer = fixture.s.cheer_deck[0]
        fixture.s.send_cheer(fixture.s.cheer_deck, cheer, 'Center')
        fixture.do('oshi_skill')
        match.snapshot()
        i = next(i for i, (_,a) in enumerate(match.commands)
                 if a.get('source') == 'Center' and a.get('zone') == 'Back1')
        after = match.choose(match.version,i)
        self.assertEqual(after['boardEvents'], [dict(kind='cheer',source='own/Center',
                         target='own/Back1',number=cheer.number)])
        self.assertFalse(after['bot']['hand'])
        i = next(i for i,(_,a) in enumerate(match.commands) if a['type'] == 'end_main')
        self.assertEqual(match.choose(match.version,i)['boardEvents'], [])

    def test_play_azki(self):
        m=Match(42,self.names,paced=True,human='B')
        state=m.snapshot()
        self.assertEqual((state['humanName'],state['botName']),('AZKi','Sora'))
        self.assertEqual(state['human']['oshi'],'hSD01-002')
        self.assertEqual(state['bot']['oshi'],'hSD01-001')
        self.assertEqual(state['bot']['hand'],[])
        self.assertIn('Let Sora play first',[o['label'] for o in state['options']])
        for seed in (42,46):
            with self.subTest(seed=seed): self.compare_match(seed,paced=True,human='B')

    def test_pass4_effective_cost_events_and_clean_prompts(self):
        """Verify Pass 4 fixes: hBP03-037 Free live cost, holopower_archived & deck_reset_shuffle logs, clean prompts."""
        from desktop_bridge import event_line
        m = Match(42, self.names, paced=True, human='A', policy='heuristic',
                  human_deck='fuwamoco', bot_deck='raden')
        side_a = m.game.players['A']
        fuwawa = next(c for c in side_a.deck + side_a.hand + list(side_a.zones.values())
                      if c and c.has_name('フワワ・アビスガード'))
        mococo037 = next(c for c in side_a.deck + side_a.hand + list(side_a.zones.values())
                         if c and c.number == 'hBP03-037')
        side_a.zones['Center'] = fuwawa
        side_a.zones['Back1'] = mococo037
        fuwawa.flipUp()
        mococo037.flipUp()
        self.assertEqual(m.game.effects.effective_art_cost(m.game, side_a, 'Back1', 0), '')
        snap = m.snapshot()
        b1 = next(s for s in snap['human']['slots'] if s['zone'] == 'Back1')
        self.assertEqual(b1['liveArts'][0]['effectiveCost'], 'Free')
        self.assertTrue(b1['liveArts'][0]['costModified'])
        self.assertEqual(b1['liveArts'][0]['damageBreakdown'], '')

        dn = {'A': 'Raden', 'B': 'Vivi'}
        self.assertIn('archived 2 Holo Power', event_line(
            {'type': 'holopower_archived', 'player_id': 'A', 'cards': ['hBP10-046', 'hBP10-052'], 'count': 2},
            self.names, dn))
        self.assertIn('Gift from Holo Power', event_line(
            {'type': 'revealed_to_hand', 'player_id': 'A', 'card_number': 'hBP10-052', 'reason': 'holopower_gift'},
            self.names, dn))
        self.assertIn('hands and Archives', event_line(
            {'type': 'deck_reset_shuffle', 'player_id': 'B', 'include_archive': True, 'both': True},
            self.names, dn))
        self.assertEqual(event_line({'type': 'turn_started', 'player_id': 'A', 'turn': 4}, self.names, dn),
                         'Turn 4 started (Raden).')
        self.assertEqual(event_line({'type': 'main_completed', 'player_id': 'B', 'performance_skipped': False}, self.names, dn),
                         'Vivi finished Main Step.')
        self.assertEqual(b1['liveArts'][0]['costDelta'], -1)

    def test_look_and_order_zero_eligible_skips_take_step(self):
        """When look_and_order finds 0 eligible cards (e.g. Lamy 1st Bloom miss), skip 'Choose up to 0' and enter bottom order directly."""
        from tests.test_expansion_batch2 import _advance_to_main, _move_to_hand
        m = Match(42, self.names, paced=True, human='A', policy='heuristic',
                  human_deck='lamy', bot_deck='irys')
        _advance_to_main(m.game, first_player='A')
        sa = m.game.player_a
        sa.first_turn = False
        sa.zones['Center'].entered_this_turn = False
        # Put 5 non-Sake cards on top of deck so Lamy 1st Bloom (hBP09-079) finds 0 eligible cards
        non_sake = [c for c in sa.deck if '#ラミィのお酒' not in (c.tags or [])][:5]
        for c in reversed(non_sake):
            sa.deck.remove(c)
            sa.deck.insert(0, c)
        lamy1 = _move_to_hand(sa, 'hBP09-079')
        m.apply_table_action('A', {'type': 'bloom', 'card_id': lamy1.id, 'zone': 'Center'})
        snap = m.snapshot()
        snap2 = m.choose(snap['version'], 0)
        self.assertEqual(snap2['picker'], 'bottom')
        self.assertIn('No eligible cards found', snap2['prompt'])
        self.assertTrue(any(o['label'] == 'Keep order & confirm' for o in snap2['options']))

    def test_pass7_stage_atk_badge_and_effect_bloom_drops(self):
        """Stage attackBonus includes Make-up/Stage Skill static mods on front slots; effect-driven Blooms populate drops."""
        from tests.test_expansion_batch2 import _advance_to_main, _move_to_hand
        m = Match(42, self.names, paced=True, human='A', policy='heuristic',
                  human_deck='vivi', bot_deck='lamy')
        _advance_to_main(m.game, first_player='A')
        sa = m.game.player_a
        sa.first_turn = False
        # Equip Make-up (+20 Arts) + add +30 temp turn buff to Vivi Center -> attackBonus must be +50!
        makeup = _move_to_hand(sa, 'hBP09-109')
        sa.hand.remove(makeup)
        makeup.flipUp()
        sa.zones['Center'].attach(makeup)
        m.game.effects.bonuses[sa.zones['Center'].id] = 30
        snap = m.snapshot()
        c_slot = next(s for s in snap['human']['slots'] if s['zone'] == 'Center')
        self.assertEqual(c_slot['attackBonus'], 50)
        # Verify effect-driven Bloom (hBP09-109.perf_end) populates drag-and-drop `drops`
        vivi1 = _move_to_hand(sa, 'hBP09-067')
        sa.zones['Center'].bloomed_this_turn = True
        m.game.effects.frame = {'eid': 'hBP09-109.perf_end', 'player_id': 'A'}
        m.game.effects.ask(m.game, 'bloom', [{'card_id': vivi1.id, 'card_number': vivi1.number, 'zone': 'Center'}, {'card_id': None}])
        snap2 = m.snapshot()
        self.assertTrue(any(d['zone'] == 'own/Center' for d in snap2['drops']))
