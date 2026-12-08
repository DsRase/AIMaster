"""Verify the documented MCP stdio entry point, using a disposable campaign."""
import argparse
import json
import os
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
PREFERENCES = dict(length='short', difficulty='normal', genre='fantasy', setting='coast',
                   character_name='Ari', humor='low', **{'class': 'fighter'})


async def call(session, name, arguments):
    response = await session.call_tool(name, arguments)
    result = json.loads(response.content[0].text)
    if response.isError or not result['ok']:
        raise RuntimeError(f'{name}: {result.get("error")}')
    return result['result']


class Journey:
    def __init__(self, session, campaign_id, revision):
        self.session = session
        self.id = campaign_id
        self.revision = revision

    async def write(self, tool, **arguments):
        reply = await call(self.session, tool, dict(campaign_id=self.id, expected_revision=self.revision,
                                                    write_id=os.urandom(16).hex(), **arguments))
        assert reply['revision'] == self.revision + 1
        self.revision = reply['revision']
        return reply

    async def read(self, name, **arguments):
        return await call(self.session, name, dict(campaign_id=self.id, **arguments))


def example_sheet(*, attack=False):
    return dict(abilities=dict.fromkeys(('str','dex','con','int','wis','cha'),10),
                species='Human', background='Sailor', alignment='Neutral', xp=0, size='Medium',
                speed_ft=30, hit_die=10, saving_throws=['str','con'], skills=['athletics'],
                expertise=[], tools=[], languages=['Common'], features=[], equipment=[],
                armor_training=['Light armor'], weapon_proficiencies=['Simple weapons'],
                attacks=[dict(name='Slam', description='A shove with a wooden shield.', attack_bonus=2,
                              damage='1 bludgeoning', damage_type='bludgeoning', damage_count=0,
                              damage_modifier=1)] if attack else [])


def example_ally(version):
    return dict(id='keeper', name='Keeper', origin='homebrew', edition=version,
                source='AIMaster smoke fixture', hp=4, armor_class=10, sheet=example_sheet())


def sample_plan(version):
    opening = {'id': 'quay', 'description': 'A lantern swings over the quay.'}
    foe = dict(id='guardian', name='Salt Guardian', origin='homebrew', edition=version,
               source='AIMaster smoke fixture', xp=25, hp=2, armor_class=1,
               abilities=dict.fromkeys(('str', 'dex', 'con', 'int', 'wis', 'cha'), 10),
               attacks=[dict(name='Slam', attack_bonus=0, average_damage=1)], sheet=example_sheet(attack=True))
    return dict(goal='Recover the signal bell', start='A silent port', development='Search the quay',
                twists=['SECRET: the keeper hid the bell'], climax='Reach the lighthouse',
                endings=['Bell restored', 'Port evacuated'], scenes=[opening],
                characters=[example_ally(version)], foes=[foe],
                items=[dict(id='rope', name='Rope', origin='homebrew', edition=version,
                            source='AIMaster smoke fixture')], opening_scene=opening, party_levels=[1])


async def prepare_and_play(session, language):
    listing = await session.list_tools()
    names = {tool.name for tool in listing.tools}
    assert {'campaign.create', 'campaign.load', 'dice.roll', 'combat.attack', 'asset.read'} <= names
    created = await call(session, 'campaign.create', {'title': 'Проверка кампании' if language == 'ru' else 'MCP smoke', 'preferences': PREFERENCES,
                                                      'write_id': os.urandom(16).hex()})
    j = Journey(session, created['campaign_id'], created['revision'])
    hero = await j.write('character.create', name='Ari', class_name='fighter', level=1, max_hp=10, armor_class=14, sheet=example_sheet(attack=True))
    await j.write('campaign.save_preparation', plan=sample_plan(created['rules_version']))
    await j.write('campaign.mark_ready')
    assert (await j.read('campaign.load'))['scene']['content']['id'] == 'quay'
    await j.write('campaign.transition', phase='active')
    char = hero['character_id']
    await j.write('inventory.adjust', character_id=char, name='Rope', delta=2, description='Secures gear and helps with climbing.')
    private = await j.read('campaign.read_preparation')
    foe = next(a['id'] for a in private['assets'] if a['kind'] == 'foes')
    assert (await j.read('asset.read', asset_id=foe))['state']['hp'] == 2
    ally = next(a['id'] for a in private['assets'] if a['kind'] == 'characters')
    assert (await j.read('character.read', character_id=ally))['derived']['skills']['athletics'] == 2
    report = await session.call_tool('character.render_sheet', {'campaign_id':j.id,'character_id':char,'language':language})
    assert not report.isError and report.content[1].resource.mimeType == 'text/html'
    assert '<html' in report.content[1].resource.text
    hidden = await j.write('character.check', character_id=char, skill='perception', dc=15, hidden=True)
    public = await j.read('campaign.load')
    assert not any(e['id'] in (hidden['event_id'], hidden['roll_event_id']) for e in public['events'])
    order = []
    for target, modifier in ((char, 0), (foe, 0)):
        roll = await j.write('dice.roll', count=1, sides=20, modifier=modifier)
        applied = await j.write('mechanics.apply', character_id=target, action='initiative', roll_event_id=roll['event_id'])
        order.append((target, applied['total']))
    turns = [a for a, _ in sorted(order, key=lambda row: row[1], reverse=True)]
    turn = await j.write('combat.advance', order=turns)
    if turn['combatant'] != char:
        await j.write('combat.advance', order=turns)
    attack_roll = await j.write('dice.roll', count=1, sides=20, modifier=2)
    attack = await j.write('combat.attack', attacker_id=char, target_id=foe,
                           attack_roll_event_id=attack_roll['event_id'], attack_name='Slam')
    assert attack['hp'] == (1 if attack['hit'] else 2)
    await j.write('combat.end', summary='The party leaves the quay.')
    await j.write('scene.checkpoint', scene={'id': 'lighthouse', 'description': 'Ступени уходят в туман.' if language == 'ru' else 'Stairs disappear into fog.'},
                  summary='The lighthouse is reached.', unresolved=['find the bell'])
    await j.write('campaign.transition', phase='paused')
    return j.id, j.revision, attack_roll


async def resume(session, state, language):
    cid, revision, roll = state
    j = Journey(session, cid, revision)
    loaded = await j.read('campaign.load')
    assert loaded['phase'] == 'paused' and loaded['revision'] == revision
    assert loaded['scene']['content']['id'] == 'lighthouse' and loaded['unresolved'] == ['find the bell']
    if language == 'ru':
        assert loaded['title'] == 'Проверка кампании' and loaded['scene']['content']['description'] == 'Ступени уходят в туман.'
    assert {'kind': 'inventory', 'name': 'Rope', 'quantity': 2} in loaded['characters'][0]['balances']
    assert any(event['id'] == roll['event_id'] and event['content']['total'] == roll['total']
               for event in loaded['events'])
    assert 'SECRET' not in json.dumps(await j.read('recap.read'))
    await j.write('campaign.transition', phase='active')
    await j.write('campaign.transition', phase='finished')
    assert (await j.read('campaign.load'))['phase'] == 'finished'
    print(json.dumps({'campaign_id': cid, 'restored_revision': revision, 'phase': 'finished'}))


async def main(local, project, language):
    if local:
        params = StdioServerParameters(command=sys.executable, args=['-m', 'aimaster.adapters.mcp'], env=dict(os.environ))
    else:
        params = StdioServerParameters(command='docker', args=['compose', '--project-directory', str(ROOT),
                                      '-p', project, 'run', '--rm', '--no-deps', '-T', 'mcp'])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            state = await prepare_and_play(session, language)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            await resume(session, state, language)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--local', action='store_true', help='Developer-only fallback; set AIMASTER_DB to a disposable file')
    parser.add_argument('--project', default='aimaster-smoke', help='Isolated Docker Compose project for the smoke test')
    parser.add_argument('--language', choices=['en', 'ru'], default='en')
    opts = parser.parse_args()
    anyio.run(main, opts.local, opts.project, opts.language)
