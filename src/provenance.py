#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""provenance.py -- how two machines can tell whose version of a row is newer, without guessing.

Four tables carry three extra columns: content_hash (of the row as it is), prev_content_hash (of the row before the
last change) and modified_by (the machine that changed it). If the other machine's prev_content_hash is my content_hash,
it started from what I have and moved on: take it. If neither descends from the other, both changed it: a conflict.
"""
import functools
import hashlib
import platform
import uuid

from paths import bench_id

# table: (primary key, the columns the hash covers)
PROVENANCE_TABLES = {
    'shards': ('shard_id', ('summary', 'full_content', 'attributes_json')),
    'crm_contacts': ('contact_id', ('relationship_summary', 'preferences_json', 'notes')),
    'code_modules': ('module_name', ('source_code',)),
    'metadata': ('key', ('value',)),
}


def hash_values(values):
    """SHA-256, first 16 hex digits, of the values joined by NUL. NULL and '' count as the same."""
    return hashlib.sha256('\x00'.join(str(v or '') for v in values).encode('utf-8', errors='replace')).hexdigest()[:16]


def row_hashes(conn, table, schema='main'):
    """{primary key: hash of what the row says NOW}, for a whole table. The stored hash is only a claim about this."""
    pk, cols = PROVENANCE_TABLES[table]
    rows = conn.execute('SELECT [%s], %s FROM %s.[%s]' % (pk, ', '.join('[%s]' % c for c in cols), schema, table))
    return {r[0]: hash_values(r[1:]) for r in rows.fetchall()}


def restamp(conn, table, key):
    """Call after changing a hashed column: the old hash becomes prev_content_hash, the new content gets its own."""
    pk, cols = PROVENANCE_TABLES[table]
    row = conn.execute('SELECT content_hash, prev_content_hash, %s FROM [%s] WHERE [%s] = ?' % (
        ', '.join('[%s]' % c for c in cols), table, pk), (key,)).fetchone()
    if row is None:
        return
    old, prev, new = row[0], row[1], hash_values(tuple(row)[2:])
    conn.execute('UPDATE [%s] SET content_hash = ?, prev_content_hash = ?, modified_by = ? WHERE [%s] = ?' % (table, pk),
                 (new, prev if old == new else old, machine_identity()['machine_id'], key))


@functools.lru_cache(maxsize=1)
def machine_identity():
    """This machine, as it is written into modified_by, memos and the sync manifest. No address is looked up or sent."""
    node = uuid.getnode()
    # Without a readable hardware address Python makes one up, a new one in every process, and marks it with this bit.
    mac = '' if node >> 40 & 1 else '-' + ':'.join(('%012x' % node)[i:i + 2] for i in range(0, 12, 2))
    return {'hostname': bench_id(), 'system': platform.system(), 'machine_id': bench_id() + mac}
