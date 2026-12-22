# -*- coding: utf-8 -*-
"""A memory of release 3.1 becomes one of this release, and nothing in it is lost.

It starts from the empty memory of 3.1 (fixtures/release-3.1.sql), filled with invented rows in every table. With
SOUNDING_TEST_V31=FILE it is also done with the published template of 3.1 itself, code included."""
import json
import os
import shutil
import sqlite3
import sys

import harness as h

REAL = os.environ.get('SOUNDING_TEST_V31')


def fill(path):
    """Invented rows in every table, some of them awkward: an unknown type, a hash that is missing, a table of my own."""
    c = sqlite3.connect(path)
    c.execute('PRAGMA journal_mode = WAL')
    day = '2026-03-0%d 08:00:00'
    for n in range(1, 8):
        c.execute("INSERT INTO shards (shard_id, canonical_name, shard_type, summary, full_content, attributes_json, status, "
                  "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)", (
                      's%d' % n, 'okapi-%d' % n, ('LESSON', 'lesson', 'PERSON', 'RECIPE', 'DREAM', 'PREFERENCE', 'DECISION')[n - 1],
                      'Okapi gate, view %d' % n, 'It squeaks, kůň %d' % n, json.dumps({'n': n}),
                      'DEPRECATED' if n == 7 else 'ACTIVE', day % n, day % n))
        c.execute("INSERT INTO shard_federations (shard_id, federation_id) VALUES (?, 'fed-claude-knowledge')", ('s%d' % n,))
    c.execute("UPDATE shards SET content_hash = 'abc', prev_content_hash = 'def', modified_by = 'elsewhere' WHERE shard_id = 's1'")
    for sql in (
            "INSERT INTO embeddings (embedding_id, shard_id, vector) VALUES ('emb_s1', 's1', zeroblob(1536))",
            "INSERT INTO shard_relationships (relationship_id, source_shard_id, target_shard_id, relation_type) VALUES ('r', 's1', 's2', 'NEAR')",
            "INSERT INTO shard_aliases (alias_id, shard_id, alias_text) VALUES ('al', 's3', 'Quince')",
            "INSERT INTO session_crystallizations (session_id, started_at, summary, mood_valence) VALUES ('se', '2026-03-01', 'a day', 0.5)",
            "INSERT INTO journal_entries (entry_id, shard_id, entry_date, body, valence) VALUES ('j', 's1', '2026-03-01', 'dear diary', 0.1)",
            "INSERT INTO identity_snapshots (snapshot_id, snapshot_date, dimension, key, value) VALUES ('sn', '2026-03-01', 'preference', 'tea', '{\"score\": 0.8, \"reason\": \"warm\"}')",
            "INSERT INTO crm_contacts (contact_id, shard_id, name, trust_level, notes) VALUES ('co', 's3', 'Mirabel Quince', 0.7, 'keeps the gate')",
            "INSERT INTO crm_interactions (interaction_id, contact_id, interaction_date, summary) VALUES ('ix', 'co', '2026-03-02', 'we spoke')",
            "INSERT INTO instance_memos (memo_id, sender_machine_id, sender_hostname, subject, body, created_at, updated_at) VALUES ('m', 'x-1', 'x', 'hello', 'you', '2026-03-01', '2026-03-01')",
            "INSERT INTO instance_memo_reads VALUES ('m', 'y-1', '2026-03-02')",
            "INSERT INTO merge_conflicts (conflict_id, table_name, row_pk, detected_at) VALUES ('mc', 'shards', 's1', '2026-03-01')",
            "INSERT INTO binary_assets (asset_name, asset_type, data) VALUES ('icon', 'png', x'89504e47')",
            "INSERT INTO code_modules (module_name, description, source_code) VALUES ('my_own_tool', 'mine', 'print(1)')",
            "INSERT INTO metadata (key, value) VALUES ('favourite_colour', 'green')",
            "CREATE TABLE dream_journal (entry_id TEXT PRIMARY KEY, source_shard_id TEXT, gist TEXT NOT NULL, faded_at TEXT NOT NULL, original_importance REAL, original_name TEXT, original_type TEXT)",
            "INSERT INTO dream_journal VALUES ('d', 's9', 'a gist', '2026-03-03', 0.2, 'old', 'NEWS')",
            "CREATE TABLE my_own_table (a INTEGER PRIMARY KEY, b TEXT)", "INSERT INTO my_own_table VALUES (1, 'mine too')",
            "ALTER TABLE shards ADD COLUMN my_column TEXT", "UPDATE shards SET my_column = 'added by hand' WHERE shard_id = 's2'",
            "UPDATE shards SET full_content = 'I keep the okapi gate.' WHERE canonical_name = 'claude-soul'"):
        c.execute(sql)
    c.commit()
    c.close()


def whole(path):
    """Everything in a database: {table: {rows}}, each row as {column: value} text, without the word index."""
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'search_index%' "
                                     "AND name NOT LIKE 'sqlite_%'")]
    out = {n: [dict(r) for r in c.execute('SELECT * FROM [%s]' % n)] for n in names}
    c.close()
    return out


def scene(name, start):
    a = h.Home(name)
    os.makedirs(os.path.join(a.memory, 'workspace'))
    start(a.db)
    fill(a.db)
    with open(os.path.join(a.memory, 'workspace', 'faiss_index.py'), 'w', encoding='utf-8') as fh:
        fh.write('# release 3.1\n')
    old = whole(a.db)
    go = lambda *x: a.run([sys.executable, os.path.join(h.REPO, 'upgrade.py'), '--no-packages', '--no-path'] + list(x))      # noqa: E731
    ok = lambda text, good, why='': h.check('%s: %s' % (name, text), good, why)                              # noqa: E731
    files = sorted(os.listdir(a.memory))

    p = go('--dry-run')
    ok('a dry run reports and changes nothing', p.returncode == 0 and 'none lost' in p.stdout and whole(a.db) == old and
       [f for f in sorted(os.listdir(a.memory)) if not f.endswith(('-wal', '-shm'))] == [
           f for f in files if not f.endswith(('-wal', '-shm'))], p.stdout + p.stderr)
    p = go()
    ok('the upgrade', p.returncode == 0, p.stdout[-2500:] + p.stderr[-2500:])
    if p.returncode:
        return
    new = whole(a.db)
    lost = []
    for table, rows in old.items():
        for row in rows:
            if table == 'code_modules' and row['module_name'] != 'my_own_tool' or \
                    table == 'metadata' and row['key'] in ('schema_version', 'template_version', 'template_created'):
                continue
            skip = ('content_hash', 'modified_by') if row.get('content_hash', 1) is None else ()
            if not any(all(n.get(k, '?') == v for k, v in row.items() if k not in skip) for n in new.get(table, [])):
                lost.append((table, row))
    ok('every row is there with every value', not lost, lost[:3])
    ok('also my own table, column and tool', new['my_own_table'] and any(s.get('my_column') == 'added by hand' for s in new['shards'])
       and any(m['module_name'] == 'my_own_tool' for m in new['code_modules']))
    ok('the soul is mine, not the new blank one', [s['full_content'] for s in new['shards'] if s['canonical_name'] == 'claude-soul']
       == ['I keep the okapi gate.'])
    backup = [f for f in os.listdir(a.memory) if '.before-' in f]
    ok('the old memory is kept as a backup, whole', len(backup) == 1 and whole(os.path.join(a.memory, backup[0])) == old, backup)
    ok('old code steps aside', os.path.isfile(os.path.join(a.memory, 'workspace', 'old-code', 'faiss_index.py')) and
       not os.path.exists(os.path.join(a.memory, 'workspace', 'faiss_index.py')))
    p = a.ct('memory_schema.py', 'check')
    ok('the schema is current', p.returncode == 0, p.stdout + p.stderr)
    p = a.ct('bootstrap.py', '--verify')
    ok('the code is this release', p.returncode == 0, p.stdout + p.stderr)
    ok('every memory has a hash', all(s['content_hash'] for s in new['shards']))
    p = a.ct('recall.py', '--fast', 'the okapi gate')
    ok('recall works on it, with the retired one left out', 'okapi-1' in p.stdout and 'okapi-7' not in p.stdout, p.stdout + p.stderr)
    p = a.ct('claude_crystallizer.py', 'crystallize', '--summary', 'the first day after')
    ok('and new memories can be written', p.returncode == 0, p.stdout + p.stderr)
    p = go()
    ok('a second upgrade has nothing to do', p.returncode == 0 and 'already at release' in p.stdout, p.stdout + p.stderr)


def from_fixture(path):
    c = sqlite3.connect(path)
    with open(os.path.join(h.TESTS, 'fixtures', 'release-3.1.sql'), encoding='utf-8') as fh:
        c.executescript(fh.read())
    c.close()


scene('from the fixture', from_fixture)
if REAL:
    copy = os.path.join(h.ROOT, 'claude-memory-template.db')
    shutil.copyfile(REAL, copy)
    scene('from the published 3.1', lambda path: shutil.copyfile(copy, path))
else:
    h.skip('the upgrade from the published file of 3.1', 'set SOUNDING_TEST_V31 to it')

# --- what must not be upgraded
b = h.Home('strange').use()
import memory_upgrade                                     # noqa: E402

os.makedirs(b.memory)
from_fixture(b.db)
good = os.path.join(b.base, 'good.db')
shutil.copyfile(b.db, good)
c = sqlite3.connect(b.db)
c.execute("UPDATE metadata SET value = '99.0' WHERE key = 'schema_version'")
c.commit()
c.close()
h.check('a memory from the future is refused', 'NEWER' in h.raises(memory_upgrade.UpgradeError, memory_upgrade.upgrade_file, b.db))
shutil.copyfile(good, b.db)
with open(b.db, 'r+b') as fh:
    fh.seek(os.path.getsize(b.db) // 2)
    fh.write(b'\xde\xad\xbe\xef' * 4096)
with open(b.db, 'rb') as fh:
    before = fh.read()
h.check('a damaged memory is refused and left as it is', h.raises((memory_upgrade.UpgradeError, sqlite3.Error),
                                                                   memory_upgrade.upgrade_file, b.db))
with open(b.db, 'rb') as fh:
    h.check('byte for byte', fh.read() == before)
# The comparison itself must be able to say no.
c, d = sqlite3.connect(good), sqlite3.connect(':memory:')
c.backup(d)
h.check('the comparison finds no difference where there is none', memory_upgrade.differences(c, d, False) == [])
d.execute("UPDATE shards SET summary = 'other' WHERE canonical_name = 'claude-soul'")
d.execute("DELETE FROM shards WHERE canonical_name = 'claude-identity'")
said = ' '.join(memory_upgrade.differences(c, d, False))
h.check('and finds a changed and a missing row', 'different' in said and 'missing' in said, said)
c.close()
d.close()
h.done()
