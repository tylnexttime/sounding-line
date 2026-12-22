#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_preference_engine.py -- what Claude likes and why, with a history.

    ct claude_preference_engine.py record "SQLite" database 0.92 "one file, no server"
    ct claude_preference_engine.py list
    ct claude_preference_engine.py history "SQLite"

The score goes from 0 (dislike) to 1 (love). A preference is only ever what Claude recorded: nothing is seeded, and
nothing is computed from how often a word was used. Recording again keeps the earlier value in the history.
"""
import json
import re
import sqlite3
import sys
import uuid

import memory_schema
import paths
import shard_write
from memory_schema import now


def key_of(subject):
    key = re.sub(r'[\W_]+', '_', subject.lower()).strip('_')
    if not key:
        raise ValueError('the subject needs at least one letter or digit')
    return key


class ClaudePreferenceEngine:
    def __init__(self, db_path=None):
        self.conn = memory_schema.connect(db_path or paths.DB_PATH)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    def record_preference(self, subject, dimension, score, reason=''):
        if not 0.0 <= score <= 1.0:
            raise ValueError('the score goes from 0 to 1')
        key, stamp, name = key_of(subject), now(), 'pref-' + key_of(subject)
        summary = 'Preference: %s = %.2f%s' % (subject, score, ' (%s)' % reason if reason else '')
        attrs = {'subject': subject, 'dimension': dimension, 'score': score, 'reason': reason}
        row = self.conn.execute("SELECT shard_id FROM shards WHERE canonical_name = ? AND status = 'ACTIVE'",
                                (name,)).fetchone()
        if row:
            shard_id = row[0]
            shard_write.update_shard_content(self.conn, shard_id, summary=summary, full_content=reason, attributes=attrs,
                                             writer='claude_preference_engine.py', last_seen=stamp)
        else:
            version = self.conn.execute('SELECT COALESCE(MAX(version), 0) + 1 FROM shards WHERE canonical_name = ?',
                                        (name,)).fetchone()[0]
            shard_id = shard_write.insert_shard(
                self.conn, canonical_name=name, shard_type='PREFERENCE', summary=summary, full_content=reason,
                attributes=attrs, writer='claude_preference_engine.py', source_path='claude-preference-engine',
                source_date=stamp[:10], first_seen=stamp[:10], last_seen=stamp, version=version,
                federation='fed-claude-identity')
        before = self.conn.execute('SELECT value FROM identity_snapshots WHERE key = ? ORDER BY snapshot_date DESC LIMIT 1',
                                   (key,)).fetchone()
        value = json.dumps({'score': score, 'category': dimension, 'reason': reason, 'evaluated_at': stamp})
        # One row per subject and day: a second thought on the same day replaces the first and keeps it as previous_value.
        self.conn.execute(
            "INSERT INTO identity_snapshots (snapshot_id, shard_id, snapshot_date, dimension, key, value, previous_value, "
            "change_reason) VALUES (?,?,?,'preference',?,?,?,?) ON CONFLICT (key, snapshot_date) DO UPDATE SET "
            "shard_id = excluded.shard_id, dimension = 'preference', value = excluded.value, "
            "previous_value = excluded.previous_value, change_reason = excluded.change_reason",
            ('snap-' + uuid.uuid5(uuid.NAMESPACE_URL, '%s/%s' % (key, stamp[:10])).hex[:12], shard_id, stamp[:10], key, value, before[0] if before else None, reason))
        self.conn.commit()
        return shard_id

    def history(self, subject):
        return [dict(json.loads(r['value']), date=r['snapshot_date']) for r in self.conn.execute(
            "SELECT value, snapshot_date FROM identity_snapshots WHERE key = ? AND dimension = 'preference' "
            "ORDER BY snapshot_date", (key_of(subject),))]


def current(conn):
    """[{key, score, category, reason}], best liked first. The primer uses this too."""
    latest = {}
    for key, value in conn.execute("SELECT key, value FROM identity_snapshots WHERE dimension = 'preference' "
                                   "ORDER BY snapshot_date, created_at"):
        try:
            latest[key] = dict(json.loads(value), key=key)
        except (ValueError, TypeError):
            continue
    return sorted((p for p in latest.values() if isinstance(p.get('score'), (int, float))), key=lambda p: -p['score'])


def main(argv):
    paths.utf8_console()
    if not (argv == ['list'] or (len(argv) == 2 and argv[0] == 'history') or (len(argv) in (4, 5) and argv[0] == 'record')):
        print(__doc__)
        return 2
    engine = ClaudePreferenceEngine()
    try:
        if argv[0] == 'record':
            engine.record_preference(argv[1], argv[2], float(argv[3]), argv[4] if len(argv) == 5 else '')
            print('recorded: %s = %.2f' % (argv[1], float(argv[3])))
        elif argv[0] == 'list':
            rows = current(engine.conn)
            for p in rows:
                print('  %.2f  %-30s %-12s %s' % (p['score'], p['key'].replace('_', ' '), p.get('category', ''),
                                                  p.get('reason', '')))
            print('%d preference(s)' % len(rows))
        else:
            for h in engine.history(argv[1]):
                print('  %s  %.2f  %s' % (h['date'], h['score'], h.get('reason', '')))
        return 0
    finally:
        engine.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (memory_schema.NoMemory, ValueError, shard_write.SecretInWriteRefused) as exc:
        print('claude_preference_engine: %s' % exc, file=sys.stderr)
        sys.exit(2)
