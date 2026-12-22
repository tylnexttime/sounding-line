#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shard_write.py -- the one door through which a memory is written.

    ct shard_write.py retire NAME "why"      put a memory away: no longer recalled, never deleted
    ct shard_write.py restore NAME           bring it back

Every memory carries a hash of its text, and the sync decides by that hash which machine has the newer version. A writer
that forgets the hash breaks the sync without any error, so no writer sets it: they all call this module, which in one
statement writes the text, its hash and the previous hash, then updates the word index, after refusing credentials.
The caller commits.
"""
import json
import sys
import uuid

import fts_index
import memory_schema
import secret_guard
from memory_schema import now
from provenance import PROVENANCE_TABLES, hash_values, machine_identity

SecretInWriteRefused = secret_guard.SecretInWriteRefused
HASHED = PROVENANCE_TABLES['shards'][1]                       # summary, full_content, attributes_json
META_COLUMNS = frozenset((
    'canonical_name', 'shard_type', 'subtype', 'version', 'parent_shard_id', 'status', 'source_path',
    'source_line_start', 'source_line_end', 'source_date', 'first_seen', 'last_seen', 'access_count',
    'centrality_score', 'storage_tier', 'updated_at', 'deprecated_at', 'entity_id', 'epistemic_class',
    'generation_depth'))


def _check(cols, allowed):
    bad = sorted(set(cols) - allowed)
    if bad:
        raise ValueError('shard_write: these columns cannot be set here: %s' % ', '.join(bad))


def _guard(writer, values):
    for column, value in values.items():
        if isinstance(value, str):
            secret_guard.assert_clean(value, '%s: %s' % (writer, column))


def _attributes(value):
    return value if value is None or isinstance(value, str) else json.dumps(value)


def insert_shard(conn, *, canonical_name, shard_type, summary, full_content='', attributes=None, writer,
                 shard_id=None, federation=None, **meta):
    """Write a new memory. Returns its id. `attributes` is a dict or JSON text; `federation` files it under one."""
    _check(meta, META_COLUMNS | {'created_at'})
    stamp = now()
    row = {'shard_id': shard_id or str(uuid.uuid4()), 'canonical_name': canonical_name,
           'shard_type': shard_type.upper(), 'summary': summary, 'full_content': full_content,
           'attributes_json': _attributes(attributes), 'created_at': stamp, 'updated_at': stamp}
    row.update(meta)
    _guard(writer, row)
    row.update(content_hash=hash_values(row[c] for c in HASHED), modified_by=machine_identity()['machine_id'])
    conn.execute('INSERT INTO shards (%s) VALUES (%s)' % (', '.join(row), ', '.join('?' * len(row))), list(row.values()))
    if row.get('status', 'ACTIVE') == 'ACTIVE':
        fts_index.index_shard(conn, row['shard_id'], canonical_name, summary, full_content,
                              row.get('source_path', 'claude-session'))
    if federation:
        conn.execute('INSERT OR IGNORE INTO shard_federations (shard_id, federation_id, assigned_by, confidence) '
                     'VALUES (?,?,?,0.9)', (row['shard_id'], federation, writer))
    return row['shard_id']


def update_shard_content(conn, shard_id, *, summary=None, full_content=None, attributes=None, writer, **meta):
    """Change the text or the attributes of a memory. None = leave as it is. Returns the new hash.
    A changed summary drops the vector; embed_missing.py makes the new one."""
    _check(meta, META_COLUMNS)
    old = conn.execute('SELECT summary, full_content, attributes_json, content_hash, prev_content_hash, canonical_name, '
                       'source_path, status FROM shards WHERE shard_id = ?', (shard_id,)).fetchone()
    if old is None:
        raise LookupError('shard_write: no memory with id %r' % shard_id)
    text = tuple(old)[:3]
    new = tuple(b if a is None else a for a, b in zip((summary, full_content, _attributes(attributes)), text))
    _guard(writer, dict(meta, **{c: v for c, v, was in zip(HASHED, new, text) if v != was}))
    # A row that never had a hash gets the hash of its OLD text as ancestry, which is what the merge would compute.
    old_hash, new_hash = old[3] or hash_values(text), hash_values(new)
    row = dict(zip(HASHED, new), content_hash=new_hash, modified_by=machine_identity()['machine_id'],
               prev_content_hash=old[4] if new_hash == old_hash else old_hash, updated_at=now())
    row.update(meta)
    _update(conn, shard_id, row)
    if (new[0], row.get('canonical_name', old[5])) != (text[0], old[5]):
        conn.execute('DELETE FROM embeddings WHERE shard_id = ?', (shard_id,))      # it stood for the old text
    if row.get('status', old[7]) == 'ACTIVE':
        fts_index.index_shard(conn, shard_id, row.get('canonical_name', old[5]), new[0], new[1],
                              row.get('source_path', old[6]))
    return new_hash


def update_shard_meta(conn, shard_id, **cols):
    """Change anything but the text. `updated_at` moves only if you pass it: a counter that moved it would make this
    machine win the next merge for a memory nobody edited. Returns the number of rows changed."""
    _check(cols, META_COLUMNS)
    _guard('update_shard_meta', cols)
    changed = _update(conn, shard_id, cols)
    if changed and set(cols) & {'status', 'canonical_name', 'source_path'}:
        r = conn.execute('SELECT canonical_name, summary, full_content, source_path, status FROM shards '
                         'WHERE shard_id = ?', (shard_id,)).fetchone()
        if r[4] == 'ACTIVE':
            fts_index.index_shard(conn, shard_id, *tuple(r)[:4])
        else:
            fts_index.remove_shard(conn, shard_id)
    return changed


def _update(conn, shard_id, row):
    return conn.execute('UPDATE shards SET %s WHERE shard_id = ?' % ', '.join('%s = ?' % c for c in row),
                        list(row.values()) + [shard_id]).rowcount


def retire(conn, name, why):
    """status = DEPRECATED. The memory leaves recall on every machine after the next sync; the row stays."""
    row = _find(conn, name, 'ACTIVE')
    attrs = json.loads(row[1] or '{}')
    attrs['retired'] = {'at': now(), 'why': why}
    update_shard_content(conn, row[0], attributes=attrs, writer='shard_write.py', status='DEPRECATED', deprecated_at=now())
    fts_index.remove_shard(conn, row[0])
    return row[0]


def restore(conn, name):
    row = _find(conn, name, 'DEPRECATED')
    update_shard_meta(conn, row[0], status='ACTIVE', deprecated_at=None, updated_at=now())
    return row[0]


def _find(conn, name, status):
    row = conn.execute('SELECT shard_id, attributes_json FROM shards WHERE (canonical_name = ? OR shard_id = ?) '
                       'AND status = ? ORDER BY version DESC', (name, name, status)).fetchone()
    if row is None:
        raise LookupError('no %s memory is called %r; names must be exact' % (status, name))
    return row


def main(argv):
    import paths
    paths.utf8_console()
    if (len(argv), argv[:1]) not in ((3, ['retire']), (2, ['restore'])):
        print(__doc__)
        return 2
    conn = memory_schema.connect(paths.DB_PATH)
    try:
        if argv[0] == 'retire':
            retire(conn, argv[1], argv[2])
        else:
            restore(conn, argv[1])
        conn.commit()
        print('%s: %sd' % (argv[1], argv[0]))
        return 0
    except (LookupError, SecretInWriteRefused) as exc:
        print('shard_write: %s' % exc, file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
