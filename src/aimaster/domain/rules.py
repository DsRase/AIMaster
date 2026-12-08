"""Small, pinned SRD 5.2.1 rules index and deterministic calculations."""
import json
import re
from pathlib import Path

from aimaster.domain.errors import AIMasterError

_BUDGETS = [(50,75,100),(100,150,200),(150,225,400),(250,375,500),
            (500,750,1100),(600,1000,1400),(750,1300,1700),(1000,1700,2100),
            (1300,2000,2600),(1600,2300,3100),(1900,2900,4100),(2200,3700,4700),
            (2600,4200,5400),(2900,4900,6200),(3300,5400,7800),(3800,6100,9800),
            (4500,7200,11700),(5000,8700,14200),(5500,10700,17200),(6400,13200,22000)]


def _integer(value, name, minimum=None, maximum=None):
    if type(value) is not int or (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise AIMasterError('invalid_input', f'Invalid {name}')
    return value


class RulesCatalog:
    def __init__(self, root=None):
        self.root = (Path(root) if root else Path(__file__).resolve().parents[3] / 'rules').resolve()
        self.manifest = json.loads((self.root / 'manifest.json').read_text(encoding='utf-8'))
        self.version = self.manifest.get('default_version')
        self.packs = self.manifest.get('packs', {})
        self._documents = {}
        self._version(self.version)

    def _version(self, version):
        if not isinstance(version, str) or not isinstance(self.packs, dict) or version not in self.packs:
            raise AIMasterError('rules_version_unavailable', f'Rules version {version!r} is unavailable')
        pack = self.packs[version]
        if not isinstance(pack, dict) or pack.get('edition') != '2024':
            raise AIMasterError('unsupported_rule', f'Rules edition for {version!r} is unsupported')
        if any(not isinstance(pack.get(key), str) or not pack[key] for key in ('file', 'source', 'source_url', 'license', 'origin')):
            raise AIMasterError('rules_version_unavailable', f'Rules metadata for {version!r} is incomplete')
        path = (self.root / pack['file']).resolve()
        if not path.is_relative_to(self.root / 'data') or not path.is_file():
            raise AIMasterError('rules_version_unavailable', f'Rules data for {version!r} is unavailable')
        return pack, path

    def _excerpts(self, version, pack, query):
        file = pack.get('reference_file')
        if not file:
            return []
        if version not in self._documents:
            path = (self.root / file).resolve()
            if not path.is_relative_to(self.root / 'data') or not path.is_file():
                raise AIMasterError('rules_version_unavailable', 'Rules reference pages are unavailable')
            pages = json.loads(path.read_text(encoding='utf-8'))
            self._documents[version] = [(n, body, ' '.join(body.casefold().split())) for n, body in pages.items()]
        phrase = ' '.join(query.casefold().split())
        if len(phrase) < 3:
            return []
        pattern = re.compile(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)')
        candidates = []
        for number, body, normalized in self._documents[version]:
            hits = len(pattern.findall(normalized))
            if hits:
                heading = int(any(line.strip().casefold() == phrase for line in body.splitlines()))
                candidates.append((-heading, -hits, int(number), body))
        return [
            {'kind': 'rule', 'name': f'SRD page {number}', 'page': number,
             'content': body, 'url': f"{pack['document_url']}#page={number}"}
            for _, _, number, body in sorted(candidates)[:3]
        ]

    def lookup(self, version, query, kind='rule'):
        pack, path = self._version(version)
        if not isinstance(query, str) or not query.strip() or not isinstance(kind, str):
            raise AIMasterError('invalid_input', 'A query and kind are required')
        entries = json.loads(path.read_text(encoding='utf-8'))
        query = query.strip().casefold()
        matches = [e for e in entries if e['kind'] == kind and query in e['name'].casefold()]
        if kind == 'rule':
            matches = matches[:3] + self._excerpts(version, pack, query)
        if not matches:
            raise AIMasterError('reference_unavailable', 'No matching bundled reference')
        return {'version': version, 'edition': pack['edition'], 'origin': pack['origin'],
                'source': pack['source'], 'source_url': pack['source_url'],
                'license': pack['license'], 'results': matches}

    def assess(self, version, party_levels, foes):
        self._version(version)
        if not isinstance(party_levels, list) or not party_levels or len(party_levels) > 100:
            raise AIMasterError('invalid_input', 'Party levels must be a nonempty list')
        for level in party_levels:
            _integer(level, 'party level', 1, 20)
        if not isinstance(foes, list) or not foes or len(foes) > 100:
            raise AIMasterError('invalid_input', 'Foes must be a nonempty list')
        total = 0
        for foe in foes:
            if not isinstance(foe, dict) or foe.get('edition') != version or foe.get('origin') not in ('official', 'community', 'homebrew'):
                raise AIMasterError('invalid_input', 'Each foe needs the pinned edition and a valid origin')
            total += _integer(foe.get('xp'), 'foe XP', 0)
            if foe['origin'] == 'homebrew':
                _integer(foe.get('hp'), 'homebrew hit points', 1, 10000)
                _integer(foe.get('armor_class'), 'homebrew armor class', 1, 30)
                abilities = foe.get('abilities')
                if not isinstance(abilities, dict) or set(abilities) != {'str', 'dex', 'con', 'int', 'wis', 'cha'}:
                    raise AIMasterError('invalid_input', 'Homebrew needs six ability scores')
                for score in abilities.values():
                    _integer(score, 'ability score', 1, 30)
                attacks = foe.get('attacks')
                if not isinstance(attacks, list) or not attacks or len(attacks) > 20:
                    raise AIMasterError('invalid_input', 'Homebrew needs at least one attack')
                for attack in attacks:
                    if not isinstance(attack, dict) or not isinstance(attack.get('name'), str) or not attack['name'].strip():
                        raise AIMasterError('invalid_input', 'Invalid homebrew attack')
                    _integer(attack.get('attack_bonus'), 'attack bonus', -20, 30)
                    _integer(attack.get('average_damage'), 'average damage', 0, 1000)
        thresholds = dict(zip(('low', 'moderate', 'high'),
                              (sum(_BUDGETS[level - 1][i] for level in party_levels) for i in range(3))))
        difficulty = ('below_low' if total < thresholds['low'] else 'low' if total < thresholds['moderate']
                      else 'moderate' if total < thresholds['high'] else 'high' if total == thresholds['high'] else 'above_high')
        return {'version': version, 'party_levels': party_levels, 'party_size': len(party_levels),
                'total_xp': total, 'thresholds': thresholds, 'difficulty': difficulty,
                'homebrew_checked': any(foe['origin'] == 'homebrew' for foe in foes),
                'guidance': 'XP budgets are guidance; review abilities, resources, terrain and creature numbers. Homebrew statistics were validated for completeness and bounds, but supplied XP and balance are not independently certified.'}

    def resolve(self, version, action, **kwargs):
        self._version(version)
        if action == 'next_turn':
            order = kwargs.get('order')
            if (not isinstance(order, list) or not order or len(order) > 100
                    or any(not isinstance(member, str) or not member.strip() for member in order)
                    or len(set(order)) != len(order)):
                raise AIMasterError('invalid_input', 'Turn order must contain unique combatant IDs')
            index = _integer(kwargs.get('current_index'), 'turn index', 0, len(order) - 1)
            round_number = _integer(kwargs.get('round'), 'round', 1)
            index = (index + 1) % len(order)
            return {'order': order, 'current_index': index, 'round': round_number + (index == 0), 'combatant': order[index]}
        if action in ('initiative', 'attack'):
            roll = _integer(kwargs.get('roll'), 'd20 roll', 1, 20)
            modifier = _integer(kwargs.get('modifier'), 'modifier')
            result = {'total': roll + modifier}
            if action == 'attack':
                ac = _integer(kwargs.get('armor_class'), 'armor class', 0)
                result.update(hit=roll == 20 or (roll != 1 and result['total'] >= ac), critical=roll == 20)
            return result
        if action == 'damage':
            hp = _integer(kwargs.get('hp'), 'hit points', 0)
            amount = _integer(kwargs.get('amount'), 'damage', 0)
            temporary = _integer(kwargs.get('temporary_hp', 0), 'temporary hit points', 0)
            return {'hp': max(0, hp - max(0, amount - temporary)), 'temporary_hp': max(0, temporary - amount)}
        if action == 'heal':
            maximum = _integer(kwargs.get('max_hp'), 'maximum hit points', 0)
            hp = _integer(kwargs.get('hp'), 'hit points', 0, maximum)
            return {'hp': min(maximum, hp + _integer(kwargs.get('amount'), 'healing', 0))}
        if action == 'resource':
            maximum = _integer(kwargs.get('maximum'), 'maximum', 0)
            current = _integer(kwargs.get('current'), 'current', 0, maximum)
            result = current + _integer(kwargs.get('delta'), 'delta')
            if not 0 <= result <= maximum:
                raise AIMasterError('invalid_input', 'Resource change exceeds bounds')
            return {'current': result}
        raise AIMasterError('unsupported_rule', f'Unsupported action: {action}')
