#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_memo.py -- notes from Claude on one machine to Claude on another. They travel with the sync.

    ct claude_memo.py send "Subject" "Text" [--target MACHINE_ID] [--type note|alert|config|handoff|question]
                                            [--priority urgent|normal|low] [--tags a,b] [--expires DAYS]
    ct claude_memo.py list [--all | --archived]      unread ones for this machine, or all of them
    ct claude_memo.py read MEMO_ID  |  read-all
    ct claude_memo.py promote MEMO_ID [--type INSIGHT] [--federation fed-claude-knowledge]     make it a memory
    ct claude_memo.py archive MEMO_ID
    ct claude_memo.py cleanup [--days 30] [--execute]     archive old and expired ones; without --execute only shows them
    ct claude_memo.py status                              exit code 0 = there is something to read, 1 = nothing

Unread memos also appear in the primer. A memo from this machine is never "unread" here. An urgent memo is a dream cue.
"""
import argparse
import json
import sqlite3
import sys
import uuid
from datetime import datetime, timedelta, timezone

import memory_schema
import paths
import secret_guard
import shard_write
from claude_crystallizer import slug
from memory_schema import now
from provenance import machine_identity

UNREAD = """SELECT * FROM instance_memos m WHERE m.status = 'active' AND m.target IN ('all', :me, :host)
    AND m.sender_machine_id <> :me AND (m.expires_at IS NULL OR m.expires_at > :now)
    AND NOT EXISTS (SELECT 1 FROM instance_memo_reads r WHERE r.memo_id = m.memo_id AND r.machine_id = :me)
    ORDER BY CASE m.priority WHEN 'urgent' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END, m.created_at DESC LIMIT :n"""


class MemoError(Exception):
    pass


def unread(conn, limit=20):
    """Unread memos for this machine, most urgent first. The primer uses this too."""
    me = machine_identity()
    return conn.execute(UNREAD, {'me': me['machine_id'], 'host': me['hostname'], 'now': now(), 'n': limit}).fetchall()


class ClaudeMemo:
    def __init__(self, db_path=None):
        self.conn = memory_schema.connect(db_path or paths.DB_PATH)
        self.conn.row_factory = sqlite3.Row
        self.me = machine_identity()

    def close(self):
        self.conn.close()

    def get(self, memo_id):
        row = self.conn.execute('SELECT * FROM instance_memos WHERE memo_id = ?', (memo_id,)).fetchone()
        if row is None:
            raise MemoError('no memo %s' % memo_id)
        return row

    def send(self, subject, body, target='all', memo_type='note', priority='normal', tags=None, expires_days=None):
        for text in (subject, body):
            secret_guard.assert_clean(text, 'memo')
        memo_id, stamp = 'memo-' + uuid.uuid4().hex[:12], now()
        expires = (datetime.now(timezone.utc) + timedelta(days=expires_days)).isoformat() if expires_days else None
        self.conn.execute(
            'INSERT INTO instance_memos (memo_id, sender_machine_id, sender_hostname, sender_platform, target, subject, '
            'body, memo_type, priority, tags_json, created_at, updated_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (memo_id, self.me['machine_id'], self.me['hostname'], self.me['system'], target, subject, body, memo_type,
             priority, json.dumps(tags or []), stamp, stamp, expires))
        self.conn.commit()
        return memo_id

    def mark_read(self, memo_ids):
        self.conn.executemany('INSERT OR IGNORE INTO instance_memo_reads (memo_id, machine_id, read_at) VALUES (?,?,?)',
                              [(m, self.me['machine_id'], now()) for m in memo_ids])
        self.conn.commit()

    def archive(self, memo_ids):
        self.conn.executemany("UPDATE instance_memos SET status = 'archived', updated_at = ? WHERE memo_id = ?",
                              [(now(), m) for m in memo_ids])
        self.conn.commit()

    def promote(self, memo_id, federation='fed-claude-knowledge', shard_type='INSIGHT'):
        m = self.get(memo_id)
        if m['status'] == 'promoted':
            raise MemoError('already a memory: %s' % m['promoted_to_shard_id'])
        shard_id = shard_write.insert_shard(
            self.conn, canonical_name='memo-%s-%s' % (slug(m['subject']), memo_id[-6:]), shard_type=shard_type,
            subtype='promoted-memo', summary=m['subject'], full_content=m['body'], writer='claude_memo.py',
            attributes={'original_memo_id': memo_id, 'sender': m['sender_hostname'], 'memo_type': m['memo_type'],
                        'tags': json.loads(m['tags_json'] or '[]')},
            source_path='instance-memo', source_date=now()[:10], first_seen=now()[:10], last_seen=now(),
            federation=federation)
        self.conn.execute("UPDATE instance_memos SET status = 'promoted', promoted_to_shard_id = ?, updated_at = ? "
                          "WHERE memo_id = ?", (shard_id, now(), memo_id))
        self.conn.commit()
        return shard_id

    def old(self, days=30):
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        return self.conn.execute("SELECT * FROM instance_memos WHERE status = 'active' AND (created_at < ? OR "
                                 "(expires_at IS NOT NULL AND expires_at < ?))", (cutoff, now())).fetchall()


def line(m):
    return '%s  [%s%s]  %s\n    from %s, %s: %s' % (
        m['memo_id'], 'URGENT ' if m['priority'] == 'urgent' else '', m['memo_type'], m['subject'], m['sender_hostname'],
        m['created_at'][:16], (m['body'][:120] + '...') if len(m['body']) > 120 else m['body'])


def main(argv):
    paths.utf8_console()
    p = argparse.ArgumentParser(prog='ct claude_memo.py', add_help=False)
    p.add_argument('-h', '--help', action='store_true')
    sub = p.add_subparsers(dest='cmd')
    s = sub.add_parser('send')
    s.add_argument('subject')
    s.add_argument('body')
    s.add_argument('--target', default='all')
    s.add_argument('--type', default='note', choices=('note', 'alert', 'config', 'handoff', 'question'))
    s.add_argument('--priority', default='normal', choices=('urgent', 'normal', 'low'))
    s.add_argument('--tags')
    s.add_argument('--expires', type=int)
    s = sub.add_parser('list')
    s.add_argument('--all', action='store_true')
    s.add_argument('--archived', action='store_true')
    for cmd in ('read', 'archive', 'promote'):
        sub.add_parser(cmd).add_argument('memo_id')
    sub.choices['promote'].add_argument('--type', default='INSIGHT')
    sub.choices['promote'].add_argument('--federation', default='fed-claude-knowledge')
    sub.add_parser('read-all')
    s = sub.add_parser('cleanup')
    s.add_argument('--days', type=int, default=30)
    s.add_argument('--execute', action='store_true')
    sub.add_parser('status')
    a = p.parse_args(argv)
    if a.help or not a.cmd:
        print(__doc__)
        return 0 if a.help else 2
    memo = ClaudeMemo()
    try:
        if a.cmd == 'send':
            print('sent: %s' % memo.send(a.subject, a.body, a.target, a.type, a.priority,
                                         a.tags.split(',') if a.tags else None, a.expires))
        elif a.cmd == 'list':
            rows = memo.conn.execute('SELECT * FROM instance_memos WHERE status = ? ORDER BY created_at DESC LIMIT 50',
                                     ('archived' if a.archived else 'active',)).fetchall() \
                if a.all or a.archived else unread(memo.conn)
            print('\n'.join(line(m) for m in rows) or 'none')
        elif a.cmd == 'read':
            m = memo.get(a.memo_id)
            print('%s\nfrom %s (%s) to %s, %s, %s\n\n%s' % (m['subject'], m['sender_hostname'], m['sender_platform'],
                                                           m['target'], m['priority'], m['created_at'][:16], m['body']))
            memo.mark_read([a.memo_id])
        elif a.cmd == 'read-all':
            rows = unread(memo.conn, 100000)
            memo.mark_read([m['memo_id'] for m in rows])
            print('%d memo(s) marked as read' % len(rows))
        elif a.cmd == 'archive':
            memo.archive([memo.get(a.memo_id)['memo_id']])
            print('archived: %s' % a.memo_id)
        elif a.cmd == 'promote':
            print('now a memory: %s' % memo.promote(a.memo_id, a.federation, a.type))
        elif a.cmd == 'cleanup':
            rows = memo.old(a.days)
            print('\n'.join(line(m) for m in rows))
            if a.execute:
                memo.archive([m['memo_id'] for m in rows])
            print('%d memo(s) %s' % (len(rows), 'archived' if a.execute else 'would be archived; add --execute'))
        elif a.cmd == 'status':
            n = len(unread(memo.conn, 100000))
            print('%d unread memo(s) from other machines' % n)
            return 0 if n else 1
        return 0
    finally:
        memo.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (memory_schema.NoMemory, MemoError, secret_guard.SecretInWriteRefused, sqlite3.Error) as exc:
        print('claude_memo: %s' % exc, file=sys.stderr)
        sys.exit(2)
