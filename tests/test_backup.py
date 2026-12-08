import sqlite3

import pytest

from aimaster.adapters.sqlite.maintenance import backup, restore
from aimaster.adapters.sqlite.database import SCHEMA
from aimaster.application.store import Store


@pytest.fixture
def database(tmp_path):
    path = tmp_path / 'campaigns.sqlite3'
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA + '\nPRAGMA user_version=1;')
        db.execute("INSERT INTO campaigns VALUES ('c', 'First', '{}', 'pinned-version', 'draft', 0, NULL)")
    return path


def title_and_pin(path):
    with sqlite3.connect(path) as db:
        return db.execute('SELECT title, rules_version FROM campaigns').fetchone()


def test_backup_restore_preserves_campaign_and_rules_pin(database):
    backup_id = backup(database)
    with sqlite3.connect(database) as db:
        db.execute("UPDATE campaigns SET title='Changed', rules_version='new-version'")
    restore(database, backup_id)
    assert title_and_pin(database) == ('First', 'pinned-version')
    assert len(list((database.parent / 'backups').glob('*.sqlite3'))) == 2


def test_corrupt_backup_does_not_change_live_database(database):
    backup_id = backup(database)
    (database.parent / 'backups' / (backup_id + '.sqlite3')).write_bytes(b'corrupt')
    before = database.read_bytes()
    with pytest.raises((sqlite3.DatabaseError, ValueError)):
        restore(database, backup_id)
    assert database.read_bytes() == before


def test_active_store_lock_rejects_restore(database):
    backup_id = backup(database)
    store = Store(database)
    try:
        with pytest.raises(BlockingIOError):
            restore(database, backup_id)
    finally:
        store.close()


def test_incompatible_version_is_rejected(database):
    backup_id = backup(database)
    snapshot = database.parent / 'backups' / (backup_id + '.sqlite3')
    with sqlite3.connect(snapshot) as db:
        db.execute('PRAGMA user_version=3')
    before = database.read_bytes()
    with pytest.raises(ValueError, match='schema version'):
        restore(database, backup_id)
    assert database.read_bytes() == before


def test_restore_rejects_paths(database):
    with pytest.raises(ValueError, match='backup ID'):
        restore(database, '../elsewhere')


def test_restore_missing_database(database):
    backup_id = backup(database)
    database.unlink()
    restore(database, backup_id)
    assert title_and_pin(database) == ('First', 'pinned-version')


def test_restore_preserves_corrupted_current_database(database):
    backup_id = backup(database)
    damaged = b'broken database contents'
    database.write_bytes(damaged)
    restore(database, backup_id)
    assert title_and_pin(database) == ('First', 'pinned-version')
    copies = list((database.parent / 'backups').glob('*.corrupt'))
    assert len(copies) == 1
    assert copies[0].read_bytes() == damaged
