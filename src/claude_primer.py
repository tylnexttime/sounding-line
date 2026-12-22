#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_primer.py -- what Claude reads on waking up: who it is, whom it works with, what happened lately.

    ct claude_primer.py generate [--working-dir DIR] [--output FILE]

With --working-dir it also shows memories that mention that project. Read-only.
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

import claude_memo
import claude_preference_engine
import memory_schema
import paths

TOO_LONG = 50000                                          # characters: beyond this a tool result may not arrive whole


class ClaudePrimer:
    def __init__(self, db_path=None):
        self.db_path = db_path or paths.DB_PATH
        self.conn = memory_schema.connect(self.db_path, write=False)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    def rows(self, sql, *args):
        return self.conn.execute(sql, args).fetchall()

    def generate(self, working_dir=None):
        parts = [p for p in (
            self.soul(), self.identity(), self.memos(), *self.sessions(), self.checkpoints(), self.preferences(),
            self.people(), self.project(working_dir) if working_dir else None,
            self.latest('Recent Decisions', 'DECISION'), self.latest('Lessons Learned', 'LESSON'),
            self.latest('Held Open', 'HELD_OPEN'), self.sync(), self.conflicts()) if p]
        text = '# Claude Session Primer\n\n_%s, from %s_\n\n%s\n' % (
            datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), self.db_path, '\n\n---\n\n'.join(parts))
        if len(text) > TOO_LONG:
            big = sorted(parts, key=len, reverse=True)[:3]
            text = '> **This primer is %d characters long and may not arrive whole.** Largest: %s. Nothing was cut.\n\n%s' % (
                len(text), ', '.join('%s (%d)' % (p.split('\n', 1)[0].strip('# '), len(p)) for p in big), text)
        return text

    @staticmethod
    def section(title, lines):
        return '## %s\n\n%s' % (title, '\n'.join(lines)) if lines else None

    def _shard(self, name, column):
        r = self.rows("SELECT %s FROM shards WHERE canonical_name = ? AND status = 'ACTIVE' ORDER BY version DESC LIMIT 1"
                      % column, name)
        return r[0][0] if r else None

    def soul(self):
        text = self._shard('claude-soul', 'full_content')
        return '## Your Soul\n\n%s' % text if text else None

    def identity(self):
        try:
            fields = json.loads(self._shard('claude-identity', 'attributes_json') or '{}')
        except ValueError:
            return None
        return self.section('Your Identity', ['- **%s**: %s' % kv for kv in fields.items() if kv[1] is not None])

    def memos(self):
        got = claude_memo.unread(self.conn, 10)
        return self.section('Messages From Other Machines (%d unread)' % len(got), [
            '- %s**%s** (%s from %s, %s)\n  > %s\n  read it: `ct claude_memo.py read %s`' % (
                'URGENT ' if m['priority'] == 'urgent' else '', m['subject'], m['memo_type'], m['sender_hostname'],
                m['created_at'][:16], ' '.join(m['body'].split())[:200], m['memo_id']) for m in got])

    def sessions(self):
        line = lambda s: '- **%s** (%s): %s%s' % (s['started_at'][:10], s['session_type'], s['summary'],     # noqa: E731
                                                  ' *%s*' % s['texture'] if s['texture'] else '')
        pinned = self.rows('SELECT * FROM session_crystallizations WHERE is_pinned = 1 ORDER BY started_at DESC LIMIT 10')
        # The pinned ones are left out in the query, not afterwards: else a run of pinned sessions empties the list.
        recent = self.rows('SELECT * FROM session_crystallizations WHERE COALESCE(is_draft,0) = 0 AND '
                           'COALESCE(is_pinned,0) = 0 ORDER BY started_at DESC LIMIT 5')
        return (self.section('Pinned Moments', [line(s) for s in pinned]),
                self.section('Recent Sessions', [line(s) for s in recent]))

    def checkpoints(self):
        n = self.rows('SELECT COUNT(*) FROM session_crystallizations WHERE is_draft = 1')[0][0]
        last = self.rows('SELECT started_at, summary FROM session_crystallizations WHERE is_draft = 1 '
                         'ORDER BY started_at DESC LIMIT 3')
        lines = ['- %s: %s' % (r[0][:16], ' '.join(r[1].split())[:300]) for r in last]
        return self.section('Checkpoints Waiting (%d)' % n,
                            lines + ['', 'Make them one memory: `ct consolidate.py`']) if n else None

    def preferences(self):
        return self.section('Your Preferences', ['- **%s**: %.2f %s' % (p['key'].replace('_', ' '), p['score'],
                                                                         p.get('reason', ''))
                                                 for p in claude_preference_engine.current(self.conn)[:12]])

    def people(self):
        """Shared context, most important first. A memory without a score is still shown, last."""
        partner = self.rows('SELECT name, relationship_summary, notes FROM crm_contacts WHERE is_primary_human = 1')
        lines = ['- **%s** is your human partner. %s' % (p['name'], ' '.join(
            t for t in (p['relationship_summary'], p['notes']) if t)[:1000]) for p in partner]
        got = self.rows("SELECT s.summary FROM shards s JOIN shard_federations f ON f.shard_id = s.shard_id "
                        "LEFT JOIN shard_scores c ON c.shard_id = s.shard_id AND c.bench_id = ? "
                        "WHERE f.federation_id = 'fed-shared-context' AND s.status = 'ACTIVE' "
                        "ORDER BY COALESCE(c.centrality, -1) DESC, s.updated_at DESC LIMIT 10", paths.bench_id())
        return self.section('What You Know About the People You Work With', lines + ['- ' + r[0] for r in got])

    def project(self, working_dir):
        name = os.path.basename(os.path.normpath(working_dir))
        got = self.rows("SELECT s.summary FROM shards s JOIN shard_federations f ON f.shard_id = s.shard_id "
                        "LEFT JOIN shard_scores c ON c.shard_id = s.shard_id AND c.bench_id = ? "
                        "WHERE f.federation_id = 'fed-claude-knowledge' AND s.status = 'ACTIVE' "
                        "AND instr(LOWER(s.summary || ' ' || COALESCE(s.full_content,'')), LOWER(?)) "
                        "ORDER BY COALESCE(c.centrality, -1) DESC LIMIT 5", paths.bench_id(), name)
        return self.section('About This Project (%s)' % name, ['- ' + r[0] for r in got])

    def latest(self, title, kind):
        """The newest five that Claude still holds; a view that ended is left to recall, which shows what replaced it."""
        got = self.rows("SELECT summary FROM shards WHERE shard_type = ? AND status = 'ACTIVE' AND NOT (json_valid("
                        "attributes_json) AND json_extract(attributes_json, '$.belief.until') IS NOT NULL) "
                        "ORDER BY created_at DESC LIMIT 5", kind)
        return self.section(title, ['- ' + r[0] for r in got])

    def sync(self):
        """A reminder, only for a memory that has synced before: syncing is optional."""
        try:
            with open(paths.SYNC_STATE_PATH, encoding='utf-8') as fh:
                last = datetime.fromisoformat(json.load(fh)['last_synced_at'])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        days = (datetime.now(timezone.utc) - last).total_seconds() / 86400
        return '## Sync\n\nThe last sync was %.1f days ago. `ct claude_drive_sync.py pull`' % days if days > 1 else None

    def conflicts(self):
        n = self.rows('SELECT COUNT(*) FROM merge_conflicts WHERE resolved_at IS NULL')[0][0]
        return '## Merge Conflicts (%d)\n\nTwo machines changed the same memory. See them and decide: ' \
               '`ct claude_drive_sync.py conflicts`' % n if n else None


def main(argv):
    paths.utf8_console()
    p = argparse.ArgumentParser(prog='ct claude_primer.py', description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cmd', choices=('generate',))
    p.add_argument('--working-dir')
    p.add_argument('--output')
    a = p.parse_args(argv)
    primer = ClaudePrimer()
    try:
        text = primer.generate(a.working_dir)
    finally:
        primer.close()
    if a.output:
        with open(a.output, 'w', encoding='utf-8') as fh:
            fh.write(text)
        print('written: %s' % a.output)
    else:
        print(text)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except memory_schema.NoMemory as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
