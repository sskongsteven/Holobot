"""JSON adapter, instance isolation, privacy and setup-boundary regressions."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import pickle
import tempfile
import unittest
from unittest.mock import patch

from engine.basic_rules import can_pay_art
from engine.card import Card
from engine.catalog import CardCatalog, CatalogError, DEFAULT_DATA_DIR, read_json
from engine.deck_validator import validate_and_prepare_deck
from engine.game import Game, GamePhase
from engine.validation import check_invariants, inventory, physical_cards
from examples.demo_start01_setup import make_game, run_preview, choose_setup_action
from examples.demo_basic_match import run_match


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.cards = read_json(DEFAULT_DATA_DIR / 'cards.json')
        self.effects = read_json(DEFAULT_DATA_DIR / 'effects.json')
        self.catalog = CardCatalog(self.cards, self.effects)
        self.deck = read_json(DEFAULT_DATA_DIR / 'decks/start01_sora.json')

    def test_exact_deck_counts_and_original_quantity_roundtrip(self):
        self.assertEqual(len(self.catalog.card_ids), 23)
        self.assertEqual(len(self.catalog.effect_ids), 25)
        for name in ('sora', 'azki'):
            d = self.catalog.load_deck(DEFAULT_DATA_DIR / 'decks' / f'start01_{name}.json')
            original = read_json(DEFAULT_DATA_DIR / 'reference' / f'start01_{name}.source.json')
            expanded = self.catalog.expand_deck(d)
            self.assertEqual(expanded['oshi'], original['oshi'][0])
            for key, source_key in [('deck', 'deck'), ('cheer', 'cheerDeck')]:
                self.assertEqual(expanded[key], [row[0] for row in original[source_key] for _ in range(row[1])])
            o, main, cheers, valid, _ = validate_and_prepare_deck(d, catalog=self.catalog)
            self.assertTrue(valid)
            self.assertEqual((len(main), len(cheers)), (50, 20))
            self.assertEqual(Counter(c.cardType for c in main), {'Holomem': 34, 'Support': 16})
            self.assertEqual(Counter(c.cheer_color for c in cheers), {'White': 10, 'Green': 10})
            self.assertEqual(len({c.id for c in [o, *main, *cheers]}), 71)

    def test_runtime_stats_costs_special_types_and_oshi(self):
        def make(cid): return Card(cid, 1, raw_data=self.catalog.raw_card(cid))
        sora = make('hSD01-006')
        azki = make('hSD01-011')
        self.assertEqual((sora.hp, sora.level, sora.buzz), (240, 1, True))
        self.assertEqual((sora.arts[1]['damage'], sora.arts[1]['cost']), (60, 'WGN'))
        self.assertEqual((azki.arts[1]['damage'], azki.arts[1]['cost']), (100, 'GGN'))
        self.assertEqual((azki.arts[1]['advantage'], azki.arts[1]['advantageAmount']), ('Blue', 50))
        self.assertEqual(make('hSD01-010').arts[0]['cost'], 'GN')
        self.assertEqual(make('hSD01-013').arts[0]['cost'], 'NN')
        self.assertEqual(make('hSD01-014').arts[0]['cost'], 'WG')
        self.assertEqual(make('hSD01-013').color, ['White', 'Green'])
        self.assertEqual(make('hSD01-014').level, -1)
        self.assertEqual((make('hSD01-001').life, make('hSD01-002').life), (5, 6))
        self.assertEqual((make('hSD01-001').skill_cost, make('hSD01-001').spskill_cost), (1, 2))
        self.assertEqual((make('hSD01-002').skill_cost, make('hSD01-002').spskill_cost), (3, 3))
        self.assertTrue(make('hSD01-016').limited)
        self.assertFalse(make('hSD01-018').limited)
        self.assertEqual(make('hSD01-016').supportType, 'Staff')

    def test_mixed_color_cost_works_with_existing_cost_engine(self):
        member = Card('hSD01-006', 1, raw_data=self.catalog.raw_card('hSD01-006'))
        for i, cid in enumerate(['hY01-001', 'hY02-001', 'hY01-001'], 2):
            member.attach(Card(cid, i, raw_data=self.catalog.raw_card(cid)))
        self.assertTrue(can_pay_art(member, member.arts[1]['cost']))
        member.attached[1].cheer_color = 'White'
        self.assertFalse(can_pay_art(member, member.arts[1]['cost']))

    def test_catalogue_and_instances_do_not_share_mutable_metadata(self):
        raw = self.catalog.raw_card('hSD01-006')
        a, b = Card('hSD01-006', 1, raw_data=raw), Card('hSD01-006', 2, raw_data=raw)
        a.name.append('changed')
        a.arts[1]['effect_ids'].clear()
        a.effects[0]['text_ja'] = 'changed'
        a.effect_definitions.clear()
        self.assertEqual(b.name, ['ときのそら'])
        self.assertTrue(b.arts[1]['effect_ids'])
        self.assertNotEqual(b.effects[0]['text_ja'], 'changed')
        self.assertEqual(raw, self.catalog.raw_card('hSD01-006'))
        self.cards['cards']['hSD01-006']['hp'] = 1
        self.assertEqual(self.catalog.definition('hSD01-006')['hp'], 240)

    def test_two_players_and_repeated_loads_have_distinct_cards(self):
        g, _ = make_game()
        other, _ = make_game()
        all_cards = physical_cards(g.player_a) + physical_cards(g.player_b) + physical_cards(other.player_a)
        self.assertEqual(len(all_cards), 213)
        self.assertEqual(len({id(c) for c in all_cards}), 213)
        g.player_a.deck[0].damage = 40
        self.assertEqual(g.player_b.deck[0].damage, 0)

    def test_explicit_catalogue_never_reads_legacy_database(self):
        with patch('engine.card.get_card_raw_data', side_effect=AssertionError('legacy lookup')), \
             patch('engine.deck_validator.get_card_raw_data', side_effect=AssertionError('legacy lookup')):
            g, _ = make_game()
            g.start()

    def test_effect_metadata_is_preserved_for_all_card_types(self):
        for cid in self.catalog.card_ids:
            c = Card(cid, 1, raw_data=self.catalog.raw_card(cid))
            self.assertEqual(c.effect_ids, self.catalog.definition(cid)['effect_ids'])
            self.assertTrue(all(e['implementation_status'] == 'not_implemented' for e in c.effect_definitions))
        report = self.catalog.readiness()
        self.assertEqual(report['implemented_effects'], 0)
        self.assertFalse(report['full_gameplay_ready'])
        self.assertEqual(len(report['pending_effect_ids']), 25)

    def test_duplicate_json_keys_and_missing_files_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'duplicate.json'
            p.write_text('{"x": 1, "x": 2}')
            with self.assertRaisesRegex(CatalogError, 'Duplicate'):
                read_json(p)
            with self.assertRaises(CatalogError):
                CardCatalog.load(tmp)

    def test_versions_datasets_and_unimplemented_contract_checked(self):
        cases = [lambda c, e: c.update(schema_version='2.0.0'),
                 lambda c, e: e.update(dataset_id='different'),
                 lambda c, e: e.update(execution_ready=True),
                 lambda c, e: next(iter(e['effects'].values())).update(implementation_status='implemented'),
                 lambda c, e: next(iter(e['effects'].values())).update(handler_id='fake')]
        for mutate in cases:
            with self.subTest(mutate=mutate):
                cards, effects = deepcopy(self.cards), deepcopy(self.effects)
                mutate(cards, effects)
                with self.assertRaises(CatalogError):
                    CardCatalog(cards, effects)

    def test_bad_numbers_colors_levels_costs_and_ids_rejected(self):
        cases = [('hp', True), ('hp', '60'), ('hp', 0), ('colors', ['unknown']),
                 ('bloom_level', '3rd'), ('baton_pass_cost', -1), ('effect_ids', ['missing']),
                 ('card_id', 'wrong'), ('card_type', 'unknown')]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                cards = deepcopy(self.cards)
                cards['cards']['hSD01-003'][field] = value
                with self.assertRaises(CatalogError):
                    CardCatalog(cards, self.effects)
        for field, value in [('base_damage', True), ('cost', [{'color': 'white', 'amount': -1}]),
                             ('cost', [{'color': 'white', 'amount': True}]),
                             ('effect_ids', ['hSD01-001.oshi'])]:
            cards = deepcopy(self.cards)
            cards['cards']['hSD01-006']['arts'][0][field] = value
            with self.assertRaises(CatalogError):
                CardCatalog(cards, self.effects)

    def test_foreign_or_unlinked_effect_rejected(self):
        effects = deepcopy(self.effects)
        effects['effects']['hSD01-001.oshi']['card_id'] = 'hSD01-002'
        with self.assertRaises(CatalogError):
            CardCatalog(self.cards, effects)
        cards = deepcopy(self.cards)
        cards['cards']['hSD01-001']['effect_ids'].remove('hSD01-001.oshi')
        with self.assertRaises(CatalogError):
            CardCatalog(cards, self.effects)
        cards = deepcopy(self.cards)
        card = cards['cards']['hSD01-006']
        card['arts'][0]['effect_ids'] = card['arts'][1]['effect_ids']
        card['arts'][1]['effect_ids'] = []
        with self.assertRaises(CatalogError):
            CardCatalog(cards, self.effects)

    def test_bad_deck_quantities_and_references_fail_before_card_creation(self):
        for field, value in [('quantity', True), ('quantity', '4'), ('quantity', 0),
                             ('quantity', 5), ('quantity', 3), ('card_id', 'missing'),
                             ('card_id', 'hY01-001'), ('source_selector', False)]:
            d = deepcopy(self.deck)
            d['main_deck'][0][field] = value
            with self.subTest(field=field, value=value), patch('engine.deck_validator.Card') as create:
                original = deepcopy(d)
                result = validate_and_prepare_deck(d, catalog=self.catalog)
                self.assertFalse(result[3])
                self.assertEqual(result[:3], (None, [], []))
                self.assertEqual(d, original)
                create.assert_not_called()

    def test_duplicate_rows_wrong_oshi_and_cheer_zone_rejected(self):
        cases = []
        d = deepcopy(self.deck); d['main_deck'].append(deepcopy(d['main_deck'][0])); cases.append(d)
        d = deepcopy(self.deck); d['oshi']['card_id'] = 'hSD01-003'; cases.append(d)
        d = deepcopy(self.deck); d['cheer_deck'][0]['card_id'] = 'hSD01-003'; cases.append(d)
        for d in cases:
            with self.assertRaises(CatalogError):
                self.catalog.expand_deck(d)


class SetupPreviewTests(unittest.TestCase):
    @staticmethod
    def finish(g):
        original = inventory(g)
        g.start()
        for _ in range(200):
            check_invariants(g, original)
            if g.game_over or g.phase == GamePhase.FIRST_TURN_PENDING:
                return g
            pid = g.current_player_id
            g.apply_action(pid, choose_setup_action(g.observation_for(pid), g.legal_actions(pid)))
        raise AssertionError('Setup did not finish')

    def test_setup_boundary_has_no_winner_no_actions_and_correct_life(self):
        g = self.finish(make_game()[0])
        self.assertEqual(g.phase, GamePhase.FIRST_TURN_PENDING)
        self.assertFalse(g.game_over)
        self.assertIsNone(g.winner)
        self.assertIsNone(g.turn_phase)
        self.assertEqual(g.current_turn, 0)
        self.assertEqual((len(g.player_a.life), len(g.player_b.life)), (5, 6))
        self.assertTrue(g.observation_for('A')['at_implementation_boundary'])
        for pid in g.players:
            self.assertEqual(g.legal_actions(pid), [])

    def test_boundary_rejects_turn_support_and_skill_actions_atomically(self):
        g = self.finish(make_game()[0])
        for kind in ('draw_step', 'play_support', 'oshi_skill', 'sp_oshi_skill', 'end_turn'):
            before = pickle.dumps(g)
            with self.assertRaises(NotImplementedError):
                g.apply_action('A', {'type': kind})
            self.assertEqual(pickle.dumps(g), before)

    def test_basic_still_rejects_exact_support_decks_before_shuffle(self):
        preview, _ = make_game()
        g = Game(preview.player_a, preview.player_b, seed=42)
        before = pickle.dumps(g)
        with self.assertRaisesRegex(ValueError, 'Support'):
            g.start()
        self.assertEqual(pickle.dumps(g), before)

    def test_invalid_second_player_rejected_without_partial_start(self):
        g, _ = make_game()
        g.player_b.deck[0].hp = -1
        before = pickle.dumps(g)
        with self.assertRaises(ValueError):
            g.start()
        self.assertEqual(pickle.dumps(g), before)

    def test_support_cannot_be_placed_as_center_atomically(self):
        g, _ = make_game()
        g.start()
        while g.phase != GamePhase.CENTER:
            pid = g.current_player_id
            g.apply_action(pid, choose_setup_action(g.observation_for(pid), g.legal_actions(pid)))
        pid = g.current_player_id
        # Arrange a known Support in hand to exercise illegal-action validation.
        side = g.players[pid]
        support = next(c for c in side.deck if c.cardType == 'Support')
        side.deck.remove(support); side.hand.append(support)
        before = pickle.dumps(g)
        with self.assertRaises(ValueError):
            g.apply_action(pid, {'type': 'choose_center', 'card_id': support.id})
        self.assertEqual(pickle.dumps(g), before)

    def test_opponent_hidden_information_and_detached_views(self):
        g = self.finish(make_game()[0])
        view = g.observation_for('A')
        opponent = view['players']['B']
        self.assertIsNone(opponent['hand'])
        for zone in ('deck', 'cheer_deck', 'life', 'holopower'):
            self.assertNotIn(zone, opponent)
        opponent['zones']['Center']['name'].append('changed')
        self.assertNotIn('changed', g.player_b.zones['Center'].name)
        # Forced mulligan reveals are allowed public events; no other event
        # contains private hand lists or hidden deck/Life order.
        for event in g.public_events:
            for field in ('hand', 'deck', 'life', 'cheer_deck', 'holopower'):
                self.assertNotIn(field, event)
            if 'cards' in event:
                self.assertEqual(event['type'], 'forced_mulligan_reveal')

    def test_seed_42_46_42_replays_identically(self):
        first = run_preview(42)
        other = run_preview(46)
        replay = run_preview(42)
        self.assertEqual(first, replay)
        self.assertNotEqual(first[1], other[1])

    def test_twenty_seeds_complete_setup(self):
        for seed in range(20):
            with self.subTest(seed=seed):
                summary, _ = run_preview(seed)
                self.assertTrue(summary['setup_complete'])
                self.assertFalse(summary['full_match_played'])
                self.assertIsNone(summary['winner'])

    def test_legacy_match_result_unchanged_after_loading_start01(self):
        run_preview(42)
        summary, _ = run_match(42, verbose=False)
        self.assertEqual((summary['winner'], summary['turns'], summary['actions']), ('A', 23, 274))
        self.assertEqual(summary['action_sha256'], '5e11c7011dbce93870a8436c870fa0c44b8a1754b6bca4e274f807e1876fe72c')


if __name__ == '__main__':
    unittest.main()
