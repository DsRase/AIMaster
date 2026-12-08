import fcntl
import os
import re
import shutil
import sqlite3
import tempfile
import uuid
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def database_lock(path, exclusive=False):
    """Hold a shared application lock or fail if exclusive maintenance cannot start."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path) + '.lock', 'a+b') as lock:
        fcntl.flock(lock, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)


def _validate(path):
    with closing(_readonly(path)) as db:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('Database integrity check failed')
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version not in (1, 2):
            raise ValueError('Unsupported database schema version')
        required = {
            'campaigns': {'id', 'title', 'preferences', 'rules_version', 'phase', 'revision', 'plan'},
            'participants': {'id', 'campaign_id'},
            'characters': {'id', 'campaign_id', 'participant_id', 'name', 'class'},
            'balances': {'campaign_id', 'character_id', 'kind', 'name', 'quantity'},
            'scenes': {'id', 'campaign_id', 'content', 'current'},
            'events': {'id', 'campaign_id', 'kind', 'content', 'protected'},
            'snapshots': {'id', 'campaign_id', 'kind', 'name', 'content'},
            'writes': {'scope', 'write_id', 'fingerprint', 'result'},
            'character_stats': {'character_id', 'level', 'max_hp'},
            'combat_turns': {'campaign_id', 'content'},
            'foe_state': {'snapshot_id', 'hp', 'temporary_hp'},
        }
        if version == 2:
            required['character_stats'].add('sheet')
        for table, columns in required.items():
            if not columns.issubset({row[1] for row in db.execute(f'PRAGMA table_info({table})')}):
                raise ValueError('Incomplete database schema')
        if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('Database has invalid references')


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _copy(source, destination):
    with closing(_readonly(source)) as src, closing(sqlite3.connect(destination)) as dst:
        src.backup(dst)
    _validate(destination)
    with open(destination, 'rb') as file:
        os.fsync(file.fileno())


def _backup(path):
    directory = path.parent / 'backups'
    directory.mkdir(exist_ok=True)
    _sync_dir(path.parent)
    backup_id = uuid.uuid4().hex
    destination = directory / (backup_id + '.sqlite3')
    try:
        _copy(path, destination)
        _sync_dir(directory)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return backup_id


def backup(path):
    path = Path(path)
    with database_lock(path):
        return _backup(path)


def _preserve_corrupt(path):
    directory = path.parent / 'backups'
    directory.mkdir(exist_ok=True)
    _sync_dir(path.parent)
    destination = directory / (uuid.uuid4().hex + '.corrupt')
    try:
        with open(path, 'rb') as source, open(destination, 'xb') as target:
            shutil.copyfileobj(source, target)
            target.flush()
            os.fsync(target.fileno())
        _sync_dir(directory)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def restore(path, backup_id):
    path = Path(path)
    if not re.fullmatch(r'[0-9a-f]{32}', backup_id):
        raise ValueError('Invalid backup ID')
    source = path.parent / 'backups' / (backup_id + '.sqlite3')
    with database_lock(path, exclusive=True):
        if any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
            raise ValueError('Database has SQLite sidecars; close all clients and recover it first')
        _validate(source)
        if path.exists():
            try:
                _validate(path)
            except (sqlite3.DatabaseError, ValueError):
                _preserve_corrupt(path)
            else:
                _backup(path)
        fd, temp = tempfile.mkstemp(prefix='.restore-', dir=path.parent)
        os.close(fd)
        try:
            _copy(source, temp)
            os.replace(temp, path)
            _sync_dir(path.parent)
        finally:
            Path(temp).unlink(missing_ok=True)
