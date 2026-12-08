import json
import sqlite3

import pytest
from pydantic import ValidationError

from aimaster.adapters.mcp.server import invoke
from aimaster.application.store import Store
from aimaster.domain.errors import AIMasterError


PREFERENCES = {'length': 'short', 'difficulty': 'normal', 'genre': 'fantasy', 'setting': 'forest', 'character_name': 'Ari', 'class': 'fighter', 'humor': 'low'}


def test_retry_restart_scope_and_rollback(tmp_path):
    path = tmp_path / 'state.sqlite3'
    store = Store(str(path), random_below=lambda n: 6)
    create = {'title': 'First', 'preferences': PREFERENCES, 'write_id': 'create'}
    campaign = invoke(store, 'campaign.create', create)
    cid = campaign['campaign_id']
    assert invoke(store, 'campaign.create', create) == campaign
    roll = {'campaign_id': cid, 'expected_revision': 0, 'write_id': 'roll', 'count': 1, 'sides': 20, 'modifier': 2}
    result = invoke(store, 'dice.roll', roll)
    assert result['total'] == 9
    assert invoke(store, 'dice.roll', roll) == result
    with pytest.raises(AIMasterError, match='stale'):
        invoke(store, 'character.create', {'campaign_id': cid, 'expected_revision': 0, 'write_id': 'character', 'name': 'Ari', 'class_name': 'fighter', 'level': 1, 'max_hp': 10})
    assert invoke(store, 'campaign.load', {'campaign_id': cid})['revision'] == 1
    character = invoke(store, 'character.create', {'campaign_id': cid, 'expected_revision': 1, 'write_id': 'character', 'name': 'Ari', 'class_name': 'fighter', 'level': 1, 'max_hp': 10})
    with pytest.raises(AIMasterError, match='negative'):
        invoke(store, 'inventory.adjust', {'campaign_id': cid, 'expected_revision': 2, 'write_id': 'bad', 'character_id': character['character_id'], 'name': 'rope', 'delta': -1})
    assert invoke(store, 'campaign.load', {'campaign_id': cid})['revision'] == 2
    second = invoke(store, 'campaign.create', {'title': 'Second', 'preferences': PREFERENCES, 'write_id': 'create2'})
    with pytest.raises(AIMasterError, match='not found'):
        invoke(store, 'character.read', {'campaign_id': second['campaign_id'], 'character_id': character['character_id']})
    store.close()
    store = Store(str(path))
    loaded = invoke(store, 'campaign.load', {'campaign_id': cid})
    assert loaded['events'][0]['content']['total'] == result['total']
    assert loaded['characters'][0]['name'] == 'Ari'
    store.close()


def test_invalid_input_and_preparation_rollback(tmp_path):
    store = Store(str(tmp_path / 'state.sqlite3'))
    campaign = invoke(store, 'campaign.create', {'title': 'First', 'preferences': PREFERENCES, 'write_id': 'create'})
    cid = campaign['campaign_id']
    with pytest.raises(ValidationError):
        invoke(store, 'dice.roll', {'campaign_id': cid, 'expected_revision': 0, 'write_id': 'r', 'count': 0, 'sides': 20})
    invoke(store, 'campaign.save_preparation', {'campaign_id': cid, 'expected_revision': 0, 'write_id': 'p', 'plan': {'goal': 'secret'}})
    with pytest.raises(AIMasterError, match='Plan requires'):
        invoke(store, 'campaign.mark_ready', {'campaign_id': cid, 'expected_revision': 1, 'write_id': 'ready'})
    public = invoke(store, 'campaign.load', {'campaign_id': cid})
    assert 'secret' not in json.dumps(public)
    assert public['revision'] == 1
    store.close()


def test_two_characters_in_relational_fixture_without_multiplayer_api(tmp_path):
    store = Store(str(tmp_path / 'state.sqlite3'))
    campaign = invoke(store, 'campaign.create', {'title': 'First', 'preferences': PREFERENCES, 'write_id': 'create'})
    cid = campaign['campaign_id']
    invoke(store, 'character.create', {'campaign_id': cid, 'expected_revision': 0, 'write_id': 'first', 'name': 'Ari', 'class_name': 'fighter', 'level': 1, 'max_hp': 10})
    with pytest.raises(AIMasterError, match='one playable character'):
        invoke(store, 'character.create', {'campaign_id': cid, 'expected_revision': 1, 'write_id': 'second', 'name': 'Bo', 'class_name': 'wizard', 'level': 1, 'max_hp': 6})
    store.db.execute('INSERT INTO participants VALUES (?,?)', ('participant-2', cid))
    store.db.execute('INSERT INTO characters VALUES (?,?,?,?,?)', ('character-2', cid, 'participant-2', 'Bo', 'wizard'))
    assert len(invoke(store, 'campaign.load', {'campaign_id': cid})['characters']) == 2
    store.close()


def test_audited_mechanics_and_turn_survive_restart(tmp_path):
    path = tmp_path / 'state.sqlite3'
    store = Store(str(path), random_below=lambda n: 3)
    cid = invoke(store, 'campaign.create', {'title': 'First', 'preferences': PREFERENCES, 'write_id': 'create'})['campaign_id']
    character = invoke(store, 'character.create', {'campaign_id': cid, 'expected_revision': 0, 'write_id': 'char', 'name': 'Ari', 'class_name': 'fighter', 'level': 1, 'max_hp': 10})['character_id']
    roll = invoke(store, 'dice.roll', {'campaign_id': cid, 'expected_revision': 1, 'write_id': 'roll', 'count': 1, 'sides': 6, 'modifier': 0})
    request = {'campaign_id': cid, 'expected_revision': 2, 'write_id': 'damage', 'character_id': character, 'action': 'damage', 'roll_event_id': roll['event_id']}
    applied = invoke(store, 'mechanics.apply', request)
    assert applied['hp'] == 6
    assert invoke(store, 'mechanics.apply', request) == applied
    initiative = invoke(store, 'dice.roll', {'campaign_id': cid, 'expected_revision': 3, 'write_id': 'initiative-roll', 'count': 1, 'sides': 20, 'modifier': 1})
    invoke(store, 'mechanics.apply', {'campaign_id': cid, 'expected_revision': 4, 'write_id': 'initiative', 'character_id': character, 'action': 'initiative', 'roll_event_id': initiative['event_id']})
    # Isolate combat in this fixture; the MCP journey covers valid lifecycle transitions.
    store.db.execute("UPDATE campaigns SET phase='active' WHERE id=?", (cid,))
    turn = invoke(store, 'combat.advance', {'campaign_id': cid, 'expected_revision': 5, 'write_id': 'turn', 'order': [character]})
    assert turn['round'] == 1
    store.close()
    store = Store(str(path))
    current = invoke(store, 'character.read', {'campaign_id': cid, 'character_id': character})
    assert next(item['quantity'] for item in current['balances'] if item['name'] == 'hp') == 6
    turn = invoke(store, 'combat.advance', {'campaign_id': cid, 'expected_revision': 6, 'write_id': 'turn2', 'order': [character]})
    assert turn['round'] == 2
    store.close()


def test_recap_pages_preserve_events_and_compact_flavor(tmp_path):
    store = Store(str(tmp_path / 'history.sqlite3'))
    cid = invoke(store, 'campaign.create', {'title': 'Long', 'preferences': PREFERENCES, 'write_id': 'create'})['campaign_id']
    store.db.execute("UPDATE campaigns SET phase='active' WHERE id=?", (cid,))
    rev = 0

    def write(tool, **args):
        nonlocal rev
        reply = invoke(store, tool, dict(campaign_id=cid, expected_revision=rev, write_id=f'w{rev}', **args))
        rev = reply['revision']

    for i in range(55):
        write('scene.checkpoint', scene={'id': i}, summary=f'Trail {i}', unresolved=['bell'])
    write('scene.flavor', summary='The pine is green.')
    write('recap.compact', summary='The trail ends at the sea.', unresolved=[])
    page = invoke(store, 'recap.read', {'campaign_id': cid, 'limit': 50})
    assert len(page['events']) == 50 and page['events'][0]['content']['summary'] == 'Trail 0'
    rest = invoke(store, 'recap.read', {'campaign_id': cid, 'after': page['next_cursor']})
    assert len(rest['events']) == 6 and rest['next_cursor'] is None
    assert rest['events'][-1]['content']['unresolved'] == ['bell']
    assert all(event['kind'] != 'flavor' for event in rest['events'])
    store.close()


def test_stale_second_connection_cannot_mutate(tmp_path):
    path = str(tmp_path / 'race.sqlite3')
    primary, secondary = Store(path), Store(path)
    cid = invoke(primary, 'campaign.create', dict(title='Race', preferences=PREFERENCES, write_id='c'))['campaign_id']
    draft = dict(campaign_id=cid, expected_revision=0, count=1, sides=6)
    first = invoke(primary, 'dice.roll', dict(draft, write_id='one'))
    with pytest.raises(AIMasterError, match='stale'):
        invoke(secondary, 'dice.roll', dict(draft, write_id='two'))
    assert invoke(secondary, 'dice.roll', dict(draft, write_id='one')) == first
    assert len(invoke(secondary, 'campaign.load', {'campaign_id': cid})['events']) == 1
    primary.close()
    secondary.close()


def test_reference_cache_respects_campaign_and_older_flag(tmp_path, monkeypatch):
    s = Store(str(tmp_path / 'refs.sqlite3'))
    seen = []
    def lookup(version, query, kind, accept_older):
        seen.append((version, query, kind, accept_older))
        return {'result': [{'name': query}]}
    monkeypatch.setattr(s.sources, 'resolve', lookup)
    ids = [invoke(s, 'campaign.create', dict(title=str(i), preferences=PREFERENCES, write_id=f'create{i}'))['campaign_id']
           for i in range(2)]
    def query(cid, rev, older=False):
        return invoke(s, 'references.resolve', dict(campaign_id=cid, expected_revision=rev, write_id=f'r{rev}',
                      query='Skeleton', kind='creature', accept_older=older))
    first = query(ids[0], 0)
    assert query(ids[0], 1)['snapshot_id'] == first['snapshot_id']
    with pytest.raises(AIMasterError, match='only the 2024 edition'):
        query(ids[0], 2, True)
    assert query(ids[1], 0)['snapshot_id'] != first['snapshot_id']
    assert len(seen) == 2
    s.close()


def test_encounters_assessed_separately_and_bad_link_rolls_back(tmp_path):
    from examples.reference_client import example_ally, example_sheet

    store = Store(str(tmp_path / 'encounters.sqlite3'))
    created = invoke(store, 'campaign.create', dict(title='Two fights', preferences=PREFERENCES, write_id='create'))
    cid, version = created['campaign_id'], created['rules_version']
    def write(operation, revision, **args):
        return invoke(store, operation, dict(campaign_id=cid, expected_revision=revision, write_id=f'{operation}-{revision}', **args))
    write('character.create', 0, name='Ari', class_name='fighter', level=1, max_hp=10, sheet=example_sheet(attack=True))
    scenes = [{'id': 'quay'}, {'id': 'stairs'}]
    foes = [dict(id=str(n), name=f'Guard {n}', origin='homebrew', edition=version, source='fixture',
                 xp=50, hp=4, armor_class=12, abilities=dict.fromkeys(('str','dex','con','int','wis','cha'),10),
                 attacks=[dict(name='Slam', attack_bonus=1, average_damage=2)], sheet=example_sheet(attack=True)) for n in (1, 2)]
    plan = dict(goal='Ring bell', start='Quay', development='Climb', twists=['A locked door'],
                climax='Reach top', endings=['Ring or retreat'], scenes=scenes, characters=[example_ally(version)],
                foes=foes, items=[], opening_scene=scenes[0], party_levels=[1],
                encounters=[{'scene_id': 'quay', 'foe_ids': ['1']}, {'scene_id': 'invalid', 'foe_ids': ['2']}])
    write('campaign.save_preparation', 1, plan=plan)
    with pytest.raises(AIMasterError, match='prepared scene'):
        write('campaign.mark_ready', 2)
    assert store.load(cid)['scene'] is None and store.load(cid)['revision'] == 2
    plan['encounters'][1]['scene_id'] = 'stairs'
    write('campaign.save_preparation', 2, plan=plan)
    result = write('campaign.mark_ready', 3)
    assert [fight['total_xp'] for fight in result['encounter_assessments']] == [50, 50]
    store.close()


def test_character_sheet_checks_and_saves(tmp_path):
    path = tmp_path / 'sheet.sqlite3'
    store = Store(str(path), random_below=lambda n: 9)
    cid = invoke(store, 'campaign.create', {'title': 'Session', 'preferences': PREFERENCES, 'write_id': 'create'})['campaign_id']

    def write(operation, revision, **args):
        return invoke(store, operation, dict(args, campaign_id=cid, expected_revision=revision, write_id=operation+str(revision)))

    hero = write('character.create', 0, name='Ari', class_name='fighter', level=1, max_hp=10)['character_id']
    store.db.execute("UPDATE campaigns SET phase='active' WHERE id=?", (cid,))
    lock = dict(character_id=hero, tool='thieves_tools', dc=15)
    with pytest.raises(AIMasterError, match='Save the character sheet'):
        write('character.check', 1, **lock)
    sheet = dict(abilities={'str': 8, 'dex': 17, 'con': 14, 'int': 12, 'wis': 13, 'cha': 10},
                 skills=['stealth'], expertise=['stealth'], saving_throws=['dex'], tools=['thieves_tools'],
                 species='Human', background='Criminal', size='Medium', speed_ft=30, hit_die=8,
                 languages=['Common'], features=[], armor_training=[], weapon_proficiencies=[])
    write('character.set_sheet', 1, character_id=hero, sheet=sheet)
    with pytest.raises(AIMasterError, match='does not possess'):
        write('character.check', 2, **lock)
    write('inventory.adjust', 2, character_id=hero, name='thieves_tools', delta=1)
    result = write('character.check', 3, **lock)
    assert (result['faces'], result['modifier'], result['total'], result['success']) == ([10], 5, 15, True)
    assert write('character.check', 3, **lock) == result
    assert write('character.check', 4, character_id=hero, skill='stealth', dc=18)['total'] == 17
    assert write('character.check', 5, character_id=hero, kind='save', ability='dex', dc=15)['success']
    assert len(write('character.check', 6, character_id=hero, kind='save', ability='dex', dc=15, advantage=True)['faces']) == 2
    assert len(write('character.check', 7, character_id=hero, kind='save', ability='dex', dc=15, advantage=True, disadvantage=True)['faces']) == 1
    store.close()
    store = Store(str(path))
    data = invoke(store, 'campaign.load', {'campaign_id': cid})
    assert data['characters'][0]['sheet']['abilities']['dex'] == 17
    assert len([e for e in data['events'] if e['kind'] == 'dice']) == 5
    store.close()
