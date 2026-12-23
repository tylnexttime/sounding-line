#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recall_core.py -- the search behind recall.py and connect.py.

THE METHOD. Search with the WHOLE situation, not with a keyword picked out of it. Every active memory gets two ranks: by
words (BM25) and by meaning (cosine of the vectors). The two are joined by reciprocal rank: 1/(60+rank) for each.
No worse than the earlier rare-word method, and simpler; see docs/EVIDENCE.md.
RECEIPT. Joining by equal ranks MISSED its own pass mark in August 2026 (against word search alone, 58 questions: 21 better,
19 worse). A tuned mix passed, but was no better in two later tests, so the join without tuning stayed.

DREAMS stay in the store but take no places, unless you kept them on waking (dream_review.py) or ask for them.
A VIEW THAT ENDED (connect.py change) is still found, and always shown with its end and with what replaced it.

Read-only: nothing here writes to the memory.
"""
import collections
import json
import math
import time

import embed_missing
import fast_encoder
import memory_schema
import paths
from fts_index import words_of

K1, B = 1.5, 0.75                                         # the usual BM25 constants
RRF_K = 60
DEFAULT_K = 7
MAKE_NOW = 200                                            # vectors made for one question at most
POOL = 25                                                 # how many ranked memories a result knows about
ENDED = {'wrong': 'I was mistaken', 'changed': 'I see it differently now', 'outdated': 'the world moved on'}


class RecallError(ValueError):
    """The question cannot be answered as asked; the message says what to do."""


NO_SITUATION = """recall: no situation was given.

Describe the moment you are in, in a sentence or two; the more of it you give, the better this works:
  ct recall.py --situation "we are about to move the nightly backup to the new disk"
Or look at what is there without a question:
  ct recall.py --what-do-you-hold"""


class Corpus:
    """Every active memory, read once and split into words."""

    def __init__(self, db_path=None, include_checkpoints=False):
        self.db_path = db_path or paths.DB_PATH
        conn = memory_schema.connect(self.db_path, write=False)
        try:
            rows = conn.execute("SELECT shard_id, canonical_name, shard_type, COALESCE(summary,''), "
                                "COALESCE(full_content,''), COALESCE(created_at,''), attributes_json FROM shards "
                                "WHERE status = 'ACTIVE' AND NOT " + memory_schema.UNTOUCHED).fetchall()
            if include_checkpoints:
                rows += [('checkpoint:' + r[0], 'checkpoint-' + r[0][:8], 'CHECKPOINT') + tuple(r[1:]) + (None,)
                         for r in conn.execute("SELECT session_id, summary, COALESCE(texture,'') || ' ' || "
                                               "COALESCE(key_insights_json,''), started_at FROM session_crystallizations "
                                               "WHERE is_draft = 1")]
            vectors = dict(conn.execute('SELECT shard_id, vector FROM embeddings WHERE model_name LIKE ?',
                                        ('%' + fast_encoder.MODEL_NAME + '%',)))
        finally:
            conn.close()
        if not rows:
            raise RecallError('recall: nothing was written into this memory yet (%s)' % self.db_path)
        self.ids, self.names, self.types, self.summaries, self.bodies, self.created = (
            [r[i] for r in rows] for i in range(6))
        self.beliefs, self.kept_dreams = {}, set()
        for row in rows:
            attrs = _json(row[6])
            if isinstance(attrs.get('belief'), dict):
                self.beliefs[row[0]] = attrs['belief']
            if isinstance(attrs.get('appraisal'), dict) and attrs['appraisal'].get('verdict') == 'kept':
                self.kept_dreams.add(row[0])
        self.vectors = [vectors.get(i) for i in self.ids]
        counts = [collections.Counter(words_of(' '.join(r[1:2] + r[3:5]))) for r in rows]
        self.length = [sum(c.values()) for c in counts]
        self.mean_length = sum(self.length) / len(rows) or 1.0
        self.postings = collections.defaultdict(list)
        for i, c in enumerate(counts):
            for word, n in c.items():
                self.postings[word].append((i, n))

    def __len__(self):
        return len(self.ids)

    def by_words(self, text):
        """BM25 score of every memory for `text`."""
        scores = [0.0] * len(self)
        for word in set(words_of(text)):
            post = self.postings.get(word, ())
            idf = math.log(1 + (len(self) - len(post) + 0.5) / (len(post) + 0.5))
            for i, n in post:
                scores[i] += idf * n * (K1 + 1) / (n + K1 * (1 - B + B * self.length[i] / self.mean_length))
        return scores

    def by_meaning(self, text, encode=None):
        """(cosine of every memory with `text`, note), or (None, why not).

        A memory written a minute ago has no vector yet. Left without one it would lose to every weak match that has two
        ranks, so the newest of these get a vector for this one question; embed_missing.py makes the lasting ones."""
        if encode is None:
            encode, note = fast_encoder.get_encoder()
            if encode is None:
                return None, note
        import numpy as np
        have = [i for i, v in enumerate(self.vectors) if v and len(v) == 4 * fast_encoder.DIM]
        stored = np.frombuffer(b''.join(self.vectors[i] for i in have), dtype=np.float32).reshape(-1, fast_encoder.DIM)
        lacking = sorted(set(range(len(self))) - set(have), key=lambda i: self.created[i], reverse=True)
        made = [embed_missing.index_text(self.names[i], self.summaries[i], self.bodies[i][:500]) for i in lacking[:MAKE_NOW]]
        m = np.vstack([stored] + ([encode(made)] if made else []))
        similar = (m @ np.asarray(encode(text))) / (np.linalg.norm(m, axis=1) + 1e-8)
        scores = [0.0] * len(self)
        for i, s in zip(have + lacking[:MAKE_NOW], similar):
            scores[i] = float(s)
        late = len(lacking) - len(made)
        return scores, 'ok' + (', but %d memories have no vector yet: ct embed_missing.py' % late if late else '')

    def is_unkept_dream(self, i):
        return self.types[i].upper() == 'DREAM' and self.ids[i] not in self.kept_dreams


def _json(text):
    try:
        value = json.loads(text or '{}')
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def whole_situation(corpus, situation, use_meaning=True, include_dreams=False):
    """(ranked rows, {row: (score, meaning rank, word rank)}, note on the search by meaning, dreams left out)."""
    meaning, note = corpus.by_meaning(situation) if use_meaning else (None, 'not asked for')
    words = corpus.by_words(situation)

    def rank(scores, rows):                               # a zero means "found nothing": it gets no rank at all
        return {i: n for n, i in enumerate(sorted((i for i in rows if scores[i] > 0), key=lambda i: -scores[i]), 1)}

    def order(rows):
        w, m = rank(words, rows), rank(meaning, rows) if meaning else {}
        joined = {i: (sum(1.0 / (RRF_K + r[i]) for r in (w, m) if i in r), m.get(i), w.get(i)) for i in set(w) | set(m)}
        # Equal scores are common (first by words and second by meaning, and the reverse): then meaning decides.
        return sorted(joined, key=lambda i: (-joined[i][0], joined[i][1] or len(corpus), corpus.names[i])), joined

    ranked, scored = order([i for i in range(len(corpus)) if include_dreams or not corpus.is_unkept_dream(i)])
    left_out = [] if include_dreams else [corpus.names[i] for i in order(range(len(corpus)))[0][:DEFAULT_K]
                                          if corpus.is_unkept_dream(i)]
    return ranked, scored, note, left_out


def recall(situation, k=DEFAULT_K, use_meaning=True, include_dreams=False, include_checkpoints=False, db_path=None,
           corpus=None):
    """The memories that belong to this moment, best first, as a plain dict. k=0: no limit."""
    if not (situation or '').strip():
        raise RecallError(NO_SITUATION)
    start = time.perf_counter()
    corpus = corpus or Corpus(db_path, include_checkpoints)
    ranked, scored, note, left_out = whole_situation(corpus, situation, use_meaning, include_dreams)
    if k > 0:
        ranked = ranked[:max(k, POOL)]
    found = []
    for i in ranked:
        score, meaning_rank, word_rank = scored[i]
        entry = {'name': corpus.names[i], 'type': corpus.types[i], 'shard_id': corpus.ids[i],
                 'summary': corpus.summaries[i], 'formed': corpus.created[i][:10], 'score': round(score, 4),
                 'meaning_rank': meaning_rank, 'word_rank': word_rank}
        belief = corpus.beliefs.get(corpus.ids[i])
        if belief:
            successor = corpus.ids.index(belief['now_id']) if belief.get('now_id') in corpus.ids else None
            entry['no_longer_held'] = {'until': belief.get('until'), 'kind': ENDED.get(belief.get('kind'), belief.get('kind')),
                                       'why': belief.get('why'), 'now': belief.get('now'),
                                       'now_summary': corpus.summaries[successor] if successor is not None else ''}
        found.append(entry)
    n = k if k > 0 else len(found)
    return {'situation': situation, 'searched': len(corpus), 'by_meaning': note, 'selected': found[:n],
            'next': [f['name'] for f in found[n:]], 'dreams_left_out': left_out,
            'seconds': round(time.perf_counter() - start, 2), 'db': corpus.db_path}


def fetch(ident, db_path=None):
    """One memory by its exact name, its id, or the first six or more characters of its id. Never a guess."""
    conn = memory_schema.connect(db_path or paths.DB_PATH, write=False)
    try:
        cols = 'canonical_name, shard_id, shard_type, status, summary, full_content, attributes_json, created_at, updated_at'
        for where, value in (('canonical_name = ?', ident), ('shard_id = ?', ident),
                             ("shard_id LIKE ? || '%'", ident if len(ident) >= 6 else '-')):
            rows = conn.execute('SELECT %s FROM shards WHERE %s ORDER BY status = \'ACTIVE\' DESC, version DESC' % (
                cols, where), (value,)).fetchall()
            if len(rows) > 1 and where.startswith('shard_id LIKE'):
                raise RecallError('recall: %r fits %d memories: %s' % (ident, len(rows), ', '.join(r[0] for r in rows[:8])))
            if rows:
                return dict(zip(cols.split(', '), rows[0]))
        near = conn.execute("SELECT canonical_name FROM shards WHERE canonical_name LIKE '%' || ? || '%' LIMIT 5",
                            (ident,)).fetchall()
        raise RecallError('recall: no memory is called %r.%s' % (
            ident, ' Similar names: ' + ', '.join(r[0] for r in near) if near else ''))
    finally:
        conn.close()


def inventory(db_path=None):
    c = Corpus(db_path)
    return {'db': c.db_path, 'memories': len(c), 'with_a_vector': sum(1 for v in c.vectors if v),
            'by_type': dict(collections.Counter(c.types).most_common()), 'views_no_longer_held': len(c.beliefs),
            'dreams_kept': len(c.kept_dreams), 'oldest': min(c.created)[:10], 'newest': max(c.created)[:10],
            'search_by_meaning': fast_encoder.get_encoder()[1]}


def short(text, n):
    text = ' '.join((text or '').split())
    return text if len(text) <= n else text[:n - 3] + '...'


def render(out, verbose=False):
    lines = ['RECALL: %s' % short(out['situation'], 300),
             '%d memories searched in %.2f s; by meaning: %s' % (out['searched'], out['seconds'], out['by_meaning'])]
    if not out['by_meaning'].startswith('ok'):
        lines.append('SEARCHED BY WORDS ONLY: a memory that says it in other words was not found.')
    if not out['selected']:
        lines += ['', 'Nothing found. Say it in other words, or see what is there: ct recall.py --what-do-you-hold']
    for n, e in enumerate(out['selected'], 1):
        lines += ['', '%2d. [%s] %s' % (n, e['type'], e['name']), '    %s' % short(e['summary'], 2000 if verbose else 260)]
        gone = e.get('no_longer_held')
        if gone:
            lines += ['    NO LONGER HELD since %s (%s): %s' % (gone['until'], gone['kind'], short(gone['why'], 200)),
                      '    NOW: %s | %s' % (gone['now'], short(gone['now_summary'], 260))]
        lines.append('    formed %s; meaning rank %s, word rank %s' % (e['formed'] or '?', e['meaning_rank'] or '-',
                                                                       e['word_rank'] or '-'))
    if out['selected']:
        lines += ['', 'There is no threshold: the last ones may have little to do with it. The whole text of one: '
                      'ct recall.py --shard NAME']
    if out['dreams_left_out']:
        lines.append('Dreams that would have placed (--include-dreams): %s' % ', '.join(out['dreams_left_out']))
    if verbose and out['next']:
        lines.append('Next in line: %s' % ', '.join(out['next']))
    return '\n'.join(lines)


def render_shard(r):
    belief = _json(r['attributes_json']).get('belief')
    return '\n'.join(['%s  [%s]%s' % (r['canonical_name'], r['shard_type'],
                                      '' if r['status'] == 'ACTIVE' else '  ' + r['status'] + ': recall does not show it'),
                      'id %s, formed %s, changed %s' % (r['shard_id'], (r['created_at'] or '')[:16],
                                                        (r['updated_at'] or '')[:16])] +
                     (['NO LONGER HELD since %s: %s  -> %s' % (belief.get('until'), belief.get('why'), belief.get('now'))]
                      if isinstance(belief, dict) else []) +
                     ['', r['summary'] or ''] +
                     (['', r['full_content']] if (r['full_content'] or '').strip() not in ('', (r['summary'] or '').strip())
                      else []))
