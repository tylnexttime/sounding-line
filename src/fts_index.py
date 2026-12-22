#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fts_index.py -- the full-text index over ACTIVE memories: table `search_index`.

    ct fts_index.py            compare the index with the memories
    ct fts_index.py rebuild    build it again from the memories

It is derived: everything in it comes from `shards`. An fts5 table has no unique key, so INSERT OR REPLACE would only
append a second copy; index_shard therefore deletes first. Whole words, not trigrams: with trigrams a search for "hive"
returns every "archive".
"""
import re
import sys

TABLE = 'search_index'


def index_shard(conn, shard_id, canonical_name, summary, full_content, source_path):
    remove_shard(conn, shard_id)
    conn.execute('INSERT INTO search_index (shard_id, canonical_name, summary, full_content, source_path) '
                 'VALUES (?,?,?,?,?)', (shard_id, canonical_name or '', summary or '', full_content or '', source_path or ''))


def remove_shard(conn, shard_id):
    conn.execute('DELETE FROM search_index WHERE shard_id = ?', (shard_id,))


def rebuild(conn):
    """Empty and refill. Run after every merge: a count would not notice a changed text. Returns the number of rows."""
    conn.execute('DELETE FROM search_index')
    conn.execute("INSERT INTO search_index (shard_id, canonical_name, summary, full_content, source_path) "
                 "SELECT shard_id, canonical_name, COALESCE(summary,''), COALESCE(full_content,''), "
                 "COALESCE(source_path,'') FROM shards WHERE status = 'ACTIVE'")
    conn.execute("INSERT INTO search_index (search_index) VALUES ('optimize')")
    return conn.execute('SELECT COUNT(*) FROM search_index').fetchone()[0]


def health(conn):
    """(active memories, index rows, distinct memories in the index). All three are equal when it is healthy."""
    active = conn.execute("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE'").fetchone()[0]
    return (active,) + tuple(conn.execute('SELECT COUNT(*), COUNT(DISTINCT shard_id) FROM search_index').fetchone())


def match_any(words):
    """A safe MATCH expression: any of the words. Quoted, because a hyphen or a colon is fts5 syntax."""
    return ' OR '.join('"%s"' % w.replace('"', '""') for w in words)


def words_of(text):
    """Whole words, lower case, in any script."""
    return re.findall(r'[^\W_]+', (text or '').lower())


def main(argv):
    import memory_schema
    import paths
    paths.utf8_console()
    if argv not in ([], ['rebuild']):
        print(__doc__)
        return 2
    conn = memory_schema.connect(paths.DB_PATH, write=bool(argv))
    try:
        if argv:
            print('rebuilt: %d memories indexed' % rebuild(conn))
            conn.commit()
        active, rows, distinct = health(conn)
        ok = active == rows == distinct
        print('%s: %d active memories, %d index rows, %d distinct' % ('ok' if ok else 'OUT OF STEP', active, rows, distinct))
        return 0 if ok else 1
    finally:
        conn.close()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
