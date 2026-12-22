#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""connect.py -- what does this remind me of, and what did I use to think?

    ct connect.py pending [DAYS]              memories formed lately that nobody has asked about, each with its relatives
    ct connect.py near NAME-or-"text"         the nearest memories
    ct connect.py link NEW HOW OLD "why"      HOW: same_pattern, extends, example_of, because_of, contradicts
    ct connect.py nothing NEW                 asked, and it reminds me of nothing (a real answer)
    ct connect.py change OLD KIND NEW "why" [YYYY-MM-DD]
                                              KIND: wrong     I was mistaken
                                                    changed   it was true of me then; I see it differently now
                                                    outdated  I was right, and the world moved on
    ct connect.py story NAME                  how a view changed, oldest first
    ct connect.py ended "NAME,OTHER NAME" "what it was, in one sentence" [HOW MANY]
                                              something is over (a service, a rule, a job): which memories still name it?

An association is made when a memory forms: that is the moment to ask what it reminds you of. And when a view changes,
keep both: what I used to think, until when, what I think now, and why. A note that is corrected by overwriting it
forgets that it was ever wrong.

NOTHING IS DELETED OR HIDDEN. The old view stays and can still be recalled; recall shows until when it was held and what
replaced it. A link is a row in shard_relationships; the end of a view is `belief` in the old memory's attributes.
"""
import datetime
import json
import re
import sqlite3
import sys
import uuid

import memory_schema
import paths
import recall_core
import secret_guard
import shard_write
from memory_schema import now

HOWS = {'same_pattern': 'shows the same pattern as', 'extends': 'builds on', 'example_of': 'is an example of',
        'because_of': 'came about because of', 'contradicts': 'does not fit with'}
KINDS = recall_core.ENDED
ASKABLE = ('LESSON', 'DECISION', 'INSIGHT', 'KNOWLEDGE', 'PREFERENCE', 'DISCOVERY', 'IDENTITY')


class Refused(Exception):
    pass


def find(conn, ident):
    r = conn.execute("SELECT shard_id, canonical_name, summary, attributes_json, created_at FROM shards "
                     "WHERE shard_id = ? OR canonical_name = ? ORDER BY status = 'ACTIVE' DESC, version DESC LIMIT 1",
                     (ident, ident)).fetchone()
    if r is None:
        raise Refused('no memory called %r; names must be exact (see `near`)' % ident)
    return dict(zip(('id', 'name', 'summary', 'attrs', 'created'), r), attrs=json.loads(r[3] or '{}') or {})


def put_link(conn, new, relation, old, why, since=None):
    if new['id'] == old['id']:
        raise Refused('a memory cannot be linked to itself')
    if len((why or '').strip()) < 8:
        raise Refused('say why, in a few words: a link without a reason tells you nothing later')
    if conn.execute('SELECT 1 FROM shard_relationships WHERE source_shard_id = ? AND target_shard_id = ? AND '
                    'relation_type = ?', (new['id'], old['id'], relation)).fetchone():
        raise Refused('that link already exists')
    secret_guard.assert_clean(why, 'connect.py')
    conn.execute('INSERT INTO shard_relationships (relationship_id, source_shard_id, target_shard_id, relation_type, '
                 'forward_description, valid_from, source_path, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)',
                 (str(uuid.uuid4()), new['id'], old['id'], relation, why.strip()[:400], since, 'connect.py', now(), now()))


def asked(conn, n):
    n['attrs']['asked_reminds_of'] = now()[:10]
    shard_write.update_shard_content(conn, n['id'], attributes=n['attrs'], writer='connect.py')


def link(conn, new, how, old, why):
    if how not in HOWS:
        raise Refused('HOW must be one of: ' + ', '.join(HOWS))
    n, o = find(conn, new), find(conn, old)
    put_link(conn, n, how, o, why)
    asked(conn, n)
    conn.commit()
    print('%s %s %s' % (n['name'], HOWS[how], o['name']))


def nothing(conn, new):
    n = find(conn, new)
    asked(conn, n)
    conn.commit()
    print('%s: asked, reminds me of nothing.' % n['name'])


def change(conn, old, kind, new, why, when=None):
    if kind not in KINDS:
        raise Refused('KIND must be one of: ' + ', '.join('%s (%s)' % kv for kv in KINDS.items()))
    when = when or datetime.date.today().isoformat()
    datetime.date.fromisoformat(when)
    o, n = find(conn, old), find(conn, new)
    if 'belief' in o['attrs']:
        raise Refused('%s already ended on %s; continue from what replaced it: %s' % (
            o['name'], o['attrs']['belief'].get('until'), o['attrs']['belief'].get('now')))
    if o['id'] in successors(conn, n):
        raise Refused('that would make a circle: %s already leads back to %s' % (n['name'], o['name']))
    put_link(conn, n, 'replaces', o, why, since=when)
    o['attrs']['belief'] = {'until': when, 'kind': kind, 'now': n['name'], 'now_id': n['id'], 'why': why.strip()[:400]}
    shard_write.update_shard_content(conn, o['id'], attributes=o['attrs'], writer='connect.py')
    conn.commit()
    print('Until %s I held: %s\nSince then: %s\n(%s: %s)' % (when, o['name'], n['name'], KINDS[kind], why))


def successors(conn, x):
    """The ids of every view that came after x, x included."""
    seen = []
    while x['id'] not in seen:
        seen.append(x['id'])
        if x['attrs'].get('belief'):
            x = find(conn, x['attrs']['belief']['now_id'])
    return seen


def story(conn, name):
    x, seen = find(conn, name), set()
    while True:                                           # back to the first view
        r = conn.execute("SELECT target_shard_id FROM shard_relationships WHERE relation_type = 'replaces' AND "
                         "source_shard_id = ? ORDER BY valid_from LIMIT 1", (x['id'],)).fetchone()
        if not r or r[0] in seen:
            break
        seen.add(r[0])
        x = find(conn, r[0])
    out = []
    for sid in successors(conn, x):
        x = find(conn, sid)
        b = x['attrs'].get('belief')
        out.append('%s  %s%s\n    %s' % (x['created'][:10], x['name'], '  [held until %s]' % b['until'] if b else '',
                                         recall_core.short(x['summary'], 300)))
        if b:
            out.append('      -> %s: %s' % (KINDS.get(b['kind'], b['kind']), b['why']))
    print('\n'.join(out))
    return out


def near(corpus, text, skip=(), before=None, k=4):
    ranked = recall_core.whole_situation(corpus, text)[0]
    rows = [i for i in ranked if corpus.ids[i] not in skip and (before is None or corpus.created[i] < before)][:k]
    return [(corpus.created[i][:10], corpus.names[i], recall_core.short(corpus.summaries[i], 170)) for i in rows]


def pending(conn, db_path, days=2):
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).isoformat()[:19]
    rows = conn.execute(
        "SELECT shard_id, canonical_name, summary, created_at FROM shards WHERE status = 'ACTIVE' AND NOT %s AND "
        "replace(created_at, ' ', 'T') >= ? AND UPPER(shard_type) IN (%s) AND (NOT json_valid(attributes_json) OR "
        "json_extract(attributes_json, '$.asked_reminds_of') IS NULL) ORDER BY created_at" % (
            memory_schema.UNTOUCHED, ','.join('?' * len(ASKABLE))), (since,) + ASKABLE).fetchall()
    print('%d memor%s formed in the last %d day(s) and not asked about yet.' % (
        len(rows), 'y' if len(rows) == 1 else 'ies', days))
    corpus = recall_core.Corpus(db_path) if rows else None
    for sid, name, summary, created in rows:
        print('\nNEW %s\n    %s' % (name, recall_core.short(summary, 260)))
        for day, other, text in near(corpus, summary or name, skip=(sid,), before=created):
            print('  %s  %s\n              %s' % (day, other, text))
    return [r[1] for r in rows]


def ended(db_path, words, what, most=20):
    """The memories that name something that has ended, nearest first. It lists; it changes nothing.

    In our own memory 27% of such memories would have misled, against 3% of those that named things still in use. So most of
    the list is fine as it is, and each one needs a look: see experiments/EXPERIMENTS.md.
    """
    names = [w.strip() for w in words.split(',') if w.strip()]
    if not names:
        raise Refused('give at least one name to look for')
    names_it = re.compile('|'.join(r'(?<![^\W_])%s(?![^\W_])' % re.escape(w.lower()) for w in names))
    corpus = recall_core.Corpus(db_path)
    ranked = recall_core.whole_situation(corpus, what + ' ' + ' '.join(names))[0]
    rows = [i for i in ranked if corpus.ids[i] not in corpus.beliefs and names_it.search(
        ' '.join((corpus.names[i], corpus.summaries[i], corpus.bodies[i])).lower())]
    print('%d memor%s still held name%s it; here %s %d, nearest first. Most are probably fine: a dated record of what happened '
          'does not mislead.\nFor each, ask: read alone today, would it send me wrong? If so:\n'
          '  ct connect.py change NAME outdated WHAT-REPLACED-IT "why" [date]\n' % (
              len(rows), *(('y', 's', 'is') if len(rows) == 1 else ('ies', '', 'are')), min(most, len(rows))))
    for i in rows[:most]:
        print('%s  %s\n            %s' % (corpus.created[i][:10], corpus.names[i], recall_core.short(corpus.summaries[i], 260)))
    return [corpus.names[i] for i in rows]


def main(argv):
    paths.utf8_console()
    shape = {'pending': (0, 1), 'near': (1, 1), 'link': (4, 4), 'nothing': (1, 1), 'change': (4, 5), 'story': (1, 1),
             'ended': (2, 3)}
    if not argv or argv[0] not in shape or not shape[argv[0]][0] <= len(argv) - 1 <= shape[argv[0]][1]:
        print(__doc__)
        return 2
    cmd, a, db = argv[0], argv[1:], paths.DB_PATH
    conn = memory_schema.connect(db, write=cmd in ('link', 'nothing', 'change'))
    try:
        if cmd == 'near':
            text, skip = a[0], ()
            try:
                x = find(conn, a[0])
                text, skip = x['summary'] or x['name'], (x['id'],)
            except Refused:
                pass
            for day, name, summary in near(recall_core.Corpus(db), text, skip=skip, k=6):
                print('%s  %s\n            %s' % (day, name, summary))
        elif cmd == 'ended':
            ended(db, a[0], a[1], int(a[2]) if len(a) > 2 else 20)
        elif cmd == 'pending':
            pending(conn, db, int(a[0]) if a else 2)
        else:
            {'link': link, 'nothing': nothing, 'change': change, 'story': story}[cmd](conn, *a)
        return 0
    except (Refused, ValueError, secret_guard.SecretInWriteRefused, sqlite3.Error) as exc:
        conn.rollback()
        print('connect: %s. Nothing written.' % exc, file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except memory_schema.NoMemory as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
