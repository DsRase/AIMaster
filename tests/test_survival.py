import pytest

from aimaster.adapters.mcp.server import invoke
from aimaster.application.store import Store
from aimaster.domain.errors import AIMasterError


def setup(path, rolls):
    store = Store(str(path), random_below=lambda n: next(rolls) - 1)
    campaign = invoke(store, 'campaign.create', {'title': 'Last chance', 'write_id': 'create', 'preferences':
        {'length': 'short', 'difficulty': 'normal', 'genre': 'fantasy', 'setting': 'forest',
         'character_name': 'Test', 'class': 'fighter', 'humor': 'low'}})
    cid = campaign['campaign_id']
    hero = invoke(store, 'character.create', {'campaign_id': cid, 'expected_revision': 0, 'write_id': 'hero',
                  'name': 'Test', 'class_name': 'fighter', 'level': 1, 'max_hp': 10})['character_id']
    store.db.execute("UPDATE campaigns SET phase='active' WHERE id=?", (cid,))
    return store, cid, hero


def save(store, cid, hero, write_id, revision):
    return store.write('character.death_save', {'campaign_id': cid, 'character_id': hero,
                        'write_id': write_id, 'expected_revision': revision}, store.death_save)


def hp(store, cid, hero, value):
    old = store.combatant(cid, hero)['hp']
    store.db.execute("UPDATE balances SET quantity=? WHERE campaign_id=? AND character_id=? AND kind='resource' AND name='hp'",
                     (value, cid, hero))
    return store.after_hp_change(cid, hero, old, value)


def test_one_success_stabilizes_and_next_drop_is_permanent(tmp_path):
    path = tmp_path / 'last-chance.sqlite'
    store, cid, hero = setup(path, iter([1, 10]))
    assert hp(store, cid, hero, 0)['status'] == 'dying'
    assert save(store, cid, hero, 'first', 1)['failures'] == 1
    assert save(store, cid, hero, 'second', 2)['status'] == 'stable'
    assert save(store, cid, hero, 'second', 2)['status'] == 'stable'
    with pytest.raises(AIMasterError, match='chance remaining'):
        save(store, cid, hero, 'third', 3)
    store.close()
    store = Store(str(path))
    assert hp(store, cid, hero, 2)['used']
    assert hp(store, cid, hero, 0)['status'] == 'dead'
    with pytest.raises(AIMasterError, match='permanently dead'):
        store.require_living(cid, hero)
    store.close()


def test_three_failed_saves_end_the_episode(tmp_path):
    store, cid, hero = setup(tmp_path / 'fail.sqlite', iter([1, 2, 9]))
    hp(store, cid, hero, 0)
    for i in range(3):
        result = save(store, cid, hero, f'fail-{i}', i + 1)
        assert not result['success']
        assert result['attempts'] == result['failures'] == i + 1
    assert result['status'] == 'dead'
    store.close()


def test_massive_damage_spares_no_death_save(tmp_path):
    store, cid, hero = setup(tmp_path / 'massive.sqlite', iter([]))
    assert store.after_hp_change(cid, hero, 10, 0, damage=20, max_hp=10)['status'] == 'dead'
    with pytest.raises(AIMasterError, match='permanently dead'):
        save(store, cid, hero, 'impossible', 1)
    store.close()
