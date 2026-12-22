#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_drive_sync.py -- the same memory on several machines, through a folder on your Google Drive. Optional.

    ct claude_drive_sync.py pull                 take in what the other machines wrote
    ct claude_drive_sync.py push                 send yours (takes in theirs first if there is something new)
    ct claude_drive_sync.py sync                 pull, then push
    ct claude_drive_sync.py status
    ct claude_drive_sync.py setup                is rclone ready? what is missing?
    ct claude_drive_sync.py conflicts            rows that two machines changed at the same time
    ct claude_drive_sync.py resolve ID keep_local|keep_remote
    ct claude_drive_sync.py weekly | monthly | milestone ["note"]      a copy in snapshots/, archives/ or milestones/
    ct claude_drive_sync.py list                 those copies
    ct claude_drive_sync.py restore [current | DATE | MONTH]           put one of them back; yours is kept as a backup
    ct claude_drive_sync.py local-backup [DIR]   a copy on this machine; needs no Drive

Uses rclone (https://rclone.org) with a remote called `gdrive`; folder ClaudeTyl/Memory. Nothing runs by itself.

HOW TWO MEMORIES BECOME ONE. New rows are added from both sides. If only one side changed a row since the last sync, the
change is taken. If both did, yours stays and theirs is kept in merge_conflicts for you to decide. A memory that was only retired, or brought back, is the later of the two. The work is
done on a copy, and the copy replaces your memory only if no row of either side is missing from it and none appeared
from nowhere.
"""
import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import fts_index
import memory_schema
import memory_upgrade
import paths
from memory_schema import SCHEMA_VERSION, now
from provenance import PROVENANCE_TABLES, hash_values, machine_identity, restamp, row_hashes

# table, the columns that identify a row, what to do with a row both sides have.
#   add     a row both sides have is left alone (rows of these tables are written once)
#   newer   the later one, by provenance where there is some, otherwise by time
# bench_vocabulary comes first: a memory of a new kind can only be added after its kind was declared.
MERGE_TABLES = [
    ('bench_vocabulary', ('column_name', 'value'), 'add'),
    ('federations', ('federation_id',), 'add'),
    ('entities', ('entity_id',), 'add'),
    ('shards', ('shard_id',), 'newer'),
    ('embeddings', ('shard_id',), 'add'),                 # only where both sides have the same text: see _merge_table
    ('shard_federations', ('shard_id', 'federation_id'), 'add'),
    ('shard_aliases', ('alias_id',), 'add'),
    ('shard_relationships', ('relationship_id',), 'add'),
    ('shard_scores', ('shard_id', 'bench_id'), 'newer'),
    ('protections', ('protection_id',), 'add'),
    ('session_crystallizations', ('session_id',), 'add'),
    ('journal_entries', ('entry_id',), 'add'),
    ('identity_snapshots', ('snapshot_id',), 'add'),
    ('crm_contacts', ('contact_id',), 'newer'),
    ('crm_interactions', ('interaction_id',), 'add'),
    ('instance_memos', ('memo_id',), 'newer'),
    ('instance_memo_reads', ('memo_id', 'machine_id'), 'add'),
    ('dream_reports', ('report_id',), 'add'),
    ('dream_journal', ('entry_id',), 'add'),
    ('metadata', ('key',), 'newer'),
    ('code_modules', ('module_name',), 'add'),            # each machine runs the code it installed
    ('binary_assets', ('asset_name',), 'add'),
]
NOT_MERGED = ('search_index', 'merge_conflicts')          # derived; and "yours" and "theirs" differ on every machine
TIME_COLUMNS = ('updated_at', 'scored_at', 'computed_at')
DERIVED = ('embeddings', 'shard_scores')                  # can be made again, so the gate does not count their rows
# What each machine says about its own file. Never taken from the other one.
OWN_METADATA = ('schema_version', 'release_version', 'created_at', 'template_created')
# Columns the content hash does not cover, but whose later change must arrive all the same.
CARRIED = {
    'shards': ('status', 'deprecated_at'),
    'crm_contacts': ('entity_type', 'entanglement', 'trust_level', 'interaction_frequency', 'last_interaction',
                     'is_primary_human', 'auth_hash'),
}
KEEP_BACKUPS = 10


class SyncError(Exception):
    """The sync stopped. Your memory is as it was."""


def instant(stamp):
    """A timestamp as text that sorts by time. Both spellings are UTC: '2026-01-02 03:04:05' and '...T03:04:05+00:00'.
    Compared as they are, a space sorts before a T and the first spelling would always lose."""
    text = str(stamp or '').replace('T', ' ', 1)
    for zone in ('+00:00', 'Z'):
        text = text[:-len(zone)] if text.endswith(zone) else text
    return text


# ---------------------------------------------------------------------- the merge

def merge_databases(local_path, remote_path, base=None):
    """Bring everything from remote_path into local_path. Both must be at the current schema. Returns the counts.
    base: {table: {key: hash}} of what Drive held when this machine last looked (see contents), if that is known."""
    conn = sqlite3.connect(local_path)
    stats = {'new': {}, 'updated': {}, 'conflicts': [], 'left_out': {}, 'refused': [], 'undecided': 0}
    try:
        conn.execute('ATTACH DATABASE ? AS remote', (remote_path,))
        for schema in ('main', 'remote'):
            if memory_schema.get_version(conn, schema) != SCHEMA_VERSION:
                raise SyncError('the %s memory has schema %s, not %s' % (
                    schema, memory_schema.get_version(conn, schema), SCHEMA_VERSION))
        _untouched_templates(conn)
        for table, key, rule in MERGE_TABLES:
            _merge_table(conn, table, key, rule, stats, (base or {}).get(table, {}))
        # A checkpoint that was consolidated on either machine is no longer waiting on the other.
        conn.execute('UPDATE main.session_crystallizations SET is_draft = 0 WHERE is_draft = 1 AND session_id IN '
                     '(SELECT session_id FROM remote.session_crystallizations WHERE COALESCE(is_draft, 0) = 0)')
        conn.commit()
        conn.execute('DETACH DATABASE remote')
        fts_index.rebuild(conn)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return stats


def contents(path):
    """{table: {key: hash}} of a memory, for the next merge to compare with."""
    conn = memory_schema.connect(path, write=False)
    try:
        return {t: row_hashes(conn, t) for t in PROVENANCE_TABLES if t != 'code_modules'}
    finally:
        conn.close()


def _columns(conn, schema, table):
    return [r[1] for r in conn.execute('PRAGMA %s.table_info([%s])' % (schema, table))]


def _untouched_templates(conn):
    """A new machine starts with a blank soul and a few other rows from the template. Where the other side has its own
    memory of that name under another id, the blank one steps back (SUPERSEDED), whichever side it is on."""
    blank = "%s.source_path = 'template' AND %s.prev_content_hash IS NULL"
    for here, there in (('main', 'remote'), ('remote', 'main')):
        conn.execute(
            "UPDATE %s.shards SET status = 'SUPERSEDED', updated_at = ? WHERE shard_id IN (SELECT a.shard_id FROM "
            "%s.shards a JOIN %s.shards b ON b.canonical_name = a.canonical_name AND b.shard_id <> a.shard_id WHERE "
            "a.status = 'ACTIVE' AND %s AND NOT (%s))" % (here, here, there, blank % ('a', 'a'), blank % ('b', 'b')),
            (now(),))


def _merge_table(conn, table, key, rule, stats, base):
    cols = [c for c in _columns(conn, 'main', table) if c in _columns(conn, 'remote', table)]
    time_col = next((c for c in TIME_COLUMNS if c in cols), None)
    names = ', '.join('[%s]' % c for c in cols)
    at = [cols.index(k) for k in key]
    key_of = lambda row: tuple(row[i] for i in at)         # noqa: E731
    mine = {key_of(r): r for r in conn.execute('SELECT %s FROM main.[%s]' % (names, table))}
    content = {s: row_hashes(conn, table, s) for s in ('main', 'remote')} if table in PROVENANCE_TABLES else None
    undecided = dict(conn.execute('SELECT row_pk, remote_content_hash FROM main.merge_conflicts WHERE table_name = ? AND '
                                  'resolved_at IS NULL', (table,)))
    if table == 'embeddings':                             # a vector stands for a text: take it only with the same text
        texts = [row_hashes(conn, 'shards', s) for s in ('main', 'remote')]
    new = updated = 0
    for row in conn.execute('SELECT %s FROM remote.[%s]' % (names, table)).fetchall():
        k, theirs = key_of(row), dict(zip(cols, row))
        if k not in mine:
            if table == 'embeddings' and texts[0].get(k[0]) != texts[1].get(k[0]):
                continue
            if _insert(conn, table, theirs, stats):
                new += 1
            continue
        if rule == 'add' or (table == 'metadata' and k[0] in OWN_METADATA):
            continue
        ours = dict(zip(cols, mine[k]))
        if content is None:
            take = time_col and instant(theirs[time_col]) > instant(ours[time_col])
        else:
            our_hash, their_hash = content['main'][k[0]], content['remote'][k[0]]
            verdict = _whose(table, ours, theirs, our_hash, their_hash, base.get(k[0]), time_col)
            if verdict == 'conflict' and _join_attributes(conn, table, ours, theirs):
                updated += 1
                continue
            if verdict == 'conflict':
                _record_conflict(conn, table, k[0], our_hash, their_hash, theirs, stats)
            elif k[0] in undecided and (verdict == 'theirs' or undecided[k[0]] == our_hash):   # their version is ours now
                conn.execute("UPDATE main.merge_conflicts SET resolved_at = ?, resolution = 'settled by a later sync' WHERE "
                             'table_name = ? AND row_pk = ? AND resolved_at IS NULL', (now(), table, k[0]))
            if verdict == 'same':
                updated += _carry(conn, table, key[0], ours, theirs, time_col, stats)
            take = verdict == 'theirs'
        if take:
            theirs.pop('version', None)                   # a number each machine gives by itself: see _insert
            conn.execute('UPDATE main.[%s] SET %s WHERE %s' % (table, ', '.join('[%s] = ?' % c for c in theirs),
                                                               ' AND '.join('[%s] = ?' % c for c in key)),
                         list(theirs.values()) + list(k))
            updated += 1
            if table == 'shards':                         # the vector stood for the old text; theirs follows if it exists
                conn.execute('DELETE FROM main.embeddings WHERE shard_id = ?', k)
    stats['new'][table], stats['updated'][table] = new, updated


def _insert(conn, table, row, stats):
    sql = 'INSERT INTO main.[%s] (%s) VALUES (%s)' % (table, ', '.join('[%s]' % c for c in row), ', '.join('?' * len(row)))
    try:
        conn.execute(sql, list(row.values()))
        return True
    except sqlite3.IntegrityError as exc:
        if table == 'shards' and 'canonical_name' in str(exc):
            # Both machines gave the same name to a memory of their own. Keep both, as two versions of that name.
            row = dict(row, version=conn.execute('SELECT MAX(version) + 1 FROM main.shards WHERE canonical_name = ?',
                                                 (row['canonical_name'],)).fetchone()[0])
            conn.execute(sql, list(row.values()))
            return True
        key = next(k for t, k, _ in MERGE_TABLES if t == table)
        stats['left_out'].setdefault(table, set()).add(tuple(row[k] for k in key))
        stats['refused'].append('%s: %s' % (table, exc))
        return False


def _whose(table, ours, theirs, our_hash, their_hash, base, time_col):
    """'same', 'ours', 'theirs' or 'conflict'. The hashes are computed from what the rows say now: the stored ones are
    only claims, and a claim that was not updated would make two different texts look alike."""
    if our_hash == their_hash:
        return 'same'
    they_moved_on = theirs['prev_content_hash'] == our_hash
    we_moved_on = ours['prev_content_hash'] == their_hash
    if they_moved_on != we_moved_on:
        return 'theirs' if they_moved_on else 'ours'
    if base in (our_hash, their_hash):                    # one of the two is still as it was at the last sync
        return 'theirs' if base == our_hash else 'ours'
    no_history = not ours['prev_content_hash'] and not theirs['prev_content_hash']
    stale_stamp = ours['content_hash'] and ours['content_hash'] == theirs['content_hash']
    if base is None and not they_moved_on and (no_history or stale_stamp):
        # Nothing says that both changed it. The later one, and at the same instant the longer one, on either machine.
        size = lambda r: sum(len(str(r[c] or '')) for c in PROVENANCE_TABLES[table][1])                      # noqa: E731
        a, b = (instant(ours[time_col]), size(ours)), (instant(theirs[time_col]), size(theirs))
        if a[0] and b[0] and a != b:
            return 'theirs' if b > a else 'ours'
    return 'conflict'                                     # both changed it, or each claims to come from the other


def _join_attributes(conn, table, ours, theirs):
    """Both changed a memory, but not its text: a mark that it was asked about here, a dream review there. Keep the marks
    of both; where they say different things, the later one."""
    if table != 'shards' or any(ours[c] != theirs[c] for c in ('summary', 'full_content')):
        return False
    try:
        first, last = sorted((ours, theirs), key=lambda r: instant(r['updated_at']))
        joined = dict(json.loads(first['attributes_json'] or '{}'), **json.loads(last['attributes_json'] or '{}'))
    except (ValueError, TypeError):
        return False
    conn.execute('UPDATE main.shards SET attributes_json = ?, updated_at = ?, status = ?, deprecated_at = ? WHERE shard_id = ?',
                 (json.dumps(joined), last['updated_at'], last['status'], last['deprecated_at'], ours['shard_id']))
    restamp(conn, 'shards', ours['shard_id'])
    return True


def _carry(conn, table, key, ours, theirs, time_col, stats):
    """Same text, but for example retired on one side. The later change wins; equal times decide nothing."""
    cols = [c for c in CARRIED.get(table, ()) if ours[c] != theirs[c]]
    if not cols:
        return 0
    a, b = instant(ours[time_col]), instant(theirs[time_col])
    if not a or not b or a == b:
        stats['undecided'] += 1
        return 0
    if a > b:
        return 0
    cols = list(CARRIED[table]) + [time_col]
    conn.execute('UPDATE main.[%s] SET %s WHERE [%s] = ?' % (table, ', '.join('[%s] = ?' % c for c in cols), key),
                 [theirs[c] for c in cols] + [ours[key]])
    return 1


def _record_conflict(conn, table, key, our_hash, their_hash, theirs, stats):
    """Keep theirs beside ours until somebody decides. The same pair of texts is recorded once, and a decision holds."""
    cid = 'conflict-%s-%s-%s' % (table, key, hash_values((our_hash, their_hash))[:8])
    old = conn.execute('SELECT resolved_at FROM main.merge_conflicts WHERE conflict_id = ?', (cid,)).fetchone()
    if old is None:
        conn.execute("UPDATE main.merge_conflicts SET resolved_at = ?, resolution = 'superseded by ' || ? WHERE "
                     'table_name = ? AND row_pk = ? AND resolved_at IS NULL', (now(), cid, table, key))
        conn.execute('INSERT INTO main.merge_conflicts (conflict_id, table_name, row_pk, local_content_hash, '
                     'remote_content_hash, remote_data_json, remote_machine_id, detected_at) VALUES (?,?,?,?,?,?,?,?)',
                     (cid, table, key, our_hash, their_hash,
                      json.dumps({c: v for c, v in theirs.items() if not isinstance(v, bytes)}), theirs['modified_by'], now()))
    if old is None or old[0] is None:
        stats['conflicts'].append(cid)


def check_merge(merged_path, local_path, remote_path, stats):
    """Raise SyncError unless the merged memory holds every row of both sides, and none that neither had."""
    dbs = [sqlite3.connect(Path(os.path.abspath(p)).as_uri() + '?mode=ro', uri=True)
           for p in (merged_path, local_path, remote_path)]
    try:
        for name, c in zip(('merged', 'local', 'remote'), dbs):
            if c.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise SyncError('the %s copy is damaged' % name)
        shapes = [memory_schema.shape(c) for c in dbs]
        gone = set(shapes[1]) - set(shapes[0])
        if gone:
            raise SyncError('tables are missing after the merge: %s' % ', '.join(sorted(gone)))
        for table, key, _ in MERGE_TABLES:
            if table in DERIVED:
                continue
            sql = 'SELECT %s FROM [%s]' % (', '.join('[%s]' % k for k in key), table)
            merged, local, remote = (set(c.execute(sql).fetchall()) for c in dbs)
            told = stats['left_out'].get(table, set())
            missing = [k for k in (local | remote) - merged if k not in told]
            extra = merged - local - remote
            if missing or extra:
                raise SyncError('%s: %d rows would be lost and %d appeared from nowhere' % (table, len(missing), len(extra)))
    except sqlite3.Error as exc:
        raise SyncError('a copy could not be read, so nothing can be said about it: %s' % exc)
    finally:
        for c in dbs:
            c.close()


# ---------------------------------------------------------------------- rclone and local files

def rclone(*args, absent_ok=False):
    """Run rclone. Returns its output, or None if the file or folder does not exist and that is acceptable."""
    exe = shutil.which('rclone')
    if not exe:
        raise SyncError('rclone is not installed; see: ct claude_drive_sync.py setup')
    p = subprocess.run([exe, *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode == 0:
        return p.stdout
    if absent_ok and p.returncode in (3, 4):              # rclone: directory not found, file not found
        return None
    # Any other error must not be read as "there is nothing on Drive yet": that would overwrite what is there.
    raise SyncError('rclone %s failed: %s' % (args[0], (p.stderr.strip().splitlines() or ['no message'])[-1]))


def drive(path=''):
    return '%s:%s/%s' % (paths.RCLONE_REMOTE, paths.DRIVE_ROOT, path)


def checksum(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()[:16]


def load_state():
    try:
        with open(paths.SYNC_STATE_PATH, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(**changes):
    _write_json(paths.SYNC_STATE_PATH, dict(load_state(), last_synced_at=now(), **changes))


def load_base():
    try:
        with open(paths.SYNC_BASE_PATH, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _write_json(path, value):
    with open(path + '.part', 'w', encoding='utf-8') as fh:
        json.dump(value, fh)
    os.replace(path + '.part', path)


@contextlib.contextmanager
def lock():
    """Only one sync at a time. The system drops the lock when the process ends, so a crash cannot leave it closed."""
    os.makedirs(paths.SYNC_STAGING, exist_ok=True)
    with open(os.path.join(paths.SYNC_STAGING, '.lock'), 'a+') as fh:
        try:
            if os.name == 'nt':
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SyncError('another sync is running')
        for name in os.listdir(paths.SYNC_STAGING):       # what a sync that was cut off left behind
            shutil.rmtree(os.path.join(paths.SYNC_STAGING, name), ignore_errors=True)
        yield


@contextlib.contextmanager
def staging():
    os.makedirs(paths.SYNC_STAGING, exist_ok=True)
    folder = tempfile.mkdtemp(dir=paths.SYNC_STAGING)
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def checked(path):
    """Refuse a file that is not a whole memory with something in it. Returns the number of memories."""
    try:
        conn = memory_schema.connect(path, write=False)
        try:
            if conn.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise SyncError('%s is damaged' % os.path.basename(path))
            n = conn.execute('SELECT COUNT(*) FROM shards').fetchone()[0]
        finally:
            conn.close()
    except (sqlite3.Error, memory_schema.NoMemory) as exc:
        raise SyncError('%s cannot be read as a memory: %s' % (os.path.basename(path), exc))
    if n == 0:
        raise SyncError('%s holds no memories at all' % os.path.basename(path))
    return n


def backup(label):
    """A whole copy of the memory as it is now, in <memory home>/backups. The oldest of the same kind go."""
    os.makedirs(paths.BACKUP_DIR, exist_ok=True)
    target = os.path.join(paths.BACKUP_DIR, 'claude-memory.%s.%s-%s.db' % (
        label, time.strftime('%Y%m%d-%H%M%S'), uuid.uuid4().hex[:4]))
    memory_schema.copy_database(paths.DB_PATH, target)
    same = sorted(f for f in os.listdir(paths.BACKUP_DIR) if f.startswith('claude-memory.%s.' % label))
    for old in same[:-KEEP_BACKUPS]:
        os.remove(os.path.join(paths.BACKUP_DIR, old))
    return target


def fetch(folder, where='current'):
    """Download a memory from Drive, check it, and bring it to the current schema if an older release wrote it."""
    target = os.path.join(folder, 'remote.db')
    rclone('copyto', drive('%s/%s' % (where, paths.DB_NAME)), target)
    checked(target)
    conn = memory_schema.connect(target, write=False)
    version = memory_schema.get_version(conn)
    conn.close()
    if memory_schema.version_key(version) > memory_schema.version_key(SCHEMA_VERSION):
        raise SyncError('the memory on Drive was written by a newer release (schema %s, this machine has %s). Update this '
                        'machine first' % (version, SCHEMA_VERSION))
    seen = checksum(target)
    if version != SCHEMA_VERSION:
        print('  The copy on Drive is from an older release (schema %s); bringing it up to date here.' % version)
        upgraded = os.path.join(folder, 'remote-upgraded.db')
        memory_upgrade.build(target, upgraded)
        target = upgraded
    return target, seen


# ---------------------------------------------------------------------- commands

def manifest():
    """What the last push wrote about itself, or None if nothing was ever pushed."""
    text = rclone('cat', drive('current/sync-manifest.json'), absent_ok=True)
    if text is None:
        # A memory without a manifest is still a memory: an interrupted first push, or a copy made by hand.
        return None if rclone('lsf', drive('current/%s' % paths.DB_NAME), absent_ok=True) in (None, '') else {}
    try:
        return json.loads(text)
    except ValueError:
        return {}


def pull():
    print('Pull from %s' % drive('current'))
    found = manifest()
    if found is None:
        print('  Nothing on Drive yet. The first push puts it there.')
        return False
    if found.get('db_checksum') and found['db_checksum'] == load_state().get('last_seen_checksum'):
        print('  Nothing new.')
        save_state(last_pull_at=now())
        return False
    checked(paths.DB_PATH)
    with staging() as folder:
        remote, seen = fetch(folder)
        base = contents(remote)                           # before the merge marks anything in it
        before, merged, again = (os.path.join(folder, f) for f in ('before.db', 'merged.db', 'again.db'))
        for _ in range(5):
            memory_schema.copy_database(paths.DB_PATH, before)
            memory_schema.copy_database(before, merged)
            stats = merge_databases(merged, remote, load_base())
            check_merge(merged, before, remote, stats)
            memory_schema.copy_database(paths.DB_PATH, again)
            if checksum(before) == checksum(again):
                break                                     # nobody wrote to the memory in the meantime
        else:
            raise SyncError('something keeps writing to the memory; try again in a moment')
        kept = backup('before-merge')
        memory_schema.copy_database(merged, paths.DB_PATH)
        _write_json(paths.SYNC_BASE_PATH, base)
    report(stats)
    print('  Backup from before: %s' % kept)
    save_state(last_seen_checksum=seen, last_pull_at=now())
    return True


def report(stats):
    for table, _, _ in MERGE_TABLES:
        n, u = stats['new'].get(table, 0), stats['updated'].get(table, 0)
        if n or u:
            print('  %-26s %d new, %d updated' % (table, n, u))
    if not any(stats['new'].values()) and not any(stats['updated'].values()):
        print('  No differences.')
    for text in sorted(set(stats['refused'])):
        print('  not taken: %s (%d)' % (text, stats['refused'].count(text)))
    if stats['undecided']:
        print('  %d rows differ only in a mark such as retired, at the same second; left as they are here.' % stats['undecided'])
    if stats['conflicts']:
        print('  %d row(s) were changed on both machines. Yours stay; decide with: ct claude_drive_sync.py conflicts'
              % len(stats['conflicts']))


def upload(where, manifest_too=False, keep_existing=False):
    with staging() as folder:
        whole = os.path.join(folder, paths.DB_NAME)
        memory_schema.copy_database(paths.DB_PATH, whole)  # never the live file: another program may be writing to it
        n, seen = checked(whole), checksum(whole)
        rclone('copyto', whole, drive('%s/%s' % (where, paths.DB_NAME)), *(['--ignore-existing'] if keep_existing else []))
        if manifest_too:
            info = os.path.join(folder, 'sync-manifest.json')
            with open(info, 'w', encoding='utf-8') as fh:
                json.dump({'synced_at': now(), 'machine': machine_identity(), 'db_checksum': seen, 'memories': n,
                           'db_size': os.path.getsize(whole), 'version': SCHEMA_VERSION}, fh, indent=2)
            rclone('copyto', info, drive('%s/sync-manifest.json' % where))
            _write_json(paths.SYNC_BASE_PATH, contents(whole))
    print('  Uploaded %d memories to %s' % (n, drive(where)))
    return seen


def push():
    print('Push to %s' % drive('current'))
    found = manifest()
    if found is not None and (not found.get('db_checksum') or
                              found['db_checksum'] != load_state().get('last_seen_checksum')):
        print('  Another machine wrote there since your last sync. Taking that in first.')
        pull()
    save_state(last_seen_checksum=upload('current', manifest_too=True), last_push_at=now())


def restore(source='current'):
    where = {4: 'milestones/%s', 7: 'archives/%s', 10: 'snapshots/%s'}.get(len(source), '%s') % source
    if where == source and source != 'current':
        raise SyncError('say current, a date (2026-01-31, a weekly copy), a month (2026-01) or a year (2026)')
    with staging() as folder:
        remote, _ = fetch(folder, where)
        n = checked(remote)
        kept = backup('before-restore') if os.path.isfile(paths.DB_PATH) else None
        memory_schema.copy_database(remote, paths.DB_PATH)
    save_state(last_seen_checksum=None)                   # so that the next pull compares with Drive again
    if os.path.exists(paths.SYNC_BASE_PATH):
        os.remove(paths.SYNC_BASE_PATH)                   # it described what this memory held before
    print('Restored %d memories from %s.%s' % (n, drive(where), ' Yours from before: %s' % kept if kept else ''))


def conflicts(conn):
    rows = conn.execute('SELECT conflict_id, table_name, row_pk, remote_machine_id, detected_at, remote_data_json FROM '
                        'merge_conflicts WHERE resolved_at IS NULL ORDER BY detected_at').fetchall()
    for cid, table, key, machine, at, data in rows:
        pk, cols = PROVENANCE_TABLES[table]
        ours = conn.execute('SELECT %s FROM [%s] WHERE [%s] = ?' % (', '.join(cols), table, pk), (key,)).fetchone()
        print('%s\n  %s, found %s, the other version is from %s' % (cid, table, at[:16], machine or '?'))
        for col, mine in zip(cols, ours or ()):
            theirs = json.loads(data).get(col)
            if mine != theirs:
                print('  %s\n    yours:  %s\n    theirs: %s' % (col, (mine or '')[:400], (theirs or '')[:400]))
    print('%d open conflict(s).%s' % (len(rows), ' Decide: ct claude_drive_sync.py resolve ID keep_local|keep_remote'
                                      if rows else ''))


def resolve(conn, cid, choice):
    row = conn.execute('SELECT table_name, row_pk, remote_data_json, remote_content_hash FROM merge_conflicts WHERE '
                       'conflict_id = ? AND resolved_at IS NULL', (cid,)).fetchone()
    if row is None:
        raise SyncError('there is no open conflict %s' % cid)
    table, key, data, their_hash = row
    pk, cols = PROVENANCE_TABLES[table]
    if choice == 'keep_remote':
        theirs = {k: v for k, v in json.loads(data).items() if k != pk and k in _columns(conn, 'main', table)}
        if table == 'shards':
            theirs.pop('version', None)                   # the name may be taken here by another memory
        theirs['updated_at'] = now()
        conn.execute('UPDATE [%s] SET %s WHERE [%s] = ?' % (table, ', '.join('[%s] = ?' % c for c in theirs), pk),
                     list(theirs.values()) + [key])
        if table == 'shards':
            conn.execute('DELETE FROM embeddings WHERE shard_id = ?', (key,))
            fts_index.rebuild(conn)
    else:
        # Ours now counts as the successor of theirs, so that the other machine takes it at its next pull.
        ours = conn.execute('SELECT %s FROM [%s] WHERE [%s] = ?' % (', '.join(cols), table, pk), (key,)).fetchone()
        conn.execute('UPDATE [%s] SET content_hash = ?, prev_content_hash = ?, updated_at = ? WHERE [%s] = ?' % (table, pk),
                     (hash_values(ours), their_hash, now(), key))
    conn.execute('UPDATE merge_conflicts SET resolved_at = ?, resolution = ? WHERE conflict_id = ?', (now(), choice, cid))
    conn.commit()
    print('%s: %s' % (cid, choice))


def status():
    state = load_state()
    print('this machine   %s' % machine_identity()['machine_id'])
    print('Drive          %s' % drive())
    print('last sync      %s' % (state.get('last_synced_at', 'never')[:19]))
    if not shutil.which('rclone'):
        print('rclone         not installed; syncing is optional. ct claude_drive_sync.py setup')
        return
    found = manifest()
    if not found:
        print('on Drive       %s' % ('nothing yet' if found is None else 'a memory without a manifest'))
        return
    print('on Drive       %s memories, pushed %s by %s%s' % (
        found.get('memories', '?'), found.get('synced_at', '?')[:19], (found.get('machine') or {}).get('hostname', '?'),
        '' if found.get('db_checksum') == state.get('last_seen_checksum') else '   NEW: ct claude_drive_sync.py pull'))


SETUP = """
Syncing is optional. It needs rclone and a Google account:
  1. Install rclone      Windows: winget install Rclone.Rclone     macOS: brew install rclone
                         Linux: your package manager, or https://rclone.org/install/
  2. rclone config       n (new remote), name: gdrive, storage: drive (Google Drive), client id and secret: empty,
                         scope: drive, or drive.file (rclone then sees only files that rclone made); sign in in the browser
  3. ct claude_drive_sync.py push
On every other machine: run the setup of this repository, do steps 1 and 2, then `ct claude_drive_sync.py pull`.
Another remote or folder: CLAUDETYL_RCLONE_REMOTE, CLAUDETYL_DRIVE_ROOT."""


def setup():
    exe = shutil.which('rclone')
    if not exe:
        print('rclone: not installed.\n%s' % SETUP)
        return 1
    if '%s:' % paths.RCLONE_REMOTE not in rclone('listremotes').split():
        print('rclone: installed, but it has no remote called %s.\n%s' % (paths.RCLONE_REMOTE, SETUP))
        return 1
    rclone('lsf', '%s:' % paths.RCLONE_REMOTE, '--max-depth', '1')
    print('Ready: %s can be reached. ct claude_drive_sync.py sync' % drive())
    return 0


def main(argv):
    paths.utf8_console()
    cmd, args = (argv or [''])[0], argv[1:]
    limits = {'pull': 0, 'push': 0, 'sync': 0, 'status': 0, 'setup': 0, 'conflicts': 0, 'weekly': 0, 'monthly': 0,
              'list': 0, 'milestone': 1, 'restore': 1, 'local-backup': 1}
    if not (cmd in limits and len(args) <= limits[cmd]) and not (
            cmd == 'resolve' and len(args) == 2 and args[1] in ('keep_local', 'keep_remote')):
        print(__doc__)
        return 2
    if cmd == 'setup':
        return setup()
    if cmd == 'status':
        status()
    elif cmd == 'list':
        for kind in ('snapshots', 'archives', 'milestones'):
            got = rclone('lsf', drive(kind), '--dirs-only', absent_ok=True) or ''
            print('%-11s %s' % (kind, ', '.join(x.rstrip('/') for x in got.split()) or 'none'))
    elif cmd in ('conflicts', 'resolve'):
        conn = memory_schema.connect(paths.DB_PATH, write=cmd == 'resolve')
        try:
            conflicts(conn) if cmd == 'conflicts' else resolve(conn, *args)
        finally:
            conn.close()
    elif cmd == 'local-backup':
        checked(paths.DB_PATH)
        folder = args[0] if args else paths.BACKUP_DIR
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, 'claude-memory.%s.db' % time.strftime('%Y%m%d-%H%M%S'))
        memory_schema.copy_database(paths.DB_PATH, target)
        print('copied to %s' % target)
    else:
        with lock():
            if cmd in ('pull', 'sync'):
                pull()
            if cmd in ('push', 'sync'):
                push()
            if cmd == 'weekly':
                upload('snapshots/%s' % datetime.now(timezone.utc).strftime('%Y-%m-%d'))
            if cmd == 'monthly':                          # an archive is never overwritten
                upload('archives/%s' % datetime.now(timezone.utc).strftime('%Y-%m'), keep_existing=True)
            if cmd == 'milestone':
                where = 'milestones/%s' % datetime.now(timezone.utc).strftime('%Y')
                upload(where)
                with staging() as folder:
                    text = os.path.join(folder, 'note.md')
                    with open(text, 'w', encoding='utf-8') as fh:
                        fh.write('%s\n\n%s\n' % (now(), args[0] if args else ''))
                    rclone('copyto', text, drive('%s/note-%s.md' % (where, time.strftime('%Y%m%d-%H%M%S'))))
            if cmd == 'restore':
                restore(*args)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (SyncError, memory_upgrade.UpgradeError, memory_schema.NoMemory, sqlite3.Error, OSError) as exc:
        print('claude_drive_sync: %s' % exc, file=sys.stderr)
        print('Your memory was not changed by this.', file=sys.stderr)
        sys.exit(1)
