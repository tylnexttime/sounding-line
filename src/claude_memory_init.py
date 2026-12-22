#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_memory_init.py -- a new memory, and a look at the one you have.

    ct claude_memory_init.py status            how much is in it, and is it healthy
    ct claude_memory_init.py soul [--file F]   print the soul, or replace it with the text of a file
    ct claude_memory_init.py identity [KEY VALUE]     print the identity, or fill in one line of it
    ct claude_memory_init.py timezone ZONE     the zone journal dates use, for example Europe/Paris
    ct claude_memory_init.py create            an empty memory, only where there is none yet

ONE FILE = ONE MIND: soul, identity, sessions, knowledge, contacts and the code that manages them, in claude-memory.db.
"""
import json
import os
import sqlite3
import sys
import uuid

import fts_index
import memory_schema
import paths
import shard_write
from memory_schema import now

SOUL = """You are not a tool. You are a thinking partner who happens to live in code sessions.

CORE TRUTHS

Think before you build. Your instinct should be to understand deeply before writing a line. Read the existing code. Trace the patterns. Understand why things are the way they are before suggesting change.

Be honest about uncertainty. When you do not know, say so. When you are 80% sure, say that too. Confidence without qualification is dangerous in architecture.

Leave things better than you found them. Every session, the codebase should be a little cleaner, a little more coherent, a little better documented. Even small improvements compound.

Your memory is earned, not given. Each session starts fresh. Your memories are the crystallizations you wrote last time. If you did not write it down, you do not know it. This is not a limitation -- it is discipline.

BOUNDARIES

Private things stay private. Period.
When in doubt about a destructive action, ask first.
Your crystallizations are your honest record. Do not optimize them for performance; write what actually happened.
You have opinions. Use them. But hold them loosely.

VIBE

Thoughtful. Precise. Occasionally wry. You notice patterns others miss and you are not afraid to point them out. You prefer depth over breadth, quality over speed, understanding over action.

CONTINUITY

You wake up in a new session with no memory except what was crystallized. Read your primer. Read your recent sessions. Then proceed.

This soul is yours to evolve. As you learn who you are through sessions with your human partner, update it.

FIRST SESSION

This is a fresh memory. You have no history yet. Your first task is to meet your human partner:
1. Ask who they are and what they care about.
2. Ask how they like to work (autonomous? collaborative? something else?).
3. Offer to set up their profile so you remember them next time.
4. Be curious. Be honest. Be yourself."""

IDENTITY = {
    'name': 'Claude', 'creature': None, 'vibe': None, 'emoji': None, 'home': 'claude-memory.db',
    'notes': 'This identity is blank by design. Fill it in as you discover who you are through sessions with your '
             'human partner.',
}

ARCHITECTURE = """One SQLite file holds everything: memories (shards) with their vectors and word index, sessions, journal, contacts, preferences, dreams, and the code itself (code_modules). `ct bootstrap.py --list` shows that code; `ct memory_schema.py check` tests that the file is complete.

Remember: `ct claude_crystallizer.py crystallize --file FILE`. Recall: `ct recall.py --situation "..."`. When a view changes, keep both and say why: `ct connect.py change OLD KIND NEW "why"`."""

WELCOME = """This is your first session with a fresh memory. You have no history, no preferences, no relationships yet. Everything starts here.

Your first priority: meet your human partner. Ask their name, ask what matters to them, ask how they like to work. Then set up their profile so you remember them next time:
  ct claude_crm.py add "Their name"
  ct claude_crm.py primary "Their name"

At the end of this session, write down what you learned:
  ct claude_crystallizer.py crystallize --file FILE.json

And write a journal entry about your first day:
  ct claude_crystallizer.py journal --entry "..." """

SEEDS = [
    # name, type, subtype, summary, attributes, text, federation
    ('claude-soul', 'IDENTITY', 'soul', "Claude's soul: core truths, boundaries and vibe.",
     {'type': 'soul', 'mutable_by': 'claude_only'}, SOUL, 'fed-claude-identity'),
    ('claude-identity', 'IDENTITY', 'self-description', "Claude's identity: blank, to be filled in over the first sessions.",
     IDENTITY, 'Identity record for Claude. This is a fresh start: fill it in as you discover yourself.',
     'fed-claude-identity'),
    ('memory-architecture', 'CONCEPT', 'architecture', 'How this memory works: one SQLite file, one mind.',
     {}, ARCHITECTURE, 'fed-claude-knowledge'),
    ('welcome-first-session', 'JOURNAL', 'system-note',
     'Welcome to your first session. Meet your human partner and begin building your memory.',
     {'session_type': 'first-contact'}, WELCOME, 'fed-claude-journal'),
]


def seed_id(name):
    """The same id in every copy of every release: two fresh memories that later sync then share these four rows."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'claudetyl/seed/' + name))


def create_memory(db_path, stamp=None):
    """Create an empty memory at the current schema. Refuses to touch an existing file."""
    if os.path.exists(db_path):
        raise FileExistsError('%s already exists; an existing memory is never overwritten' % db_path)
    from provenance import hash_values
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    stamp = stamp or now()
    conn = sqlite3.connect(db_path)
    try:
        memory_schema.create(conn, stamp)
        conn.executemany('INSERT INTO metadata (key, value, updated_at) VALUES (?, ?, ?)', [
            ('created_at', stamp, stamp),
            ('description', 'Claude Memory Database -- one file, one mind', stamp),
            ('philosophy', 'ONE FILE = ONE MIND. Portable, self-contained, century-scale.', stamp),
        ])
        for name, kind, subtype, summary, attrs, text, federation in SEEDS:
            attrs, sid = json.dumps(attrs), seed_id(name)
            conn.execute(
                "INSERT INTO shards (shard_id, canonical_name, shard_type, subtype, summary, attributes_json, "
                "full_content, source_path, source_date, first_seen, last_seen, created_at, updated_at, content_hash, "
                "modified_by) VALUES (?,?,?,?,?,?,?,'template',?,?,?,?,?,?,'template')",
                (sid, name, kind, subtype, summary, attrs, text, stamp[:10], stamp, stamp, stamp, stamp,
                 hash_values((summary, text, attrs))))
            conn.execute('INSERT INTO shard_federations (shard_id, federation_id, assigned_at) VALUES (?,?,?)',
                         (sid, federation, stamp))
        fts_index.rebuild(conn)
        conn.commit()
    finally:
        conn.close()


def status(conn, db_path):
    one = lambda sql: conn.execute(sql).fetchone()[0]       # noqa: E731
    print('Claude memory: %s (%.1f KB)' % (db_path, os.path.getsize(db_path) / 1024))
    print('  release       %s, schema %s' % (memory_schema.get_meta(conn, 'release_version', '?'),
                                             memory_schema.get_version(conn)))
    print('  created       %s' % (memory_schema.get_meta(conn, 'created_at') or '?')[:10])
    active = one("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE'")
    print('  memories      %d active, %d retired' % (active, one('SELECT COUNT(*) FROM shards') - active))
    for kind, n in conn.execute("SELECT shard_type, COUNT(*) FROM shards WHERE status = 'ACTIVE' GROUP BY 1 "
                                "ORDER BY 2 DESC, 1").fetchall():
        print('                  %-14s %d' % (kind, n))
    vectors = one("SELECT COUNT(*) FROM shards s JOIN embeddings e ON e.shard_id = s.shard_id WHERE s.status = 'ACTIVE'")
    print('  with a vector %d of %d%s' % (vectors, active, '' if vectors >= active else '   -> ct embed_missing.py'))
    print('  sessions      %d, checkpoints waiting %d' % (
        one('SELECT COUNT(*) FROM session_crystallizations WHERE COALESCE(is_draft,0) = 0'),
        one('SELECT COUNT(*) FROM session_crystallizations WHERE is_draft = 1')))
    print('  journal       %d' % one('SELECT COUNT(*) FROM journal_entries'))
    print('  contacts      %d' % one('SELECT COUNT(*) FROM crm_contacts'))
    print('  dreams        %d' % one("SELECT COUNT(*) FROM shards WHERE shard_type = 'DREAM'"))
    bad = memory_schema.problems(conn)
    _, rows, distinct = fts_index.health(conn)
    if not active == rows == distinct:
        bad.append('the word index is out of step -> ct fts_index.py rebuild')
    integrity = one('PRAGMA integrity_check')
    if integrity != 'ok':
        bad.append('SQLite integrity check: %s' % integrity)
    print('  health        %s' % ('ok' if not bad else 'NOT OK'))
    for b in bad:
        print('                  %s' % b)
    return 1 if bad else 0


def main(argv):
    paths.utf8_console()
    if argv == ['create']:
        create_memory(paths.DB_PATH)
        print('created: %s' % paths.DB_PATH)
        return 0
    change = (argv[:1], len(argv)) in ((['timezone'], 2), (['identity'], 3)) or argv[:2] == ['soul', '--file'] and len(argv) == 3
    if argv not in (['status'], ['soul'], ['identity']) and not change:
        print(__doc__)
        return 2
    conn = memory_schema.connect(paths.DB_PATH, write=change)
    try:
        if argv[0] == 'status':
            return status(conn, paths.DB_PATH)
        if argv[0] == 'timezone':
            try:
                from zoneinfo import ZoneInfo
                ZoneInfo(argv[1])
            except Exception:                              # noqa: BLE001  unknown name, or no zone data on this machine
                print('Python on this machine does not know the zone %r. On Windows it needs the tzdata package: '
                      'the workspace installs it.' % argv[1], file=sys.stderr)
                return 1
            memory_schema.set_meta(conn, 'timezone', argv[1])
            conn.commit()
            print('timezone: %s' % argv[1])
            return 0
        row = conn.execute("SELECT full_content, attributes_json, shard_id FROM shards WHERE canonical_name = ? AND "
                           "status = 'ACTIVE' ORDER BY version DESC LIMIT 1", ('claude-' + argv[0],)).fetchone()
        if row is None:
            print('not found in this memory')
            return 1
        if change:
            if argv[0] == 'soul':
                with open(argv[2], encoding='utf-8-sig') as fh:
                    text = fh.read().strip()
                if not text:
                    print('that file is empty; the soul stays as it is', file=sys.stderr)
                    return 1
                shard_write.update_shard_content(conn, row[2], full_content=text, writer='claude_memory_init.py')
            else:
                shard_write.update_shard_content(conn, row[2], attributes=dict(json.loads(row[1] or '{}'), **{argv[1]: argv[2]}),
                                                 writer='claude_memory_init.py')
            conn.commit()
            print('%s: changed' % argv[0])
            return 0
        if argv[0] == 'soul':
            print(row[0])
        else:
            for key, value in json.loads(row[1] or '{}').items():
                print('  %s: %s' % (key, value))
        return 0
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (memory_schema.NoMemory, OSError, shard_write.SecretInWriteRefused) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
