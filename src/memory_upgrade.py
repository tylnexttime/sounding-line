#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""memory_upgrade.py -- bring an older memory to the current schema without losing a row.

It never alters the old file in place. It creates an empty database at the current schema, copies every row of every
table into it, compares the two row by row, and only if nothing is missing or different does the new one replace the old,
after a backup. Tables this release does not know are carried over as they are.

You run it through upgrade.py in the repository. The sync uses it too, for a copy on Drive made by an older release.
"""
import os
import sqlite3
import tempfile
import time
from pathlib import Path

import fts_index
import memory_schema
from memory_schema import SCHEMA_VERSION
from provenance import PROVENANCE_TABLES, row_hashes

# The code of the old releases, replaced by the code of this one. A module you added yourself is not in this list: it stays.
OLD_CODE = ('bootstrap', 'claude_crm', 'claude_crystallizer', 'claude_dreamer', 'claude_drive_sync', 'claude_memo',
            'claude_memory_init', 'claude_preference_engine', 'claude_primer', 'create_template_db', 'doc_quickstart',
            'doc_system_guide', 'embed_missing', 'embedding_service', 'faiss_index', 'memory_enhancements', 'paths',
            'setup_ps1', 'setup_sh', 'tiered_storage', 'verify_cold_start')
OWN_METADATA = ('schema_version', 'release_version', 'template_version', 'template_created')
DERIVED = ('content_hash', 'prev_content_hash', 'modified_by', 'epistemic_class', 'generation_depth')


class UpgradeError(Exception):
    """The upgrade was not done. The old memory is as it was."""


def quote(cols):
    return ', '.join('[%s]' % c for c in cols)


def build(old_path, new_path, code_from=None):
    """Write the upgraded copy of old_path to new_path (which must not exist). Returns {table: rows copied}.
    code_from: a template database whose code_modules replace the old code."""
    copied = {}
    old = sqlite3.connect(Path(os.path.abspath(old_path)).as_uri() + '?mode=ro', uri=True)
    new = sqlite3.connect(new_path)
    try:
        if old.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise UpgradeError('the old memory is damaged: SQLite cannot read it completely')
        have = memory_schema.shape(old)
        if not {'shards', 'metadata', 'session_crystallizations'} <= set(have):
            raise UpgradeError('%s is not a Claude memory' % old_path)
        if memory_schema.version_key(memory_schema.get_version(old)) > memory_schema.version_key(SCHEMA_VERSION):
            raise UpgradeError('it was made by a NEWER release (schema %s, this code has %s): update the code instead' % (
                memory_schema.get_version(old), SCHEMA_VERSION))
        memory_schema.create(new)
        want = memory_schema.shape(new)
        memory_schema.declare_types(new, [r[0] for r in old.execute('SELECT DISTINCT UPPER(shard_type) FROM shards')],
                                    'memory_upgrade.py', 'seed:corpus', 'in use before the upgrade')
        for table, cols in have.items():
            if 'search_index' in table:                   # derived: rebuilt below
                continue
            if table not in want:
                sql = old.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()[0]
                if sql.upper().startswith('CREATE VIRTUAL'):
                    continue
                new.execute(sql)
                for (index,) in old.execute("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql "
                                            'IS NOT NULL', (table,)):
                    new.execute(index)
            shared = [c for c in cols if c in want.get(table, cols)]
            if set(cols) - set(shared) and table in want:  # a column somebody added: keep it, with its content
                for c in set(cols) - set(shared):
                    new.execute('ALTER TABLE [%s] ADD COLUMN [%s]' % (table, c))
                shared = cols
            rows = old.execute('SELECT %s FROM [%s]' % (quote(shared), table)).fetchall()
            new.executemany('INSERT OR REPLACE INTO [%s] (%s) VALUES (%s)' % (table, quote(shared), ', '.join(
                '?' * len(shared))), rows)
            copied[table] = len(rows)
        memory_schema.set_meta(new, 'schema_version', SCHEMA_VERSION)
        for table, (pk, _) in PROVENANCE_TABLES.items():  # rows from before the hashes: the merge needs one on each
            for key, digest in row_hashes(new, table).items():
                new.execute("UPDATE [%s] SET content_hash = ?, modified_by = COALESCE(modified_by, 'upgrade') "
                            'WHERE [%s] = ? AND content_hash IS NULL' % (table, pk), (digest, key))
        if code_from:
            replace_code(new, code_from)
        fts_index.rebuild(new)
        new.commit()
        lost = differences(old, new, code_from is not None)
        bad = memory_schema.problems(new)
        if lost or bad:
            raise UpgradeError('the copy is not faithful: %s' % '; '.join((lost + bad)[:10]))
    except sqlite3.Error as exc:
        raise UpgradeError('SQLite: %s' % exc)
    finally:
        old.close()
        new.close()
    return copied


def replace_code(conn, template):
    src = sqlite3.connect(Path(os.path.abspath(template)).as_uri() + '?mode=ro', uri=True)
    try:
        cols = [c[1] for c in src.execute('PRAGMA table_info(code_modules)')]
        rows = src.execute('SELECT %s FROM code_modules' % quote(cols)).fetchall()
        release = memory_schema.get_meta(src, 'release_version')
    finally:
        src.close()
    names = {r[cols.index('module_name')] for r in rows}
    conn.executemany('DELETE FROM code_modules WHERE module_name = ?', [(n,) for n in names | set(OLD_CODE)])
    conn.executemany('INSERT INTO code_modules (%s) VALUES (%s)' % (quote(cols), ', '.join('?' * len(cols))), rows)
    memory_schema.set_meta(conn, 'release_version', release)


def differences(old, new, code_replaced):
    """Every row of the old memory that is absent or changed in the new one, as text. Empty = nothing was lost."""
    out = []
    for table, cols in memory_schema.shape(old).items():
        if 'search_index' in table or not new.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone():
            if 'search_index' not in table and old.execute('SELECT COUNT(*) FROM [%s]' % table).fetchone()[0]:
                out.append('table %s is missing' % table)
            continue
        key = [r[1] for r in sorted(old.execute('PRAGMA table_info([%s])' % table), key=lambda r: r[5]) if r[5]] or cols
        cols = key + [c for c in cols if c not in key and c not in DERIVED]
        there = {tuple(r[:len(key)]): r for r in new.execute('SELECT %s FROM [%s]' % (quote(cols), table))}
        for row in old.execute('SELECT %s FROM [%s]' % (quote(cols), table)):
            name = tuple(row[:len(key)])
            if (table == 'metadata' and name[0] in OWN_METADATA) or (
                    table == 'code_modules' and code_replaced and (name[0] in OLD_CODE or name in there)):
                continue
            if there.get(name) != row:
                out.append('%s %s is %s' % (table, name[0] if len(name) == 1 else name,
                                            'different' if name in there else 'missing'))
    return out


def upgrade_file(db_path, code_from=None, dry_run=False, say=print):
    """Upgrade the memory at db_path. Returns the path of the backup, or None for a dry run or when it is current."""
    conn = memory_schema.connect(db_path, write=False)
    try:
        before = memory_schema.get_version(conn)
        release = memory_schema.get_meta(conn, 'release_version')
        current = not memory_schema.problems(conn)
    finally:
        conn.close()
    target = None
    if code_from:
        t = memory_schema.connect(code_from, write=False)
        target = memory_schema.get_meta(t, 'release_version')
        t.close()
    if current and release == target:
        say('This memory is already at release %s, schema %s.' % (release, before))
        return None
    with tempfile.TemporaryDirectory(prefix='upgrade-', dir=os.path.dirname(os.path.abspath(db_path))) as work:
        whole, new = os.path.join(work, 'old.db'), os.path.join(work, 'new.db')
        memory_schema.copy_database(db_path, whole)       # one consistent moment, also while something else has it open
        copied = build(whole, new, code_from)
        say('schema %s -> %s; every row compared, none lost:' % (before, SCHEMA_VERSION))
        for table, n in sorted(copied.items()):
            if n:
                say('  %-26s %d' % (table, n))
        if dry_run:
            say('Dry run: %s was not changed.' % db_path)
            return None
        backup = '%s.before-%s.%s' % (db_path, target or SCHEMA_VERSION, time.strftime('%Y%m%d-%H%M%S'))
        os.replace(whole, backup)
        say('backup: %s' % backup)
        memory_schema.copy_database(new, db_path)
    return backup
