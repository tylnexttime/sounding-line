#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""memory_scoring.py -- how important is a memory? A number with a receipt, and the rule for what may fade.

    ct memory_scoring.py                 score every active memory
    ct memory_scoring.py --candidates    also list what the gardener would be allowed to fade

A score is the share of achievable importance, from recency, use, links, richness and kind. Its row says when it was
measured, by which version, over how many memories and from which terms. The primer orders people and project knowledge
by it, and the gardener (claude_dreamer.py, phase SHY, paused by default) may not act without it.

INSUFFICIENT EVIDENCE IS ALWAYS KEEP. A memory that was never scored, or whose score is old, can not fade.
"""
import json
import math
import sys
from datetime import datetime, timezone

import memory_schema
import paths
from memory_schema import SHARD_TYPES

SCORER = 'v8'
WEIGHTS = {'recency': 0.30, 'use': 0.20, 'links': 0.20, 'richness': 0.15, 'kind': 0.15}
HALF_LIFE = {'PERSON': 300.0, 'IDENTITY': 300.0, 'HELD_OPEN': 300.0}         # days; everything else 180
FADE_BELOW, MIN_AGE_DAYS, MIN_IDLE_DAYS, STALE_DAYS = 0.35, 90.0, 30.0, 7.0


def parse(stamp):
    try:
        d = datetime.fromisoformat(str(stamp).replace('Z', '+00:00').replace(' ', 'T'))
    except (ValueError, TypeError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def days_since(stamp, at=None):
    d = parse(stamp)
    return None if d is None else max(0.0, ((at or datetime.now(timezone.utc)) - d).total_seconds() / 86400)


def terms(conn):
    """The terms this memory can support. A term that almost no memory can earn would not measure importance; it would
    only push the few that have it to the top. So links and use count only when enough memories have them: a share of
    the whole AND a number, because in a small memory three rows are already a large share."""
    one = lambda sql: conn.execute(sql).fetchone()[0] or 0                    # noqa: E731
    active = one("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE'")
    linked = one("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE' AND shard_id IN (SELECT source_shard_id FROM "
                 "shard_relationships UNION SELECT target_shard_id FROM shard_relationships)")
    used = one("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE' AND access_count > 0")
    have = ['recency', 'richness', 'kind']
    if linked >= 25 and linked >= 0.10 * active:
        have.append('links')
    if used >= 25 and used >= 0.01 * active:
        have.append('use')
    return sorted(have)


def score(conn, bench, ids=None):
    """Score the active memories, or only those in `ids` (new ones, at birth). Commits.
    Returns {'scored': n, 'unknown': {type: n}}: a type without a weight gets no score rather than an invented one."""
    have = terms(conn)
    mass = sum(WEIGHTS[t] for t in have)                  # what is achievable here: a score means the same everywhere
    where, args = ("status = 'ACTIVE'", ()) if ids is None else (
        'shard_id IN (%s)' % ','.join('?' * len(ids)), tuple(ids))
    rows = conn.execute("SELECT shard_id, UPPER(shard_type), created_at, last_seen, COALESCE(access_count, 0), "
                        "LENGTH(COALESCE(summary,'')) + LENGTH(COALESCE(full_content,'')) + "
                        "LENGTH(COALESCE(attributes_json,'')) FROM shards WHERE " + where, args).fetchall()
    links = {}
    if 'links' in have:
        for sid, n in conn.execute('SELECT id, COUNT(*) FROM (SELECT source_shard_id AS id FROM shard_relationships '
                                   'UNION ALL SELECT target_shard_id FROM shard_relationships) GROUP BY id'):
            links[sid] = n
    most = conn.execute('SELECT MAX(access_count) FROM shards').fetchone()[0] or 1
    corpus = conn.execute("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE'").fetchone()[0]
    receipt = json.dumps({'used': have, 'missing': sorted(set(WEIGHTS) - set(have)), 'weight_mass': round(mass, 4)})
    at, out, unknown = datetime.now(timezone.utc), [], {}
    for sid, kind, created, seen, used, size in rows:
        if kind not in SHARD_TYPES:
            unknown[kind] = unknown.get(kind, 0) + 1
            out.append((sid, bench, None, None, SCORER + '/no weight for ' + kind, corpus, None))
            continue
        age = days_since(seen, at)
        age = days_since(created, at) if age is None else age
        value = {'recency': 0.0 if age is None else 0.5 ** (age / HALF_LIFE.get(kind, 180.0)),
                 'use': math.log1p(used) / math.log1p(most), 'links': min(links.get(sid, 0), 10) / 10.0,
                 'richness': min(1.0, size / 2000.0), 'kind': SHARD_TYPES[kind]}
        out.append((sid, bench, round(min(1.0, sum(WEIGHTS[t] * value[t] for t in have) / mass), 6), at.isoformat(),
                    SCORER, corpus, receipt))
    conn.executemany('INSERT INTO shard_scores (shard_id, bench_id, centrality, scored_at, scorer, corpus_size, terms_json) '
                     'VALUES (?,?,?,?,?,?,?) ON CONFLICT (shard_id, bench_id) DO UPDATE SET centrality = excluded.centrality, '
                     'scored_at = excluded.scored_at, scorer = excluded.scorer, corpus_size = excluded.corpus_size, '
                     'terms_json = excluded.terms_json', out)
    conn.commit()
    return {'scored': len(out) - sum(unknown.values()), 'unknown': unknown, 'terms': have}


def protected(conn):
    """The ids nothing may fade: by kind, by the person they are about, or one by one (table `protections`)."""
    return {r[0] for r in conn.execute(
        "SELECT s.shard_id FROM shards s LEFT JOIN entities e ON e.entity_id = s.entity_id WHERE EXISTS (SELECT 1 FROM "
        "protections p WHERE p.kind = 'NO_FADE' AND p.released_at IS NULL AND ((p.subject_kind = 'type' AND "
        "UPPER(p.subject_ref) = UPPER(s.shard_type)) OR (p.subject_kind = 'shard' AND p.subject_ref = s.shard_id) OR "
        "(p.subject_kind = 'entity' AND p.subject_ref = e.name)))")}


def fade_candidates(conn, bench, budget=None):
    """([memories that may fade, least important first], why). Each one must qualify by itself: scored lately, below the
    line, old, not seen for a month, not protected. "The bottom 5 percent" is no such rule: there is always a bottom."""
    last = conn.execute('SELECT MAX(scored_at) FROM shard_scores WHERE bench_id = ?', (bench,)).fetchone()[0]
    age = days_since(last)
    if age is None or age > STALE_DAYS:
        return [], 'refused: the scores are %s' % ('missing' if age is None else '%.0f days old' % age)
    keep, out = protected(conn), []
    for sid, name, kind, value, created, seen in conn.execute(
            "SELECT s.shard_id, s.canonical_name, s.shard_type, c.centrality, s.created_at, s.last_seen FROM shards s "
            "JOIN shard_scores c ON c.shard_id = s.shard_id AND c.bench_id = ? WHERE s.status = 'ACTIVE' AND "
            "c.centrality IS NOT NULL AND c.centrality < ? ORDER BY c.centrality, s.created_at, s.shard_id",
            (bench, FADE_BELOW)):
        old, idle = days_since(created) or 0, days_since(seen or created) or 0
        if sid not in keep and old > MIN_AGE_DAYS and idle > MIN_IDLE_DAYS:
            out.append({'shard_id': sid, 'name': name, 'type': kind, 'centrality': value, 'age_days': round(old)})
    return out[:budget], '%d qualify' % len(out)


def main(argv):
    paths.utf8_console()
    if argv not in ([], ['--candidates']):
        print(__doc__)
        return 2
    conn = memory_schema.connect(paths.DB_PATH)
    try:
        got = score(conn, paths.bench_id())
        print('%d memories scored from: %s' % (got['scored'], ', '.join(got['terms'])))
        for kind, n in got['unknown'].items():
            print('  %d of type %s have no weight and got no score; they are safe from fading' % (n, kind))
        if argv:
            found, why = fade_candidates(conn, paths.bench_id())
            print('may fade: %s' % why)
            for c in found:
                print('  %.3f  %4d days  [%s] %s' % (c['centrality'], c['age_days'], c['type'], c['name']))
        return 0
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except memory_schema.NoMemory as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
