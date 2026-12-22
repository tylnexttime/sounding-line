#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_crystallizer.py -- write down what a session taught, before it is gone.

    ct claude_crystallizer.py crystallize --file FILE.json      the full record of a session (shape below)
    ct claude_crystallizer.py crystallize --summary "..."       only a summary; also --type --mood --productivity
                                                                --texture --pinned
    ct claude_crystallizer.py checkpoint "..." [--texture "..."] [--facts "..." "..."]
                                                                a quick note in the middle of a session
    ct claude_crystallizer.py checkpoints [N]                   the notes not yet consolidated (consolidate.py)
    ct claude_crystallizer.py sessions [N]  |  status
    ct claude_crystallizer.py pin SESSION_ID [--unpin]          a landmark: always in the primer
    ct claude_crystallizer.py journal --entry "..." [--title "..."] [--agency 0..1] [--entropy 0..1]
                                      [--valence -1..1] [--salience 0..1] [--tags a,b] [--date YYYY-MM-DD]
    ct claude_crystallizer.py journal --file FILE.json
    ct claude_crystallizer.py journal-list [N]  |  journal-read [DATE or ID]  |  journal-stats

FILE.json for `crystallize`; only "summary" is required:
  {"summary": "what happened",               "session_type": "code",
   "lessons": ["..."],                       "self_lessons": ["what I learned about how I work"],
   "decisions": [{"summary": "...", "reasoning": "...", "alternatives": ["..."]}],
   "insights": [{"summary": "...", "detail": "...", "type": "INSIGHT", "attributes": {}, "federation": "..."}],
   "partner_insights": ["what I learned about my human partner"],
   "entity_insights": [{"name": "...", "kind": "human or nonhuman", "insight": "..."}],
   "files_touched": ["..."],                 "texture": "one line on how it felt",
   "held_open": "verbatim: what is left unresolved on purpose",
   "mood_valence": -1.0 to 1.0,  "productivity": 0.0 to 1.0,  "pinned": false,
   "started_at": "ISO time",  "ended_at": "ISO time",  "provenance": "live, reconstructed or late"}

FILE.json for `journal`; only "body" is required:
  {"body": "...", "chapter_title": "...", "agency": 0..1, "entropy": 0..1, "valence": -1..1, "salience": 0..1,
   "tags": ["..."], "entry_date": "YYYY-MM-DD", "held_open": "...", "provenance": "live"}
"""
import argparse
import inspect
import json
import re
import sqlite3
import sys
import uuid
from datetime import datetime

import memory_schema
import paths
import secret_guard
import shard_write
from memory_schema import now

# Names of the fields that arrive as tool-call parameters. If one of them turns up as a tag INSIDE a text, a parameter
# was closed wrongly: it swallowed the ones after it, which then arrive empty.
FIELDS = ('lessons', 'self_lessons', 'partner_insights', 'decisions', 'insights', 'entity_insights', 'files_touched',
          'mood_valence', 'productivity', 'texture', 'pinned', 'held_open', 'chapter_title', 'entry', 'key_facts',
          'agency', 'entropy', 'valence', 'salience')
DEBRIS = re.compile(r'<parameter\s+name="[A-Za-z_]\w*"\s*>|</parameter\s*>|</?invoke\b[^>]*>|</?(?:%s)"?\s*>'
                    % '|'.join(sorted(FIELDS, key=len, reverse=True)))


class Refused(ValueError):
    """The input is damaged. Nothing was written, and the caller still has the text."""


def as_list(value, field, shortest=2):
    """A list of texts. A bare string would be walked letter by letter and become one memory per letter, so it is split
    on '|' instead, and items of a single character are refused: nobody writes a lesson one letter long."""
    if value is None or value == '':
        return []
    if isinstance(value, str):
        value = value.split('|')
    items = [str(v).strip() for v in value if str(v).strip()]
    short = [v for v in items if len(v) < shortest]
    if short:
        raise Refused('%s holds single characters (%s). Was a string passed where a list was meant?' % (field, short[:5]))
    return items


def texts_in(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list, tuple)):
        for v in (value.values() if isinstance(value, dict) else value):
            yield from texts_in(v)


def check_input(context, **fields):
    """Refuse credentials and swallowed parameters BEFORE the first row is written."""
    for name, value in fields.items():
        for text in texts_in(value):
            secret_guard.assert_clean(text, '%s: %s' % (context, name))
            hit = DEBRIS.search(text)
            if hit:
                raise Refused('%s: the field %r contains %r, a piece of a tool call. A parameter was closed wrongly and '
                              'swallowed the ones after it. Send it again with every parameter closed.'
                              % (context, name, hit.group(0)))


def slug(text, length=40):
    return re.sub(r'[\W_]+', '-', text.lower()).strip('-')[:length].strip('-') or uuid.uuid4().hex[:12]


class ClaudeCrystallizer:
    def __init__(self, db_path=None):
        self.conn = memory_schema.connect(db_path or paths.DB_PATH)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    def _today(self):
        """The LOCAL calendar day: an entry written in the morning must not carry yesterday's UTC date."""
        zone = memory_schema.get_meta(self.conn, 'timezone')
        if zone:
            try:
                from zoneinfo import ZoneInfo
                return datetime.now(ZoneInfo(zone)).date().isoformat()
            except Exception:                              # noqa: BLE001  no zone data: use the system's own zone
                pass
        return datetime.now().astimezone().date().isoformat()

    def _shard(self, name, kind, summary, text='', attributes=None, federation='fed-claude-knowledge',
               source='claude-session', subtype=None, entity_id=None):
        """Write a memory. The same name again means the same memory: its text is updated, not doubled."""
        row = self.conn.execute("SELECT shard_id FROM shards WHERE canonical_name = ? AND status = 'ACTIVE' "
                                "ORDER BY version DESC LIMIT 1", (name,)).fetchone()
        stamp = now()
        if row:
            old = json.loads(self.conn.execute('SELECT attributes_json FROM shards WHERE shard_id = ?',
                                               (row[0],)).fetchone()[0] or '{}')
            keep = {k: old[k] for k in ('belief', 'asked_reminds_of') if k in old}    # what connect.py wrote stays
            shard_write.update_shard_content(self.conn, row[0], summary=summary, full_content=text,
                                             attributes=dict(attributes or {}, **keep), writer='crystallizer',
                                             last_seen=stamp)
            return row[0]
        version = self.conn.execute('SELECT COALESCE(MAX(version), 0) + 1 FROM shards WHERE canonical_name = ?',
                                    (name,)).fetchone()[0]             # a retired memory of this name keeps its row
        return shard_write.insert_shard(
            self.conn, canonical_name=name, shard_type=kind, subtype=subtype, summary=summary, full_content=text,
            attributes=attributes or {}, writer='crystallizer', federation=federation, source_path=source,
            source_date=stamp[:10], first_seen=stamp[:10], last_seen=stamp, entity_id=entity_id, version=version)

    def crystallize(self, summary, session_type='code', insights=None, decisions=None, lessons=None, self_lessons=None,
                    partner_insights=None, entity_insights=None, files_touched=None, mood_valence=None,
                    productivity=None, texture=None, pinned=False, started_at=None, ended_at=None, held_open=None,
                    provenance='live'):
        """Turn a session into memories. Everything or nothing: an error on the way leaves the memory as it was."""
        lessons, self_lessons = as_list(lessons, 'lessons'), as_list(self_lessons, 'self_lessons')
        partner_insights = as_list(partner_insights, 'partner_insights')
        files_touched = as_list(files_touched, 'files_touched')
        insights, decisions, entity_insights = insights or [], decisions or [], list(entity_insights or [])
        if not str(summary or '').strip():
            raise Refused('crystallize: a summary is required')
        check_input('crystallize', summary=summary, texture=texture, held_open=held_open, lessons=lessons,
                    self_lessons=self_lessons, partner_insights=partner_insights, insights=insights,
                    decisions=decisions, entity_insights=entity_insights, files_touched=files_touched)
        stamp, session_id = now(), str(uuid.uuid4())
        source = 'session-%s' % session_id[:8]
        partner = memory_schema.get_meta(self.conn, 'primary_human', 'my human partner')
        entity_insights += [{'name': partner, 'kind': 'human', 'insight': p} for p in partner_insights]
        ids = []
        try:
            for d in decisions:
                ids.append(self._shard('decision-' + slug(d['summary']), 'DECISION', d['summary'],
                                       d.get('reasoning') or d['summary'],
                                       {'reasoning': d.get('reasoning', ''), 'alternatives': d.get('alternatives', [])},
                                       source=source))
            for text in lessons:
                ids.append(self._shard('lesson-' + slug(text), 'LESSON', text, text, source=source, subtype='tech'))
            for text in self_lessons:
                ids.append(self._shard('self-lesson-' + slug(text), 'LESSON', text, text, source=source, subtype='self',
                                       federation='fed-claude-identity'))
            for i in insights:
                ids.append(self._shard('insight-' + slug(i['summary']), i.get('type') or 'INSIGHT', i['summary'],
                                       i.get('detail', ''), i.get('attributes', {}), source=source,
                                       federation=i.get('federation') or 'fed-claude-knowledge'))
            for e in entity_insights:
                kind = e.get('kind', 'human')
                ids.append(self._shard('entity-%s-%s' % (slug(e['name']), slug(e['insight'])), 'INSIGHT',
                                       '%s: %s' % (e['name'], e['insight']), e['insight'],
                                       {'entity': e['name'], 'kind': kind}, source=source, subtype='entity-preference',
                                       federation='fed-shared-context',
                                       entity_id=memory_schema.upsert_entity(self.conn, e['name'], kind)))
            if held_open and held_open.strip():
                ids.append(self._held_open(held_open, 'held-open-%s-%s' % (self._today(), session_id[:8]), source))
            self.conn.execute(
                'INSERT INTO session_crystallizations (session_id, started_at, ended_at, session_type, summary, '
                'key_insights_json, files_touched_json, decisions_json, mood_valence, productivity_score, '
                'shard_ids_created_json, texture, is_pinned, written_at, provenance, held_open) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (session_id, started_at or stamp, ended_at or stamp, session_type, summary,
                 json.dumps([i['summary'] for i in insights] + lessons + self_lessons), json.dumps(files_touched),
                 json.dumps([d['summary'] for d in decisions]), mood_valence, productivity, json.dumps(ids), texture,
                 int(bool(pinned)), stamp, provenance, held_open))
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        self._score(ids)
        print('Crystallized session %s' % session_id[:8])
        print('  Shards created: %d  (decisions %d, lessons %d, insights %d, about people %d)' % (
            len(ids), len(decisions), len(lessons) + len(self_lessons), len(insights), len(entity_insights)))
        if len(summary) > 2000 and not ids:
            print('  [WARN] a long summary and no lesson, decision or insight: did the other fields arrive? '
                  'crystallize --file avoids losing them.')
        return {'session_id': session_id, 'shards_created': len(ids), 'shard_ids': ids}

    def _held_open(self, text, name, source):
        """What was left open on purpose. The text is stored as it is, and nothing here ever fades or completes it."""
        return self._shard(name, 'HELD_OPEN', text.strip().splitlines()[0][:120], text,
                           {'held_open': True, 'author': paths.resolve_voice(), 'released_at': None},
                           federation='fed-claude-journal', source=source)

    def _score(self, ids):
        """Give new memories a first importance score. Recording must never fail because ranking did, so an error here is
        printed and no more; a memory without a score is safe, it can not be faded."""
        try:
            import memory_scoring
            memory_scoring.score(self.conn, paths.bench_id(), ids)
        except Exception as exc:                           # noqa: BLE001
            print('  [WARN] not scored yet (%s: %s); the memories themselves are saved' % (type(exc).__name__, exc))

    def checkpoint(self, summary, key_facts=None, session_type='checkpoint', texture=None):
        """A draft that survives a context compaction. It creates no memories; consolidate.py turns drafts into one."""
        check_input('checkpoint', summary=summary, key_facts=key_facts, texture=texture)
        session_id, stamp = str(uuid.uuid4()), now()
        self.conn.execute(
            "INSERT INTO session_crystallizations (session_id, started_at, ended_at, session_type, summary, "
            "key_insights_json, files_touched_json, decisions_json, shard_ids_created_json, is_draft, texture, written_at) "
            "VALUES (?,?,?,?,?,?,'[]','[]','[]',1,?,?)",
            (session_id, stamp, stamp, session_type, summary, json.dumps(key_facts or []), texture, stamp))
        self.conn.commit()
        print('Checkpoint saved: %s\n  %s' % (session_id[:8], summary[:100]))
        if texture:
            print('  texture: %s' % texture[:100])
        for fact in key_facts or []:
            print('  - %s' % fact[:80])
        return session_id

    def list_checkpoints(self, limit=20):
        rows = self.conn.execute('SELECT session_id, started_at, summary, key_insights_json FROM session_crystallizations '
                                 'WHERE is_draft = 1 ORDER BY started_at DESC LIMIT ?', (limit,)).fetchall()
        print('%d checkpoint(s) waiting%s' % (len(rows), ':' if rows else '.'))
        for r in rows:
            print('  %s  [%s]  %s' % (r['started_at'][:19], r['session_id'][:8], r['summary'][:100]))
            for fact in json.loads(r['key_insights_json'] or '[]')[:3]:
                print('      - %s' % fact[:80])
        return [dict(r) for r in rows]

    def pin_session(self, session_id, pinned=True):
        n = self.conn.execute('UPDATE session_crystallizations SET is_pinned = ? WHERE session_id LIKE ?',
                              (int(pinned), session_id + '%')).rowcount
        self.conn.commit()
        return n

    def list_sessions(self, limit=10):
        rows = self.conn.execute('SELECT * FROM session_crystallizations WHERE COALESCE(is_draft,0) = 0 '
                                 'ORDER BY started_at DESC LIMIT ?', (limit,)).fetchall()
        for s in rows:
            marks = ['%d shards' % len(json.loads(s['shard_ids_created_json'] or '[]'))]
            if s['mood_valence'] is not None:
                marks.append('mood %+.1f' % s['mood_valence'])
            if s['productivity_score'] is not None:
                marks.append('productivity %.1f' % s['productivity_score'])
            print('  %s  [%s]  %s  (%s)%s\n      %s' % (
                s['started_at'][:10], s['session_type'], s['session_id'][:8], ', '.join(marks),
                '  PINNED' if s['is_pinned'] else '', s['summary'][:150]))
        if not rows:
            print('No sessions yet.')
        return rows

    def status(self):
        one = lambda sql: self.conn.execute(sql).fetchone()[0]                # noqa: E731
        print('sessions %d, checkpoints waiting %d, memories %d, last session %s' % (
            one('SELECT COUNT(*) FROM session_crystallizations WHERE COALESCE(is_draft,0) = 0'),
            one('SELECT COUNT(*) FROM session_crystallizations WHERE is_draft = 1'),
            one("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE'"),
            (one('SELECT MAX(started_at) FROM session_crystallizations WHERE COALESCE(is_draft,0) = 0') or 'never')[:10]))

    # ------------------------------------------------------------------ journal

    def journal(self, body, chapter_title=None, agency=None, entropy=None, valence=None, salience=None, tags=None,
                entry_date=None, provenance='live', held_open=None):
        """A reflective entry, with four numbers if you want them: agency (0 passive, 1 autonomous), entropy (0 clear,
        1 chaotic), valence (-1 to 1, how it felt), salience (0 routine, 1 pivotal)."""
        if not str(body or '').strip():
            raise Refused('journal: the entry is empty')
        check_input('journal', body=body, chapter_title=chapter_title, held_open=held_open, tags=tags)
        day, entry_id, tags = entry_date or self._today(), 'journal-' + uuid.uuid4().hex[:12], as_list(tags, 'tags', 1)
        datetime.strptime(day, '%Y-%m-%d')
        title = chapter_title or self._title(body)
        numbers = {'agency': agency, 'entropy': entropy, 'valence': valence, 'salience': salience}
        try:
            shard_id = self._shard('journal-%s-%s' % (day, uuid.uuid4().hex[:6]), 'JOURNAL', '%s: %s' % (day, title), body,
                                   dict(numbers, chapter_title=title, tags=tags, entry_date=day),
                                   federation='fed-claude-journal', source='claude-journal', subtype='self-reflection')
            ids = [shard_id]
            if held_open and held_open.strip():
                ids.append(self._held_open(held_open, 'held-open-%s-journal-%s' % (day, entry_id[-6:]), 'claude-journal'))
            self.conn.execute(
                'INSERT INTO journal_entries (entry_id, shard_id, entry_date, chapter_title, body, agency_level, entropy, '
                'valence, salience, tags_json, voice, written_at, provenance, held_open) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (entry_id, shard_id, day, title, body, agency, entropy, valence, salience, json.dumps(tags),
                 paths.resolve_voice(), now(), provenance, held_open))
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        self._score(ids)
        print('Journal entry written: %s\n  %s  %s  (%d characters)' % (entry_id, day, title, len(body)))
        return {'entry_id': entry_id, 'shard_id': shard_id, 'date': day, 'chapter_title': title}

    @staticmethod
    def _title(body):
        first = body.strip().split('\n')[0].split('. ')[0]
        return first if len(first) <= 60 else first[:57] + '...'

    def list_journal(self, limit=10):
        rows = self.conn.execute('SELECT * FROM journal_entries ORDER BY entry_date DESC, created_at DESC LIMIT ?',
                                 (limit,)).fetchall()
        for e in rows:
            tags = json.loads(e['tags_json'] or '[]')
            print('  %s  %s  (%d characters, by %s)%s' % (e['entry_date'], e['chapter_title'], len(e['body']),
                                                          e['voice'] or '?', '  #' + ' #'.join(tags) if tags else ''))
        if not rows:
            print('No journal entries yet.')
        return [dict(e) for e in rows]

    def read_journal(self, which=None):
        """The latest entry, the latest of a date, or the one whose id contains `which`."""
        where, args = ('1', ()) if which is None else ('entry_date = ?', (which,)) \
            if re.fullmatch(r'\d{4}-\d\d-\d\d', which) else ('entry_id LIKE ?', ('%' + which + '%',))
        e = self.conn.execute('SELECT * FROM journal_entries WHERE %s ORDER BY entry_date DESC, created_at DESC LIMIT 1'
                              % where, args).fetchone()
        if e is None:
            print('No journal entry found.')
            return None
        numbers = ['%s %.2f' % (n, e[c]) for n, c in (('agency', 'agency_level'), ('entropy', 'entropy'),
                                                      ('valence', 'valence'), ('salience', 'salience')) if e[c] is not None]
        print('%s  %s\n%s\n\n%s\n\n%s' % (e['entry_date'], e['chapter_title'], '=' * 60, e['body'],
                                          '  '.join(numbers + ['id ' + e['entry_id']])))
        if e['held_open']:
            print('held open: %s' % e['held_open'])
        return dict(e)

    def journal_stats(self):
        r = self.conn.execute('SELECT COUNT(*), COUNT(DISTINCT entry_date), MIN(entry_date), MAX(entry_date), '
                              'AVG(agency_level), AVG(entropy), AVG(valence), AVG(salience) FROM journal_entries').fetchone()
        if not r[0]:
            print('No journal entries yet.')
            return
        print('%d entries on %d days, %s to %s' % (tuple(r)[:4]))
        for name, value in zip(('agency', 'entropy', 'valence', 'salience'), tuple(r)[4:]):
            if value is not None:
                print('  average %-9s %.2f' % (name, value))
        count = {}
        for (tags,) in self.conn.execute('SELECT tags_json FROM journal_entries').fetchall():
            for tag in json.loads(tags or '[]'):
                count[tag] = count.get(tag, 0) + 1
        if count:
            print('  tags: %s' % ', '.join('%s %d' % kv for kv in sorted(count.items(), key=lambda kv: -kv[1])[:10]))


def load_json(path, function):
    """The arguments for `function` from a JSON file. An unknown key is an error, not a field quietly lost."""
    with open(path, encoding='utf-8-sig') as fh:           # PowerShell 5 writes a byte order mark
        data = json.load(fh)
    return check_keys(data, function, path)


def check_keys(data, function, where):
    allowed = [p for p in inspect.signature(function).parameters if p != 'self']
    if not isinstance(data, dict) or set(data) - set(allowed):
        raise Refused('%s: unknown field(s) %s. Allowed: %s' % (
            where, sorted(set(data) - set(allowed)) if isinstance(data, dict) else 'the file is not a JSON object',
            ', '.join(allowed)))
    return data


def parser():
    p = argparse.ArgumentParser(prog='ct claude_crystallizer.py', add_help=False, allow_abbrev=False)
    p.add_argument('-h', '--help', action='store_true')
    sub = p.add_subparsers(dest='cmd')
    c = sub.add_parser('crystallize', allow_abbrev=False)
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument('--file')
    g.add_argument('--json')
    g.add_argument('--summary')
    c.add_argument('--type', default='code')
    c.add_argument('--mood', type=float)
    c.add_argument('--productivity', type=float)
    c.add_argument('--texture')
    c.add_argument('--pinned', action='store_true')
    k = sub.add_parser('checkpoint', allow_abbrev=False)
    k.add_argument('summary', nargs='?', default='Mid-session checkpoint')
    k.add_argument('--texture')
    k.add_argument('--facts', nargs='*')
    for name, default in (('checkpoints', 20), ('sessions', 10), ('journal-list', 10)):
        sub.add_parser(name).add_argument('limit', nargs='?', type=int, default=default)
    sub.add_parser('status')
    n = sub.add_parser('pin')
    n.add_argument('session_id')
    n.add_argument('--unpin', action='store_true')
    j = sub.add_parser('journal', allow_abbrev=False)
    g = j.add_mutually_exclusive_group(required=True)
    g.add_argument('--entry')
    g.add_argument('--file')
    g.add_argument('--json')
    j.add_argument('--title')
    for name in ('agency', 'entropy', 'valence', 'salience'):
        j.add_argument('--' + name, type=float)
    j.add_argument('--tags')
    j.add_argument('--date')
    sub.add_parser('journal-read').add_argument('which', nargs='?')
    sub.add_parser('journal-stats')
    return p


def main(argv):
    paths.utf8_console()
    a = parser().parse_args(argv)
    if a.help or not a.cmd:
        print(__doc__)
        return 0 if a.help else 2
    c = ClaudeCrystallizer()
    try:
        if a.cmd == 'crystallize':
            if a.summary is not None:
                c.crystallize(a.summary, session_type=a.type, mood_valence=a.mood, productivity=a.productivity,
                              texture=a.texture, pinned=a.pinned)
            else:
                c.crystallize(**(load_json(a.file, c.crystallize) if a.file else
                                 check_keys(json.loads(a.json), c.crystallize, '--json')))
        elif a.cmd == 'checkpoint':
            c.checkpoint(a.summary, key_facts=a.facts, texture=a.texture)
        elif a.cmd == 'checkpoints':
            c.list_checkpoints(a.limit)
        elif a.cmd == 'sessions':
            c.list_sessions(a.limit)
        elif a.cmd == 'status':
            c.status()
        elif a.cmd == 'pin':
            n = c.pin_session(a.session_id, not a.unpin)
            print('%d session(s) %s' % (n, 'unpinned' if a.unpin else 'pinned'))
            return 0 if n else 1
        elif a.cmd == 'journal':
            if a.entry is not None:
                c.journal(a.entry, chapter_title=a.title, agency=a.agency, entropy=a.entropy, valence=a.valence,
                          salience=a.salience, tags=a.tags.split(',') if a.tags else None, entry_date=a.date)
            else:
                c.journal(**(load_json(a.file, c.journal) if a.file else
                             check_keys(json.loads(a.json), c.journal, '--json')))
        elif a.cmd == 'journal-list':
            c.list_journal(a.limit)
        elif a.cmd == 'journal-read':
            return 0 if c.read_journal(a.which) else 1
        elif a.cmd == 'journal-stats':
            c.journal_stats()
        return 0
    finally:
        c.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (memory_schema.NoMemory, secret_guard.SecretInWriteRefused, Refused, OSError, ValueError, KeyError,
            sqlite3.Error) as exc:
        print('crystallizer: %s: %s. Nothing was written.' % (type(exc).__name__, str(exc).rstrip('.')), file=sys.stderr)
        sys.exit(2)
