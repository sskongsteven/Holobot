"""BASIC rule regressions: isolated positions plus genuine real-deck full matches."""
import io
import pickle
import unittest
from contextlib import redirect_stdout
from engine.basic_rules import can_pay_art
from engine.enums import TurnPhase
from engine.game import Game
from engine.validation import inventory, check_invariants
from tests.helpers import new_game, finish_setup
from examples.demo_basic_match import run_match


class BasicRulesTests(unittest.TestCase):
    def setUp(self):
        self.g = finish_setup(new_game())
        self.a, self.b = self.g.player_a, self.g.player_b
        self.g.turn_phase = TurnPhase.MAIN
        self.a.first_turn = False
        self.center, self.target = self.a.zones['Center'], self.b.zones['Center']
        self.center.arts = {0: dict(cost='W', damage=40)}

    def apply(self, kind, pid=None, **fields):
        self.g.apply_action(pid or self.g.current_player_id, dict(type=kind, **fields))

    def actions(self, kind):
        return [a for a in self.g.legal_actions(self.g.current_player_id) if a['type'] == kind]

    def rejected(self, action, pid='A', error=ValueError):
        before = pickle.dumps(self.g)
        with self.assertRaises(error):
            self.g.apply_action(pid, action)
        self.assertEqual(pickle.dumps(self.g), before, 'Rejected action mutated full state')

    def attach(self, side, member, colors=('White',)):
        for color in colors:
            c = side.cheer_deck.pop(0)
            c.cheer_color, c.color = color, [color]
            member.attach(c)

    def upgrade(self, level=1, hp=160):
        card = self.a.hand[0]
        card.level, card.hp = level, hp
        card.arts = {0: dict(cost='W', damage=60)}
        return card

    def performance(self, damage=40):
        self.g.turn_phase = TurnPhase.PERFORMANCE
        self.center.arts[0]['damage'] = damage
        self.attach(self.a, self.center)

    def attack(self, **overrides):
        action = dict(type='attack', source='Center', art_index=0, target='Center')
        action.update(overrides)
        self.g.apply_action('A', action)

    def test_deploy_moves_one_card_and_sets_public_ready_state(self):
        original = inventory(self.g)
        card = self.a.hand[0]
        self.apply('deploy', card_id=card.id, zone='Back2')
        self.assertIs(self.a.zones['Back2'], card)
        self.assertNotIn(card, self.a.hand)
        self.assertFalse(card.faceDown or card.rested)
        self.assertIn(card.id, self.g.entered_this_turn)
        check_invariants(self.g, original)

    def test_stage_capacity_six_blocks_seventh(self):
        for zone in ('Back2', 'Back3', 'Back4', 'Back5'):
            self.apply('deploy', card_id=self.a.hand[0].id, zone=zone)
        self.assertEqual(self.actions('deploy'), [])
        self.rejected(dict(type='deploy', card_id=self.a.hand[0].id, zone='Back6'))

    def test_spot_deploys_but_advanced_character_cannot(self):
        c = self.a.hand[0]; c.level = 1
        self.rejected(dict(type='deploy', card_id=c.id, zone='Back2'))
        c.level = -1
        self.apply('deploy', card_id=c.id, zone='Back2')

    def test_bloom_preserves_damage_resources_rest_and_stack(self):
        original = inventory(self.g)
        self.center.damage = 30
        self.center.rest()
        self.attach(self.a, self.center)
        attached = self.center.attached[0]
        new = self.upgrade()
        self.apply('bloom', card_id=new.id, zone='Center')
        self.assertIs(self.a.zones['Center'], new)
        self.assertEqual(new.damage, 30)
        self.assertTrue(new.rested and new.bloomed_this_turn)
        self.assertEqual(new.onTopOf, [self.center])
        self.assertEqual(new.attached, [attached])
        self.assertEqual(attached.attachedTo, new.id)
        self.assertFalse(self.center.onstage)
        check_invariants(self.g, original)

    def test_bloom_rejects_both_players_first_turn(self):
        new = self.upgrade()
        for pid in ('A', 'B'):
            self.a.first_turn = True
            self.g.first_player_id = pid
            self.rejected(dict(type='bloom', card_id=new.id, zone='Center'))

    def test_bloom_rejects_just_deployed_member(self):
        c = self.a.hand[-1]
        self.apply('deploy', card_id=c.id, zone='Back2')
        new = self.upgrade()
        self.rejected(dict(type='bloom', card_id=new.id, zone='Back2'))

    def test_bloom_rejects_second_bloom_same_turn(self):
        new = self.upgrade()
        self.apply('bloom', card_id=new.id, zone='Center')
        second = self.upgrade(2, 200)
        self.rejected(dict(type='bloom', card_id=second.id, zone='Center'))

    def test_bloom_rejects_skip_wrong_name_and_damage_equal_hp(self):
        new = self.upgrade(2)
        self.rejected(dict(type='bloom', card_id=new.id, zone='Center'))
        new.level, new.name = 1, ['Different member']
        self.rejected(dict(type='bloom', card_id=new.id, zone='Center'))
        new.name = self.center.name[:]
        self.center.damage = new.hp
        self.rejected(dict(type='bloom', card_id=new.id, zone='Center'))

    def test_same_level_bloom_permitted_on_later_turn(self):
        self.center.level = 1
        new = self.upgrade(1)
        self.apply('bloom', card_id=new.id, zone='Center')
        self.assertIs(self.a.zones['Center'], new)

    def test_spot_cannot_bloom(self):
        self.center.level = -1
        new = self.upgrade()
        self.rejected(dict(type='bloom', card_id=new.id, zone='Center'))

    def test_collab_moves_top_deck_to_hidden_power_once(self):
        top = self.a.deck[0]; top.number = 'PRIVATE-POWER'
        member = self.a.zones['Back1']
        self.apply('collab', zone='Back1')
        self.assertIs(self.a.zones['Collab'], member)
        self.assertIs(self.a.holopower[-1], top)
        self.assertTrue(top.trulyHidden)
        self.assertNotIn('PRIVATE-POWER', repr(self.g.public_events))
        self.assertNotIn('holopower', self.g.observation_for('A')['players']['A'])
        self.assertEqual(self.g.public_events[-1]['holopower_added'], 1)
        self.assertEqual(self.actions('collab'), [])

    def test_collab_empty_deck_does_not_cause_loss(self):
        self.a.archive.extend(self.a.deck); self.a.deck.clear()
        self.apply('collab', zone='Back1')
        self.assertFalse(self.g.game_over or self.a.deck_out_triggered)
        self.assertEqual(self.a.holopower, [])

    def test_collab_rested_reserve_is_illegal(self):
        self.a.zones['Back1'].rest()
        self.rejected(dict(type='collab', zone='Back1'))

    def test_baton_archives_chosen_cheer_and_swaps_once(self):
        original = inventory(self.g)
        reserve = self.a.zones['Back1']
        self.attach(self.a, self.center, ('White', 'Green'))
        paid, kept = self.center.attached
        self.apply('baton_pass', zone='Back1', cheer_ids=[paid.id])
        self.assertIs(self.a.zones['Center'], reserve)
        self.assertIs(self.a.zones['Back1'], self.center)
        self.assertEqual(self.center.attached, [kept])
        self.assertIn(paid, self.a.archive)
        self.assertEqual(self.actions('baton_pass'), [])
        check_invariants(self.g, original)

    def test_baton_invalid_payment_is_atomic(self):
        self.attach(self.a, self.center, ('White', 'White'))
        cid = self.center.attached[0].id
        for ids in ([], [cid, cid], [999], [True], 'wrong'):
            self.rejected(dict(type='baton_pass', zone='Back1', cheer_ids=ids))

    def test_free_baton_requires_ready_center_and_back(self):
        self.center.baton_pass_cost = 0
        self.center.rest()
        self.rejected(dict(type='baton_pass', zone='Back1', cheer_ids=[]))
        self.center.unrest(); self.a.zones['Back1'].rest()
        self.rejected(dict(type='baton_pass', zone='Back1', cheer_ids=[]))
        self.a.zones['Back1'].unrest()
        self.apply('baton_pass', zone='Back1', cheer_ids=[])

    def test_colored_cost_and_generic_cost_do_not_reuse_a_cheer(self):
        self.attach(self.a, self.center, ('White', 'Green'))
        self.assertTrue(can_pay_art(self.center, 'WN'))
        self.assertTrue(can_pay_art(self.center, 'NN'))
        for cost in ('WW', 'WNN', 'R', 'X'):
            self.assertFalse(can_pay_art(self.center, cost))

    def test_attack_without_required_color_is_illegal(self):
        self.g.turn_phase = TurnPhase.PERFORMANCE
        self.attach(self.a, self.center, ('Green',))
        self.rejected(dict(type='attack', source='Center', art_index=0, target='Center'))

    def test_attack_does_not_spend_cheer_or_rest_attacker(self):
        self.performance()
        attached = list(self.center.attached)
        self.attack()
        self.assertEqual(self.target.damage, 40)
        self.assertEqual(self.center.attached, attached)
        self.assertFalse(self.center.rested)
        self.assertEqual(self.actions('attack'), [])

    def test_center_and_collab_may_each_attack_once(self):
        self.a.move_member('Back1', 'Collab')
        collab = self.a.zones['Collab']
        collab.arts = {0: dict(cost='N', damage=10)}
        self.attach(self.a, collab)
        self.performance(); self.attack(); self.attack(source='Collab')
        self.assertEqual(self.target.damage, 50)
        self.assertEqual(self.actions('attack'), [])

    def test_attack_rejects_back_target_rested_source_and_bool_index(self):
        self.performance()
        for fields in (dict(target='Back1'), dict(art_index=False), dict(source='Back1')):
            action = dict(type='attack', source='Center', target='Center', art_index=0)
            action.update(fields)
            self.rejected(action)
        self.center.rest()
        self.rejected(dict(type='attack', source='Center', target='Center', art_index=0))

    def test_attack_can_target_opponent_collab(self):
        self.b.move_member('Back1', 'Collab')
        self.performance(); self.attack(target='Collab')
        self.assertEqual(self.b.zones['Collab'].damage, 40)

    def test_color_advantage_applies_once_without_text_effects(self):
        self.performance(20)
        self.center.arts[0].update(advantage='Red', advantageAmount=30, hasEffect=True, hasPlus=True)
        self.target.color = ['Red', 'White']
        self.attack()
        self.assertEqual(self.target.damage, 50)

    def test_zero_damage_is_still_an_attack_and_uses_permission(self):
        self.performance(0); self.attack()
        self.assertEqual(self.target.damage, 0)
        self.assertEqual(self.actions('attack'), [])

    def test_down_archives_complete_stack_and_resources(self):
        original = inventory(self.g)
        upgraded = self.b.hand[0]; upgraded.level = 1
        self.b.bloom_member(upgraded, 'Center')
        self.attach(self.b, upgraded)
        expected = [upgraded, *upgraded.onTopOf, *upgraded.attached]
        self.performance(100); self.attack()
        self.assertIsNone(self.b.zones['Center'])
        self.assertTrue(all(c in self.b.archive for c in expected))
        self.assertTrue(all(not c.onstage and not c.attached and not c.onTopOf for c in expected))
        self.assertEqual(self.g.current_player_id, 'B')
        check_invariants(self.g, original)

    def test_defender_chooses_life_target_then_attacker_resumes(self):
        self.performance(100)
        life = self.b.life[0]
        self.attack()
        self.assertFalse(life.faceDown)
        self.assertEqual(self.g.legal_actions('A'), [])
        self.rejected(dict(type='end_performance'), pid='A')
        self.rejected(dict(type='attach_life', zone='Center'), pid='B')
        self.apply('attach_life', pid='B', zone='Back1')
        self.assertIn(life, self.b.zones['Back1'].attached)
        self.assertEqual(len(self.b.life), 4)
        self.assertEqual(self.g.current_player_id, 'A')
        self.assertEqual(self.g.turn_phase, TurnPhase.PERFORMANCE)
        self.assertIsNone(self.b.zones['Center'])

    def test_buzz_consumes_two_separate_life_choices(self):
        self.target.buzz = True
        self.performance(100); self.attack()
        self.apply('attach_life', pid='B', zone='Back1')
        self.assertEqual(self.g.current_player_id, 'B')
        self.assertEqual(self.g.pending_choice['remaining'], 1)
        self.apply('attach_life', pid='B', zone='Back1')
        self.assertEqual(len(self.b.life), 3)
        self.assertEqual(self.g.current_player_id, 'A')

    def test_last_life_transfer_ends_match_immediately(self):
        self.b.archive.extend(self.b.life[1:]); del self.b.life[1:]
        self.performance(100); self.attack()
        self.apply('attach_life', pid='B', zone='Back1')
        self.assertTrue(self.g.game_over)
        self.assertEqual(self.g.winner, 'A')
        self.assertIn('Life', self.g.end_reason)
        self.assertIsNone(self.g.pending_choice)
        self.assertEqual(self.g.legal_actions('A'), [])

    def test_last_stage_member_loss_precedes_life_choice(self):
        self.b.down_member('Back1')
        self.performance(100); self.attack()
        self.assertTrue(self.g.game_over)
        self.assertIn('Stage collapse', self.g.end_reason)
        self.assertEqual(len(self.b.life), 5)
        self.assertIsNone(self.g.pending_choice)

    def test_reset_readies_then_returns_collab_rested(self):
        self.a.move_member('Back1', 'Collab')
        collab = self.a.zones['Collab']
        self.center.rest(); collab.rest()
        self.g.turn_phase = TurnPhase.RESET
        self.apply('reset_step')
        self.assertFalse(self.center.rested)
        self.assertIsNone(self.a.zones['Collab'])
        self.assertIs(self.a.zones['Back1'], collab)
        self.assertTrue(collab.rested)
        self.assertEqual(self.g.turn_phase, TurnPhase.DRAW)

    def test_reset_requires_center_choice_before_draw(self):
        self.a.move_member('Center', 'Back2')
        self.g.turn_phase = TurnPhase.RESET
        self.apply('reset_step')
        self.rejected(dict(type='draw_step'))
        self.apply('promote_center', zone='Back2')
        self.assertIs(self.a.zones['Center'], self.center)
        self.assertEqual(self.g.turn_phase, TurnPhase.DRAW)

    def test_end_promotes_ready_back_before_rested(self):
        self.a.move_member('Center', 'Back2'); self.center.rest()
        self.g.turn_phase = TurnPhase.END
        self.assertEqual(self.actions('promote_center'), [dict(type='promote_center', zone='Back1')])
        self.rejected(dict(type='promote_center', zone='Back2'))
        self.rejected(dict(type='end_turn'))
        self.apply('promote_center', zone='Back1'); self.apply('end_turn')
        self.assertEqual(self.g.active_player.player_id, 'B')

    def test_end_may_promote_rested_when_no_ready_back(self):
        self.a.move_member('Center', 'Back2')
        self.center.rest(); self.a.zones['Back1'].rest()
        self.g.turn_phase = TurnPhase.END
        self.apply('promote_center', zone='Back2')
        self.assertTrue(self.a.zones['Center'].rested)

    def test_end_does_not_promote_collab_if_no_back(self):
        self.a.down_member('Center'); self.a.move_member('Back1', 'Collab')
        self.g.turn_phase = TurnPhase.END
        self.apply('end_turn')
        self.assertIsNone(self.a.zones['Center'])
        self.assertIsNotNone(self.a.zones['Collab'])

    def test_both_first_resets_skipped_only_starting_first_attack_skipped(self):
        g = finish_setup(new_game())
        for pid in ('A', 'B'):
            self.assertEqual(g.turn_phase, TurnPhase.DRAW)
            g.apply_action(pid, dict(type='draw_step'))
            g.apply_action(pid, dict(type='reveal_cheer'))
            g.apply_action(pid, dict(type='attach_cheer', zone='Center'))
            g.apply_action(pid, dict(type='end_main'))
            self.assertEqual(g.turn_phase, TurnPhase.END if pid == 'A' else TurnPhase.PERFORMANCE)
            if pid == 'B':
                g.apply_action(pid, dict(type='end_performance'))
            g.apply_action(pid, dict(type='end_turn'))
        self.assertEqual(g.current_turn, 3)
        self.assertEqual(g.turn_phase, TurnPhase.RESET)
        self.assertFalse(g.player_a.first_turn or g.player_b.first_turn)

    def test_turn_change_clears_all_per_turn_permissions(self):
        self.g.collab_used = self.g.baton_used = True
        self.g.entered_this_turn.add(self.center.id)
        self.g.attacked_members.add(self.center.id)
        self.g.attacked_zones.add('Center')
        self.center.bloomed_this_turn = True
        self.g.turn_phase = TurnPhase.END
        self.apply('end_turn')
        self.assertFalse(self.g.collab_used or self.g.baton_used or self.g.entered_this_turn
                         or self.g.attacked_members or self.g.attacked_zones or self.center.bloomed_this_turn)

    def test_disabled_skills_rejected_without_mutation(self):
        for kind in ('play_support', 'oshi_skill', 'sp_oshi_skill', 'activate_skill'):
            self.rejected(dict(type=kind), error=NotImplementedError)

    def test_observation_public_combat_fields_are_detached(self):
        view = self.g.observation_for('B')
        member = view['players']['A']['zones']['Center']
        self.assertEqual(member['hp'], 100)
        self.assertIsNone(member['card_id'])
        member['arts'][0]['damage'] = 999
        member['name'].append('changed')
        self.assertEqual(self.center.arts[0]['damage'], 40)
        self.assertNotIn('changed', self.center.name)

    def test_basic_mode_rejects_support_deck_before_shuffle(self):
        g = new_game(); g.player_b.deck[0].cardType = 'Support'
        before = pickle.dumps(g)
        with self.assertRaisesRegex(ValueError, 'Support'):
            g.start()
        self.assertEqual(before, pickle.dumps(g))

    def test_unknown_rules_profile_and_metadata_are_rejected(self):
        with self.assertRaises(ValueError):
            Game(self.a, self.b, rules_mode='official')
        for field, value in (('cost', 'X'), ('damage', '?')):
            g = new_game()
            art = dict(cost='W', damage=10); art[field] = value
            g.player_a.deck[0].arts = {0: art}
            before = pickle.dumps(g)
            with self.assertRaises(ValueError):
                g.start()
            self.assertEqual(before, pickle.dumps(g))

    def test_players_cannot_share_card_instances(self):
        g = new_game(); g.player_b.deck[0] = g.player_a.deck[0]
        before = pickle.dumps(g)
        with self.assertRaisesRegex(ValueError, 'share physical'):
            g.start()
        self.assertEqual(before, pickle.dumps(g))

    def test_life_reveal_exposes_only_top_card_and_detaches_choice(self):
        self.b.life[0].number = 'REVEALED-LIFE'
        self.b.life[1].number = 'HIDDEN-LIFE'
        self.performance(100); self.attack()
        view = self.g.observation_for('A')
        self.assertEqual(view['pending_choice']['card_number'], 'REVEALED-LIFE')
        self.assertNotIn('HIDDEN-LIFE', repr(view))
        view['pending_choice']['remaining'] = 99
        self.assertEqual(self.g.pending_choice['remaining'], 1)

    def test_buzz_last_life_loses_without_impossible_second_choice(self):
        self.target.buzz = True
        self.b.archive.extend(self.b.life[1:]); del self.b.life[1:]
        self.performance(100); self.attack()
        self.apply('attach_life', pid='B', zone='Back1')
        self.assertTrue(self.g.game_over)
        self.assertIsNone(self.g.pending_choice)

    def test_extra_action_fields_and_bool_card_id_rejected(self):
        self.rejected(dict(type='end_main', ignore_restrictions=True))
        self.rejected(dict(type='deploy', card_id=True, zone='Back2'))

    def test_attacks_cannot_repeat_or_continue_after_game_over(self):
        self.performance(20); self.attack()
        self.rejected(dict(type='attack', source='Center', art_index=0, target='Center'))
        self.b.down_member('Back1')
        self.g.attacked_zones.clear(); self.g.attacked_members.clear()
        self.center.arts[0]['damage'] = 100
        self.attack()
        self.rejected(dict(type='end_turn'), error=NotImplementedError)

    def test_empty_center_has_no_automatic_attack_target_in_back(self):
        self.b.move_member('Center', 'Back2')
        self.performance()
        self.assertEqual(self.actions('attack'), [])
        self.apply('end_performance')
        self.assertEqual(self.g.turn_phase, TurnPhase.END)


class FullMatchTests(unittest.TestCase):
    def test_real_deck_seed_42_replays_to_genuine_life_victory(self):
        first, events1 = run_match(42, verbose=False)
        second, events2 = run_match(42, verbose=False)
        self.assertEqual(first, second)
        self.assertEqual(events1, events2)
        self.assertEqual(first['winner'], 'A')
        self.assertIn('Life depleted', first['reason'])
        self.assertGreater(first['turns'], 2)
        for kind in ('member_bloomed', 'member_deployed', 'collab', 'attack', 'member_down',
                     'life_attached', 'center_promoted', 'reset_completed', 'game_over'):
            self.assertGreater(first['event_counts'][kind], 0)

    def test_verbose_console_reaches_winner_and_prints_names(self):
        output = io.StringIO()
        with redirect_stdout(output):
            summary, _ = run_match(42, verbose=True)
        self.assertIn('Amane Kanata', output.getvalue())
        self.assertIn('MATCH COMPLETE: winner A', output.getvalue())
        self.assertIn('PASS: 14162 invariant checks', output.getvalue())
        self.assertEqual(summary['winner'], 'A')

    def test_action_limit_is_failure_never_a_fake_winner(self):
        with self.assertRaisesRegex(RuntimeError, 'INCOMPLETE'):
            run_match(42, verbose=False, max_actions=5)


if __name__ == '__main__':
    unittest.main()
