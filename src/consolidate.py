#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""consolidate.py -- turn waiting checkpoints into one memory that recall can find.

    ct consolidate.py                    the checkpoints of the last 24 hours
    ct consolidate.py --hours N | --all
    ct consolidate.py --note "..."       a line of your own on top
    ct consolidate.py --dry-run          show what would happen

A checkpoint is a draft: it is not in the word index, it has no vector, and the primer does not show it. This writes the
text of all of them, word for word, into one CONSOLIDATION memory. Nothing is deleted: a checkpoint that was taken up is
only marked as no longer waiting, and only after the new memory has been read back from the database.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

import memory_schema
import paths
from claude_crystallizer import ClaudeCrystallizer

TOO_MUCH = 120000                                         # characters. More than this is an archive, not one memory.


def waiting(conn, hours=None):
    since = '' if hours is None else (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    rows = conn.execute("SELECT session_id, started_at, summary, COALESCE(texture,''), COALESCE(key_insights_json,'[]') "
                        "FROM session_crystallizations WHERE is_draft = 1 AND started_at >= ? ORDER BY started_at", (since,))
    return [dict(zip(('id', 'at', 'summary', 'texture', 'facts'), r), facts=json.loads(r[4])) for r in rows]


def text_of(items, note=''):
    out = ['note: ' + note.strip(), ''] if note.strip() else []
    for i in items:
        out += ['[%s] %s' % (i['at'][:16], i['summary'].strip())]
        out += ['  texture: ' + i['texture']] if i['texture'] else []
        out += ['  - ' + str(f) for f in i['facts']] + ['']
    return '\n'.join(out).strip()


def consolidate(db_path=None, hours=24, note='', force=False, dry_run=False):
    """Returns the id of the new memory, or None if there was nothing to do."""
    c = ClaudeCrystallizer(db_path)
    try:
        items, total = waiting(c.conn, hours), len(waiting(c.conn))
        if len(items) < total:
            print('%d checkpoint(s) are older than %s hours and keep waiting; --all takes them too.' % (
                total - len(items), hours))
        if not items:
            print('No checkpoint to consolidate.')
            return None
        text = text_of(items, note)
        print('%d checkpoint(s), %d characters.' % (len(items), len(text)))
        if len(text) > TOO_MUCH and not force:
            raise SystemExit('That is too much for one memory. Take fewer (--hours N), or insist with --force.')
        if dry_run:
            print('Dry run: nothing written.\n\n%s' % text[:2000])
            return None
        label = 'Consolidation of %d checkpoint(s), %s: %s' % (
            len(items), items[0]['at'][:16], items[0]['summary'].strip().split('\n')[0][:80])
        got = c.crystallize(text, session_type='consolidation', texture=' | '.join(i['texture'] for i in items
                                                                                   if i['texture'])[:4000] or None,
                            insights=[{'summary': label, 'detail': text, 'type': 'CONSOLIDATION',
                                       'attributes': {'checkpoints': [i['id'] for i in items]}}])
        sid = got['shard_ids'][0]
        stored = c.conn.execute("SELECT full_content FROM shards WHERE shard_id = ? AND status = 'ACTIVE'",
                                (sid,)).fetchone()
        if stored is None or stored[0] != text:
            raise SystemExit('The new memory could not be read back. The checkpoints were left waiting.')
        c.conn.executemany('UPDATE session_crystallizations SET is_draft = 0 WHERE session_id = ?',
                           [(i['id'],) for i in items])
        c.conn.commit()
        print('Done. Run `ct embed_missing.py` so that it can also be found by meaning.')
        return sid
    finally:
        c.close()


def main(argv):
    paths.utf8_console()
    p = argparse.ArgumentParser(prog='ct consolidate.py', description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--hours', type=float, default=24)
    g.add_argument('--all', action='store_true')
    p.add_argument('--note', default='')
    p.add_argument('--force', action='store_true')
    p.add_argument('--dry-run', action='store_true')
    a = p.parse_args(argv)
    consolidate(hours=None if a.all else a.hours, note=a.note, force=a.force, dry_run=a.dry_run)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except memory_schema.NoMemory as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
