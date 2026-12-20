"""Controlled legal actions for card rulings, plus end-to-end seeded games."""
import json
from pathlib import Path
import pickle
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engine.catalog import CardCatalog, CatalogError, DEFAULT_DATA_DIR
from engine.enums import TurnPhase
from engine.game import GamePhase
from engine.start01_effects import BOUND
from engine.validation import check_invariants, inventory
from examples.demo_start01_setup import make_game
from examples.demo_start01_match import run_match


class EffectsTests(unittest.TestCase):
    def board(self, player='A'):
        self.g, self.catalog = make_game(42, rules_mode='start01')
        self.g.start()
        self.s = self.g.players[player]
        self.opp = next((s for s in self.g.players.values() if s != self.s))
        self.g.active_player, self.g.passive_player = (self.s, self.opp)
        self.g.first_player_id = 'A'
        self.g.phase = GamePhase.PLAYING
        self.g.turn_phase = TurnPhase.MAIN
        self.g.current_turn = 3
        self.s.is_turn = True
        self.g.second_player_id = 'B'
        self.original = inventory(self.g)
        for side in (self.s, self.opp):
            side.setup_life_cards()
            side.first_turn = False
            side.preliminary_phase = False
            side.in_mulligans = False
            self.stage(3, 'Center', side)
        return self.g

    def take(self, n, side=None):
        side = side or self.s
        c = next((c for c in side.deck if c.number == f'hSD01-{n:03d}'))
        side.deck.remove(c)
        return c

    def stage(self, n, z, side=None):
        side = side or self.s
        if side.zones[z]:
            side.deck.append(side.zones[z])
            side.zones[z].onstage = False
        card = self.take(n, side)
        card.onstage = True
        card.flipUp()
        side.zones[z] = card
        return card

    def power(self, n):
        group = self.s.deck[:n]
        del self.s.deck[:n]
        for c in group:
            c.trulyHide()
        self.s.holopower.extend(group)
        return group

    def hand(self, n):
        c = self.take(n)
        self.s.hand.append(c)
        return c

    def actions(self, kind):
        return [a for a in self.g.legal_actions(self.s.player_id) if a['type'] == kind]

    def do(self, kind, **criteria):
        action = next((a for a in self.actions(kind) if all((a.get(k) == v for k, v in criteria.items()))))
        self.g.apply_action(self.s.player_id, action)
        return action

    def reject(self, a, pid=None):
        before = pickle.dumps(self.g)
        with self.assertRaises((ValueError, NotImplementedError)):
            self.g.apply_action(pid or self.s.player_id, a)
        self.assertEqual(before, pickle.dumps(self.g))

    def collab(self, n):
        self.stage(n, 'Back1')
        self.do('collab', zone='Back1')

    def prepare_art(self, n, index):
        c = self.stage(n, 'Center')
        if n == 11:
            colors = ['Green', 'Green', 'White']
        else:
            colors = ['Green', 'White', 'White']
        for color in colors:
            cheer = next((a for a in self.s.cheer_deck if a.cheer_color == color))
            self.s.send_cheer(self.s.cheer_deck, cheer, 'Center')
        self.g.turn_phase = TurnPhase.PERFORMANCE
        self.opp.zones['Center'].extra_hp = 400
        self.do('attack', source='Center', target='Center', art_index=index)
        return c

    def test_reviewed_data_accepts_reformatting_and_detects_changed_text(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name in ('cards.json', 'effects.json'):
                document = json.loads((DEFAULT_DATA_DIR / name).read_text(encoding='utf-8'))
                (directory / name).write_text(json.dumps(document, indent=4, sort_keys=True), encoding='utf-8')
            self.assertTrue(CardCatalog.load(directory, effects_enabled=True).bindings_verified)
            path = directory / 'effects.json'
            effects = json.loads(path.read_text(encoding='utf-8'))
            effects['effects']['hSD01-001.oshi']['text_ja'] += 'changed'
            path.write_text(json.dumps(effects), encoding='utf-8')
            with self.assertRaisesRegex(CatalogError, 'Unreviewed'):
                CardCatalog.load(directory, effects_enabled=True)

    def test_invalid_metadata_leaves_both_players_and_rng_untouched(self):
        game, _ = make_game(42, rules_mode='start01')
        member = next((card for card in game.player_b.deck if card.cardType == 'Holomem'))
        member.hp = -1
        before = pickle.dumps(game)
        with self.assertRaises(ValueError):
            game.start()
        self.assertEqual(before, pickle.dumps(game))

    def test_owner_can_identify_individual_cheer_for_costs(self):
        self.board()
        for color in ('Green', 'White'):
            cheer = next((card for card in self.s.cheer_deck if card.cheer_color == color))
            self.s.send_cheer(self.s.cheer_deck, cheer, 'Center')
        self.hand(19)
        own = self.g.observation_for('A')['players']['A']['zones']['Center']['attached']
        opponent = self.g.observation_for('B')['players']['A']['zones']['Center']['attached']
        self.assertEqual({c['card_id'] for c in own}, {a['cheer_id'] for a in self.actions('play_support')})
        self.assertEqual(len({c['card_number'] for c in own}), 2)
        self.assertTrue(all(('card_id' not in c for c in opponent)))

    def test_bindings_and_core_traits(self):
        self.board()
        self.assertEqual(set(self.catalog.effect_ids), BOUND)
        self.assertEqual(self.catalog.readiness()['implemented_effects'], 25)
        self.assertTrue(all((self.catalog.effect(e)['handler_id'] for e in BOUND)))
        self.stage(3, 'Center')
        soraz = self.hand(13)
        self.assertTrue(any((a['card_id'] == soraz.id and a['zone'] == 'Center' for a in self.actions('bloom'))))
        for n in (14, 15):
            c = self.stage(n, 'Center')
            self.assertEqual(c.level, -1)
            self.assertFalse(any((a['zone'] == 'Center' for a in self.actions('bloom'))))
        self.assertTrue(self.take(6).buzz)

    def test_nodoka_limits_and_partial_draw(self):
        self.board()
        c = self.hand(16)
        self.s.first_turn = True
        self.reject(dict(type='play_support', card_id=c.id))
        self.s.first_turn = False
        other = self.hand(17)
        self.s.deck = self.s.deck[:2]
        drawn = list(self.s.deck)
        self.do('play_support', card_id=c.id)
        self.assertEqual(self.s.hand, [other, *drawn])
        self.assertIn(c, self.s.archive)
        self.assertFalse(self.g.game_over)
        self.reject(dict(type='play_support', card_id=other.id))
        self.assertFalse(any(('card_number' in e for e in self.g.public_events if e['type'] == 'effect_draw')))

    def test_manager_condition_and_hand_shuffle(self):
        self.board('B')
        c = self.hand(17)
        self.s.first_turn = True
        self.reject(dict(type='play_support', card_id=c.id))
        other = self.hand(3)
        self.s.deck.clear()
        self.do('play_support', card_id=c.id)
        self.assertEqual(self.s.hand, [other])
        self.assertIn(c, self.s.archive)
        self.assertFalse(self.g.game_over)

    def test_private_sub_pc_partition_and_order(self):
        self.board()
        c = self.hand(18)
        top = [self.take(n) for n in [3, 16, 8, 19, 12]]
        self.s.deck[:0] = top
        self.do('play_support', card_id=c.id)
        desc = self.actions('effect_choice')[0]
        self.assertEqual(desc['eligible'], [top[1].id, top[3].id])
        self.assertEqual(self.g.legal_actions(self.opp.player_id), [])
        self.assertNotIn('looked', str(self.g.observation_for(self.opp.player_id)))
        a=dict(type='effect_choice',step='look_and_order',take=[top[1].id],
               bottom=[x.id for x in reversed(top) if x!=top[1]])
        self.reject(dict(a, take=[True]))
        self.reject(dict(a, bottom=a['bottom'][:-1]))
        self.reject(a, self.opp.player_id)
        self.g.apply_action(self.s.player_id, a)
        self.assertEqual(self.s.deck[-4:], [x for x in reversed(top) if x != top[1]])
        self.assertEqual(self.s.hand, [top[1]])
        self.assertEqual([e['card_number'] for e in self.g.public_events if e['type'] == 'revealed_to_hand'], [top[1].number])
        check_invariants(self.g, self.original)

    def test_first_gravity_alias_multi_take_and_hand_limit(self):
        self.board()
        c = self.hand(21)
        for n in (4, 5, 6, 7, 8, 9, 10):
            self.hand(n)
        self.reject(dict(type='play_support', card_id=c.id))
        self.s.deck.append(self.s.hand.pop())
        top = [self.take(n) for n in (13, 3, 8, 12)]
        self.s.deck[:0] = top
        self.do('play_support', card_id=c.id)
        self.assertEqual(self.actions('effect_choice')[0]['eligible'], [x.id for x in top[:3]])
        a = dict(type='effect_choice', step='look_and_order', take=[x.id for x in top[:3]], bottom=[top[3].id])
        self.g.apply_action('A', a)
        self.assertTrue(all((x in self.s.hand for x in top[:3])))
        self.assertIs(self.s.deck[-1], top[3])

    def test_great_pc_cost_and_optional_non_buzz_search(self):
        for decline in (False, True):
            self.board()
            c = self.hand(19)
            self.assertFalse(self.actions('play_support'))
            self.s.send_cheer(self.s.cheer_deck, self.s.cheer_deck[0], 'Center')
            payment = self.s.zones['Center'].attached[0]
            self.reject(dict(type='play_support', card_id=c.id, source='Center', cheer_id=-1))
            self.do('play_support', card_id=c.id)
            choices = self.actions('effect_choice')
            self.assertIn(payment, self.s.archive)
            self.assertNotIn(c, self.s.archive)
            self.assertTrue(all((a.get('card_number') in (None, 'hSD01-005', 'hSD01-010', 'hSD01-011', 'hSD01-013') for a in choices)))
            a = choices[-1] if decline else choices[0]
            self.g.apply_action('A', a)
            self.assertEqual(len(self.s.hand), 0 if decline else 1)
            self.assertIn(c, self.s.archive)
            check_invariants(self.g, self.original)

    def test_listeners_precondition_and_success_threshold(self):
        for face in (2, 3):
            self.board('B')
            c = self.hand(20)
            self.power(3)
            self.reject(dict(type='play_support', card_id=c.id))
            resource = self.s.cheer_deck.pop()
            self.s.archive_cards([resource])
            with patch.object(self.g.rng, 'randint', return_value=face):
                self.do('play_support', card_id=c.id)
            if face == 3:
                self.do('effect_choice', step='recover_cheer', zone='Center')
            self.assertEqual(resource in self.s.zones['Center'].attached, face == 3)
            self.assertFalse(self.g.effects.normal_used)
            self.assertEqual(len(self.s.holopower), 3)
            check_invariants(self.g, self.original)

    def test_sora_sp_and_normal_skill_cost_limit_and_no_swap(self):
        self.board()
        power = self.power(4)
        self.stage(8, 'Back1', self.opp).rest()
        self.do('sp_oshi_skill')
        self.do('effect_choice', zone='Back1')
        self.assertTrue(self.opp.zones['Center'].rested)
        self.assertEqual(self.s.archive[-2:], power[-2:][::-1])
        self.assertEqual(self.g.effects.bonuses[self.s.zones['Center'].id], 50)
        self.reject({'type': 'sp_oshi_skill'})
        new = self.stage(8, 'Back1')
        cheer = self.s.cheer_deck[0]
        self.s.send_cheer(self.s.cheer_deck, cheer, 'Center')
        self.do('oshi_skill')
        self.do('effect_choice', zone='Back1')
        self.assertIn(cheer, new.attached)
        self.assertEqual(cheer.attachedTo, new.id)
        self.reject({'type': 'oshi_skill'})
        self.board()
        self.power(2)
        self.do('sp_oshi_skill')
        self.assertEqual(self.g.effects.bonuses[self.s.zones['Center'].id], 50)

    def test_azki_sp_zero_or_many_to_one_green(self):
        for count in (0, 2):
            self.board('B')
            self.power(3)
            host = self.stage(13, 'Back2')
            cheers = self.s.cheer_deck[:3]
            del self.s.cheer_deck[:3]
            self.s.archive_cards(cheers)
            self.do('sp_oshi_skill')
            self.assertEqual([a['zone'] for a in self.actions('effect_choice')], ['Back2'])
            self.do('effect_choice', zone='Back2')
            for c in cheers[:count]:
                self.do('effect_choice', card_id=c.id)
            self.do('effect_choice', card_id=None)
            self.assertEqual(host.attached, cheers[:count])
            check_invariants(self.g, self.original)

    def test_dance_buff_follows_bloom_baton_then_expires(self):
        self.board()
        self.collab(4)
        c = self.hand(5)
        self.do('bloom', card_id=c.id, zone='Center')
        self.assertEqual(self.g.effects.bonuses[c.id], 20)
        other = self.stage(8, 'Back1')
        cheer = self.s.cheer_deck[0]
        self.s.send_cheer(self.s.cheer_deck, cheer, 'Center')
        self.g.apply_action('A', dict(type='baton_pass', zone='Back1', cheer_ids=[cheer.id]))
        self.assertIs(self.s.zones['Back1'], c)
        self.assertNotIn(other.id, self.g.effects.bonuses)
        self.do('end_main')
        self.do('end_performance')
        self.do('end_turn')
        self.assertFalse(self.g.effects.bonuses)

    def test_hope_preserves_power_order_and_hides_replacement(self):
        self.board()
        original = self.power(3)
        self.collab(7)
        remaining = self.s.holopower.copy()
        chosen = remaining.pop(1)
        self.do('effect_choice', card_id=chosen.id)
        self.do('effect_choice', card_id=chosen.id)
        self.assertEqual(self.s.holopower, remaining + [chosen])
        self.assertTrue(chosen.faceDown)
        self.assertNotIn('holopower', self.g.observation_for('B')['players']['A'])
        self.assertEqual([e['card_number'] for e in self.g.public_events if e['type'] == 'revealed_to_hand'], [chosen.number])

    def test_koyori_fires_both_clauses_with_soraz_center(self):
        self.board()
        self.stage(13, 'Center')
        self.stage(15, 'Back1')
        expected = self.s.deck[1]  # Collab places the top card in Holo Power before the draw.
        cheer = self.s.cheer_deck[0]
        self.do('collab', zone='Back1')
        self.assertEqual(self.s.hand, [expected])
        self.assertIn(cheer, self.s.zones['Center'].attached)
        check_invariants(self.g, self.original)

    def test_iofi_can_decline_or_recover(self):
        for recover in (True, False):
            self.board()
            c = self.s.cheer_deck.pop()
            self.s.archive_cards([c])
            self.collab(12)
            self.do('effect_choice', card_id=c.id if recover else None)
            self.assertEqual(c in self.s.zones['Center'].attached, recover)

    def test_map_back_target_then_optional_return_on_one(self):
        for face in (1, 4, 5):
            self.board('B')
            self.power(3)
            host = self.stage(8, 'Back2')
            self.collab(9)
            self.do('effect_choice', declare=face)
            if face <= 4:
                self.do('effect_choice', step='send_top', zone='Back2')
            if face == 1:
                self.do('effect_choice', step='move_back', zone='Back1')
            self.assertEqual(len(host.attached), int(face <= 4))
            self.assertEqual(self.s.zones['Collab'] is None, face == 1)
            self.assertTrue(self.g.collab_used)
            self.assertEqual(len(self.s.holopower), 1)
            self.assertTrue(self.g.effects.normal_used)

    def test_destiny_roll_decline_even_odd_and_one(self):
        for face, damage in ((None, 100), (2, 100), (3, 150), (1, 200)):
            self.board('B')
            self.power(3)
            self.prepare_art(11, 1)
            self.assertEqual(self.opp.zones['Center'].damage, 0)
            if face is None:
                self.do('effect_choice', roll=False)
            else:
                self.do('effect_choice', declare=face)
            self.assertEqual(self.opp.zones['Center'].damage, damage)
            self.assertEqual(self.g.effects.normal_used, face is not None)

    def test_soraz_even_draw_odd_self_cheer_before_damage(self):
        for face in (1, 2):
            self.board('B')
            self.power(3)
            member = self.prepare_art(13, 0)
            count = len(member.attached)
            self.do('effect_choice', declare=face)
            self.assertEqual(len(member.attached) - count, int(face == 1))
            self.assertEqual(len(self.s.hand), int(face == 2))
            self.assertEqual(self.opp.zones['Center'].damage, 50)

    def test_sympathy_and_gravity_use_soraz_alias(self):
        self.board()
        self.stage(13, 'Back1')
        self.prepare_art(6, 1)
        self.assertEqual(self.opp.zones['Center'].damage, 110)
        self.board()
        host = self.stage(13, 'Back1')
        self.prepare_art(11, 0)
        self.assertFalse(self.opp.zones['Center'].damage)
        self.do('effect_choice', zone='Back1')
        self.assertEqual(len(host.attached), 1)
        self.assertEqual(self.opp.zones['Center'].damage, 60)

    def test_buzz_down_and_both_cheer_types_go_to_archive(self):
        self.board()
        target = self.stage(6, 'Center', self.opp)
        self.stage(8, 'Back1', self.opp)
        for color in ('White', 'Green'):
            c = next((c for c in self.opp.cheer_deck if c.cheer_color == color))
            self.opp.send_cheer(self.opp.cheer_deck, c, 'Center')
        attached = list(target.attached)
        target.damage = 235
        self.s.send_cheer(self.s.cheer_deck, self.s.cheer_deck[0], 'Center')
        self.g.turn_phase = TurnPhase.PERFORMANCE
        self.do('attack', source='Center', target='Center')
        self.assertEqual(self.g.pending_choice['remaining'], 2)
        self.assertTrue(all((c in self.opp.archive for c in attached)))
        check_invariants(self.g, self.original)

    def test_end_to_end_replay(self):
        s1, e1 = run_match(42)
        s2, e2 = run_match(46)
        s3, e3 = run_match(42)
        self.assertEqual((s1, e1), (s3, e3))
        self.assertNotEqual(s1['action_sha256'], s2['action_sha256'])
        self.assertIn(s1['winner'], ('A', 'B', 'Draw'))
        self.assertTrue(any((e['type'] == 'attack' for e in e1)))
        self.assertTrue(any((e['type'] == 'die_roll' for e in e1)))
