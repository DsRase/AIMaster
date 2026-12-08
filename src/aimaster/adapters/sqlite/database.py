import sqlite3
from pathlib import Path

from aimaster.adapters.sqlite.maintenance import database_lock
from aimaster.domain.errors import AIMasterError

SCHEMA = '''
CREATE TABLE campaigns(id TEXT PRIMARY KEY, title TEXT NOT NULL, preferences TEXT NOT NULL, rules_version TEXT NOT NULL, phase TEXT NOT NULL, revision INTEGER NOT NULL, plan TEXT);
CREATE TABLE participants(id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id));
CREATE TABLE characters(id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), participant_id TEXT NOT NULL REFERENCES participants(id), name TEXT NOT NULL, class TEXT NOT NULL);
CREATE TABLE character_stats(character_id TEXT PRIMARY KEY REFERENCES characters(id), level INTEGER NOT NULL, max_hp INTEGER NOT NULL, armor_class INTEGER NOT NULL DEFAULT 10);
CREATE TABLE foe_state(snapshot_id TEXT PRIMARY KEY REFERENCES snapshots(id), hp INTEGER NOT NULL, temporary_hp INTEGER NOT NULL DEFAULT 0);
CREATE TABLE combat_turns(campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id), content TEXT NOT NULL);
CREATE TABLE balances(campaign_id TEXT NOT NULL REFERENCES campaigns(id), character_id TEXT NOT NULL REFERENCES characters(id), kind TEXT NOT NULL, name TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity >= 0), PRIMARY KEY(campaign_id, character_id, kind, name));
CREATE TABLE scenes(id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), content TEXT NOT NULL, current INTEGER NOT NULL DEFAULT 0);
CREATE TABLE events(id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), kind TEXT NOT NULL, content TEXT NOT NULL, protected INTEGER NOT NULL DEFAULT 1);
CREATE TABLE snapshots(id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), kind TEXT NOT NULL, name TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE writes(scope TEXT NOT NULL, write_id TEXT NOT NULL, fingerprint TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(scope, write_id));
'''


class SQLiteDatabase:
    """SQLite connection, schema admission and lifecycle for a single tool process."""

    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = database_lock(path)
        self.lock.__enter__()
        connection = None
        try:
            connection = sqlite3.connect(path, timeout=5, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute('BEGIN IMMEDIATE')
            version = connection.execute('PRAGMA user_version').fetchone()[0]
            if version > 2:
                raise AIMasterError('schema_newer', 'Database schema is newer than this application')
            if version == 0:
                for statement in SCHEMA.split(';'):
                    if statement.strip():
                        connection.execute(statement)
            if version < 2:
                connection.execute('ALTER TABLE character_stats ADD COLUMN sheet TEXT')
                connection.execute('PRAGMA user_version=2')
            connection.execute('COMMIT')
        except BaseException:
            if connection is not None:
                connection.close()
            self.lock.__exit__(None, None, None)
            raise
        self.connection = connection

    def close(self):
        try:
            self.connection.close()
        finally:
            self.lock.__exit__(None, None, None)
