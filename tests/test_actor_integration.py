from pathlib import Path

import pytest

from aimaster.adapters.mcp.server import invoke
from aimaster.application.store import Store
from aimaster.domain.errors import AIMasterError
from examples.reference_client import PREFERENCES, example_sheet, sample_plan


def test_actor_readiness_privacy_and_render_regeneration(tmp_path):
    store = Store(tmp_path / 'sandbox.sqlite3', random_below=lambda n: 9)
    created = invoke(store, 'campaign.create', {'title':'New test','preferences':PREFERENCES,'write_id':'create'})
    cid = created['campaign_id']

    def write(op, rev, **kw):
        return invoke(store, op, dict(kw,campaign_id=cid,expected_revision=rev,write_id=f'{op}-{rev}'))

    char = write('character.create', 0, name='Ari', class_name='fighter', level=1, max_hp=10)['character_id']
    plan = sample_plan(created['rules_version'])
    write('campaign.save_preparation', 1, plan=plan)
    with pytest.raises(AIMasterError, match='full player sheet'):
        write('campaign.mark_ready', 2)
    write('character.set_sheet',2,character_id=char,sheet=example_sheet())
    del plan['characters'][0]['sheet']
    write('campaign.save_preparation',3,plan=plan)
    with pytest.raises(AIMasterError, match='ally, neutral and foe'):
        write('campaign.mark_ready',4)
    plan['characters'][0]['sheet'] = example_sheet()
    write('campaign.save_preparation',4,plan=plan)
    write('campaign.mark_ready',5)
    write('campaign.transition',6,phase='active')
    char_args = dict(campaign_id=cid,character_id=char,language='ru')
    first = invoke(store,'character.render_sheet',char_args)
    assert Path(first['path']).read_text() == first['html']
    write('inventory.adjust',7,character_id=char,name='Rope',delta=1,description='A line used for climbing.')
    second = invoke(store,'character.render_sheet',char_args)
    assert first['path'] != second['path'] and not Path(first['path']).exists()
    assert 'A line used for climbing.' in second['html']
    npc = write('creature.save',8,role='ally',name='Guide',hp=8,armor_class=12,sheet=example_sheet(),
                source='test fixture',origin='homebrew')['character_id']
    hidden = write('character.check',9,character_id=npc,skill='athletics',dc=12,hidden=True)
    assert hidden['success'] and hidden['modifier'] == 2
    public = store.load(cid)
    assert {e['id'] for e in public['events']}.isdisjoint((hidden['event_id'],hidden['roll_event_id']))
    assert all(c['id'] != npc for c in public['characters'])
    assert not any(e['kind'].startswith('private') for e in store.recap(cid)['events'])
    store.close()
