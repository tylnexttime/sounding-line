#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dream_review.py -- look back at your dreams after waking, and sort them. Nothing is ever deleted.

    ct dream_review.py show                 the unreviewed dreams of the last nights, a few old ones, and one decoy
    ct dream_review.py record FILE.json     write the verdicts
    ct dream_review.py stats                how it is going, decoys included

A dream is a guess about two memories. Most are clever and wrong: judged blind, 14 to 22% were supported by BOTH memories
they came from. So each one is read once, awake.

KEPT   both memories support it, AND it says something to your past or present. It may take a place in ordinary recall.
FADED  everything else. Still there, still readable (recall --include-dreams), still material for new dreams.

THE DECOY. One entry in every showing is a dream printed with one of its own memories and one of another dream's. If you
find support there, you were admiring and not judging: the whole sitting is refused and nothing is written. The showing
never says which one it is. (There is no decoy until you have a few spare dreams to make it from.)

FILE.json: {"sitting": "...", "verdicts": {"D01": {"a": 0-2, "b": 0-2, "speaks": 0 or 1, "why": "one line"}, ...}}
a, b = does memory A / B BY ITSELF support the dream's main claim: 0 no, 1 partly, 2 clearly. A clever bridge is a 0.
"""
import datetime
import json
import os
import random
import re
import sys

import memory_schema
import paths
import shard_write

METHOD = 'dream-review/1'
NIGHTS, FRESH, OLD = 3, 12, 3                             # look back this far, show at most this many new and old ones


class Refused(Exception):
    pass


def desk():
    folder = os.path.join(paths.EDGE_DIR, 'dream-review')
    os.makedirs(folder, exist_ok=True)
    return folder


def parts(body):
    """(memory A, memory B, insight) as the dreamer saw them, or None."""
    if 'Dream insight:' not in (body or '') or '\nSource B:' not in body:
        return None
    head, insight = body.split('Dream insight:', 1)
    a, b = head.split('\nSource B:', 1)
    tidy = lambda t: re.sub(r'\s+', ' ', t).strip()[:600]                    # noqa: E731
    return tidy(a.replace('Source A:', '', 1)), tidy(b), insight.strip()


def dreams(conn):
    out = []
    for r in conn.execute("SELECT shard_id, created_at, attributes_json, full_content FROM shards "
                          "WHERE status = 'ACTIVE' AND shard_type = 'DREAM' ORDER BY created_at DESC, shard_id"):
        p = parts(r[3])
        if p:
            out.append({'id': r[0], 'created': r[1] or '', 'attrs': json.loads(r[2] or '{}') or {}, 'p': p})
    return out


def show(conn, now=None, rng=None):
    now, rng = now or datetime.datetime.now(datetime.timezone.utc), rng or random.SystemRandom()
    todo = [d for d in dreams(conn) if 'appraisal' not in d['attrs']]
    since = (now - datetime.timedelta(days=NIGHTS)).isoformat()[:19]
    fresh = [d for d in todo if d['created'].replace(' ', 'T')[:19] >= since][:FRESH]
    older = [d for d in todo if d not in fresh]
    old = rng.sample(older, min(OLD, len(older)))
    if not fresh and not old:
        print('No unreviewed dreams.')
        return None
    # The decoy is made of dreams that are not in this showing. Too few of those: reviewed ones, or two held back that
    # come round next time.
    spare = [d for d in older if d not in old]
    if len(spare) < 2:
        spare = [d for d in dreams(conn) if 'appraisal' in d['attrs']]
    if len(spare) < 2 and len(fresh) >= 4:
        fresh, spare = fresh[:-2], fresh[-2:]
    entries = [{'shard': d['id'], 'p': d['p']} for d in fresh + old]
    if len(spare) >= 2:
        x, y = rng.sample(spare, 2)
        entries.append({'shard': None, 'p': rng.choice([(x['p'][0], y['p'][1], x['p'][2]),
                                                        (y['p'][0], x['p'][1], x['p'][2])])})
    rng.shuffle(entries)
    sitting = now.strftime('%Y%m%dT%H%M%S') + '-%04x' % rng.randrange(65536)
    key = {}
    print('DREAM REVIEW, sitting %s: %d entries, %s.\n' % (
        sitting, len(entries), 'one of them a decoy' if any(e['shard'] is None for e in entries) else
        'no decoy yet (too few dreams)'))
    for n, e in enumerate(entries, 1):
        key['D%02d' % n] = e['shard']
        print('D%02d\n  DREAM: %s\n  A: %s\n  B: %s\n' % (n, e['p'][2][:900], e['p'][0], e['p'][1]))
    with open(os.path.join(desk(), sitting + '.key.json'), 'w', encoding='utf-8') as fh:
        json.dump(key, fh)
    return sitting


def record(conn, given, by=None):
    by = by or paths.resolve_voice()
    path = os.path.join(desk(), os.path.basename(str(given.get('sitting'))) + '.key.json')
    if not os.path.isfile(path):
        raise Refused('there is no open sitting %r' % given.get('sitting'))
    with open(path, encoding='utf-8') as fh:
        key = json.load(fh)
    v = given.get('verdicts') or {}
    if set(v) != set(key):
        raise Refused('every entry needs a verdict, and only those; differs at %s' % sorted(set(v) ^ set(key)))
    for d, x in v.items():
        if x.get('a') not in (0, 1, 2) or x.get('b') not in (0, 1, 2) or x.get('speaks') not in (0, 1):
            raise Refused('%s needs a and b in 0-2 and speaks in 0-1' % d)
    held = lambda x: x['a'] >= 1 and x['b'] >= 1           # noqa: E731
    decoys = [d for d, shard in key.items() if shard is None]
    fooled = [d for d in decoys if held(v[d])]
    line = {'sitting': given['sitting'], 'at': memory_schema.now(), 'by': by, 'entries': len(key), 'decoys': len(decoys),
            'fooled': len(fooled), 'kept': 0, 'faded': 0}
    if not fooled:
        try:
            for d, shard in key.items():
                if shard is None:
                    continue
                x = v[d]
                verdict = 'kept' if held(x) and x['speaks'] else 'faded'
                attrs = json.loads(conn.execute('SELECT attributes_json FROM shards WHERE shard_id = ?',
                                                (shard,)).fetchone()[0] or '{}')
                attrs['appraisal'] = {'verdict': verdict, 'support': [x['a'], x['b']], 'speaks': x['speaks'],
                                      'why': str(x.get('why', ''))[:300], 'by': by, 'at': line['at'], 'method': METHOD}
                shard_write.update_shard_content(conn, shard, attributes=attrs, writer='dream_review.py')
                line[verdict] += 1
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
    with open(os.path.join(desk(), 'log.jsonl'), 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(line) + '\n')
    os.replace(path, path.replace('.key.json', '.done.json'))
    print('The decoy fooled you (%s). Nothing written; those dreams come back another morning.' % ', '.join(fooled)
          if fooled else 'Written: %d kept, %d faded.%s' % (line['kept'], line['faded'],
                                                            ' The decoy did not fool you.' if decoys else ''))
    return line


def stats(conn):
    every = dreams(conn)
    got = [d['attrs']['appraisal']['verdict'] for d in every if 'appraisal' in d['attrs']]
    print('%d dreams: %d kept, %d faded, %d not reviewed yet.' % (
        len(every), got.count('kept'), got.count('faded'), len(every) - len(got)))
    log = os.path.join(desk(), 'log.jsonl')
    if os.path.exists(log):
        with open(log, encoding='utf-8') as fh:
            sittings = [json.loads(x) for x in fh if x.strip()]
        print('%d sitting(s); the decoy fooled you in %d.' % (len(sittings), sum(bool(x['fooled']) for x in sittings)))


def main(argv):
    paths.utf8_console()
    if argv not in (['show'], ['stats']) and not (len(argv) == 2 and argv[0] == 'record'):
        print(__doc__)
        return 2
    conn = memory_schema.connect(paths.DB_PATH, write=argv[0] == 'record')
    try:
        if argv[0] == 'record':
            with open(argv[1], encoding='utf-8-sig') as fh:
                return 3 if record(conn, json.load(fh))['fooled'] else 0
        (show if argv[0] == 'show' else stats)(conn)
        return 0
    except (Refused, OSError, ValueError) as exc:
        print('dream_review: %s. Nothing written.' % exc, file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except memory_schema.NoMemory as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
