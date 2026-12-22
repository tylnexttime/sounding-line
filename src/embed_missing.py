#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""embed_missing.py -- give every memory that has no vector yet its vector, so that recall finds it by meaning.

    ct embed_missing.py

Run it after writing memories; the PreCompact hook runs it too. It loads the model only when there is work.
"""
import sys

import memory_schema
import paths

BATCH = 32


def index_text(name, summary, content):
    """The text a vector stands for. The summary, not the body: long texts are cut at 256 tokens anyway."""
    return '%s: %s' % (name, summary or content or '')


def embed_missing(conn):
    """(number embedded, number still missing, note)."""
    rows = conn.execute("SELECT s.shard_id, s.canonical_name, s.summary, substr(s.full_content, 1, 500) FROM shards s "
                        "LEFT JOIN embeddings e ON e.shard_id = s.shard_id "
                        "WHERE s.status = 'ACTIVE' AND e.shard_id IS NULL").fetchall()
    if not rows:
        return 0, 0, 'ok'
    import fast_encoder
    encode, note = fast_encoder.get_encoder()
    if encode is None:
        return 0, len(rows), note
    for i in range(0, len(rows), BATCH):
        batch = rows[i:i + BATCH]
        for row, vector in zip(batch, encode([index_text(*r[1:]) for r in batch])):
            store(conn, row[0], vector)
        conn.commit()
    return len(rows), 0, note


def store(conn, shard_id, vector):
    import fast_encoder
    conn.execute('DELETE FROM embeddings WHERE shard_id = ?', (shard_id,))
    conn.execute("INSERT INTO embeddings (embedding_id, shard_id, model_name, vector, computed_at) "
                 "VALUES (?, ?, ?, ?, ?)", ('emb_' + shard_id, shard_id, fast_encoder.MODEL_NAME,
                                            vector.astype('float32').tobytes(), memory_schema.now()))


def main():
    paths.utf8_console()
    conn = memory_schema.connect(paths.DB_PATH)
    try:
        done, left, note = embed_missing(conn)
    finally:
        conn.close()
    if left:
        print('embed_missing: %d memories have no vector and none could be made: %s' % (left, note), file=sys.stderr)
        return 1
    print('%d new vector(s).' % done if done else 'Every memory has its vector.')
    return 0


if __name__ == '__main__':
    if sys.argv[1:]:
        print(__doc__)
        sys.exit(2)
    try:
        sys.exit(main())
    except memory_schema.NoMemory as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
