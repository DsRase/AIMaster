import json
import tempfile
import unittest
from pathlib import Path
from aimaster.domain.errors import AIMasterError
from aimaster.domain.rules import RulesCatalog


class RulesTests(unittest.TestCase):
    def setUp(self):
        self.rules = RulesCatalog()
        self.version = self.rules.version

    def test_pinned_local_rule_and_version(self):
        result = self.rules.lookup(self.version, 'attack')
        self.assertEqual(result['origin'], 'official')
        self.assertEqual(result['license'], 'CC-BY-4.0')
        with self.assertRaises(AIMasterError):
            self.rules.lookup('srd-5.1', 'attack')

    def test_srd_budget_and_homebrew(self):
        result = self.rules.assess(self.version, [1, 1, 1, 1], [
            {'edition': self.version, 'origin': 'homebrew', 'xp': 200, 'hp': 12, 'armor_class': 13, 'abilities': dict.fromkeys(('str', 'dex', 'con', 'int', 'wis', 'cha'), 10), 'attacks': [{'name': 'Claw', 'attack_bonus': 3, 'average_damage': 4}]}])
        self.assertEqual(result['thresholds'], {'low': 200, 'moderate': 300, 'high': 400})
        self.assertEqual(result['difficulty'], 'low')
        self.assertTrue(result['homebrew_checked'])
        with self.assertRaises(AIMasterError):
            self.rules.assess(self.version, [1], [{'edition': self.version, 'origin': 'homebrew', 'xp': 200}])
        with self.assertRaises(AIMasterError):
            self.rules.assess(self.version, [1], [{'edition': 'srd-5.1', 'origin': 'official', 'xp': 50}])

    def test_next_turn_wraps_round(self):
        self.assertEqual(self.rules.resolve(self.version, 'next_turn', order=['a', 'b'], current_index=1, **{'round': 2}),
                         {'order': ['a', 'b'], 'current_index': 0, 'round': 3, 'combatant': 'a'})
        with self.assertRaises(AIMasterError):
            self.rules.resolve(self.version, 'next_turn', order=['a', 'a'], current_index=0, **{'round': 1})

    def test_combat_and_resources(self):
        self.assertTrue(self.rules.resolve(self.version, 'attack', roll=20, modifier=0, armor_class=30)['hit'])
        self.assertFalse(self.rules.resolve(self.version, 'attack', roll=1, modifier=100, armor_class=10)['hit'])
        self.assertEqual(self.rules.resolve(self.version, 'damage', hp=10, temporary_hp=3, amount=5), {'hp': 8, 'temporary_hp': 0})
        self.assertEqual(self.rules.resolve(self.version, 'heal', hp=8, max_hp=10, amount=9), {'hp': 10})
        with self.assertRaises(AIMasterError):
            self.rules.resolve(self.version, 'resource', current=1, maximum=3, delta=-2)
        with self.assertRaises(AIMasterError):
            self.rules.resolve(self.version, 'spell')


class InstalledPackTests(unittest.TestCase):
    def test_new_default_keeps_pinned_content_and_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'data').mkdir()
            metadata = {'edition': '2024', 'source': 'Synthetic test source', 'source_url': 'https://example.test',
                        'license': 'test-only', 'origin': 'community'}
            packs = {}
            for version, text in [('old', 'old content'), ('new', 'new content')]:
                packs[version] = {**metadata, 'file': f'data/{version}.json'}
                (root / 'data' / f'{version}.json').write_text(json.dumps([
                    {'kind': 'rule', 'name': 'Attack', 'content': text}
                ]))
            (root / 'manifest.json').write_text(json.dumps({'default_version': 'new', 'packs': packs}))
            catalog = RulesCatalog(root)
            self.assertEqual(catalog.version, 'new')
            self.assertEqual(catalog.lookup('old', 'attack')['results'][0]['content'], 'old content')
            self.assertEqual(catalog.lookup('new', 'attack')['results'][0]['content'], 'new content')
            self.assertEqual(catalog.lookup('old', 'attack')['source'], 'Synthetic test source')
            self.assertTrue(catalog.resolve('old', 'attack', roll=20, modifier=0, armor_class=30)['hit'])
            self.assertEqual(catalog.assess('new', [1], [{'edition': 'new', 'origin': 'official', 'xp': 50}])['version'], 'new')
            packs['old']['edition'] = '2014'
            (root / 'manifest.json').write_text(json.dumps({'default_version': 'new', 'packs': packs}))
            with self.assertRaises(AIMasterError):
                RulesCatalog(root).lookup('old', 'attack')
            packs['old']['edition'] = '2024'
            packs['old']['file'] = '../outside.json'
            (root / 'manifest.json').write_text(json.dumps({'default_version': 'new', 'packs': packs}))
            with self.assertRaises(AIMasterError):
                RulesCatalog(root).lookup('old', 'attack')


def test_full_reference_is_searchable_with_page_provenance():
    catalog = RulesCatalog()
    result = catalog.lookup(catalog.version, 'Counterspell')
    assert any('Counterspell' in entry['content'] and '#page=' in entry['url']
               for entry in result['results'] if 'page' in entry)
    with unittest.TestCase().assertRaises(AIMasterError):
        catalog.lookup(catalog.version, 'no_such_rule_zaq')
