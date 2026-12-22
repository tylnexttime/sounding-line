# -*- coding: utf-8 -*-
"""dreams.py -- are the connections in the dreams real, or would they fit any two memories, like a horoscope?

    python dreams.py texts --out out/dreams                       1. dreams and notes, to be reduced to one claim each
    ... a model or a person writes out/dreams/claims.jsonl, following out/dreams/for-the-writer/INSTRUCTIONS.txt ...
    python dreams.py build --out out/dreams                       2. batches for the judges
    ... two judges rate out/dreams/for-judges ...
    python dreams.py score --out out/dreams JUDGE1.jsonl JUDGE2.jsonl

REAL     a dream's claim with the two memories it came from
DECOY    the same claim with the two memories of another dream
CONTROL  a claim from a note you wrote, with the two halves of that note: a judge who finds no support here cannot judge

Why the claim is bared first: a dream names its own memories, so with the full text anybody can tell real from decoy by
the shared words, without asking whether the connection holds. `build` measures that leak and refuses if it is there.
"""
import math
import os
import random

import common
import dream_review
import judge
import memory_schema
import paths
import stats
from fts_index import words_of

MARKS = {'control_at_least': 70.0, 'gain_at_least': 25.0, 'leak_at_most': 0.75, 'horoscope_from': 50.0, 'level': 0.95}
WRITER = """texts.jsonl holds one text per line. For each, write the ONE general claim it makes, in at most 25 words. Leave out
names, products, places, file names and every word that would tell which topic the text is about. If it makes no claim,
write NONE. Do not judge whether it is true. Give back one line for every id, in a file called claims.jsonl:
{"id": "T001", "claim": "..."}
"""
QUESTION = """The claim is said to follow from two pieces of text. Does piece A, BY ITSELF, support the claim? That is "a".
Does piece B, by itself, support it? That is "b". 0 = no, 1 = partly, 2 = clearly.
Supporting is more than being about something similar. A clever bridge that you have to build yourself is a 0."""


def texts(out, n=60, controls=20, seed=1, db=None):
    path = os.path.join(out, 'sources.json')
    if os.path.exists(path):
        raise common.Refused('%s exists; use another folder' % path)
    conn, rng = memory_schema.connect(db or paths.DB_PATH, write=False), random.Random(seed)
    try:
        found = [d['p'] for d in dream_review.dreams(conn)]
        notes = conn.execute("SELECT canonical_name, summary, full_content FROM shards WHERE status = 'ACTIVE' AND "
                             "shard_type = 'LESSON' AND length(full_content) >= 300 AND length(summary) >= 40 AND NOT "
                             + memory_schema.UNTOUCHED + ' ORDER BY shard_id').fetchall()
    finally:
        conn.close()
    if len(found) < 4 or len(notes) < 4:
        raise common.Refused('%d dreams and %d lessons of 300 characters or more; 4 of each are the least' % (
                    len(found), len(notes)))
    chosen = [{'kind': 'dream', 'A': a, 'B': b, 'text': t} for a, b, t in rng.sample(found, min(n, len(found)))]
    for name, summary, body in rng.sample(notes, min(controls, len(notes))):
        body = ' '.join(body.split())
        cut = body.index(' ', len(body) // 2) if ' ' in body[len(body) // 2:] else len(body) // 2
        chosen.append({'kind': 'control', 'A': '%s: %s' % (name, body[:cut][:560]),
                       'B': '%s: %s' % (name, body[cut:][:560]), 'text': summary})
    rng.shuffle(chosen)
    chosen = {'T%03d' % k: c for k, c in enumerate(chosen, 1)}
    folder = os.path.join(out, 'for-the-writer')
    common.write_lines(os.path.join(folder, 'texts.jsonl'),
                       [judge.without_keys({'id': k, 'text': c['text']}) for k, c in chosen.items()])
    with open(os.path.join(folder, 'INSTRUCTIONS.txt'), 'w', encoding='utf-8') as fh:
        fh.write(WRITER)
    common.write_json(path, chosen)
    print('%d dreams and %d notes are in %s.' % (len(found[:n]), min(controls, len(notes)), folder))


def leak(claims, sources, pairs):
    """How well plain word overlap tells real pairs from decoys. A shared rare word counts more than a common one."""
    bags = {t: [set(words_of(sources[t][side])) for side in 'AB'] for t in claims}
    every = [b for both in bags.values() for b in both]
    rarity = lambda w: math.log(1 + len(every) / (1 + sum(w in b for b in every)))  # noqa: E731
    overlap = lambda t, other: min(sum(rarity(w) for w in set(words_of(claims[t])) & b) for b in bags[other])  # noqa: E731
    return stats.auc([overlap(t, t) for t, _ in pairs], [overlap(t, other) for t, other in pairs])


def build(out, seed=1):
    sources, claims = common.read_json(os.path.join(out, 'sources.json')), {}
    for row in common.read_lines(os.path.join(out, 'claims.jsonl')):
        claims[row['id']] = str(row['claim']).strip()
    if set(claims) != set(sources):
        raise common.Refused('claims.jsonl must have every id once; it differs at %s' % sorted(set(claims) ^ set(sources))[:8])
    claims = {t: c for t, c in claims.items() if c.strip('. ').upper() != 'NONE'}
    real = sorted(t for t in claims if sources[t]['kind'] == 'dream')
    rng = random.Random(seed)
    side = lambda i: {sources[real[i]]['A'], sources[real[i]]['B']}  # noqa: E731
    order = stats.derange(len(real), rng, lambda i, j: bool(side(i) & side(j)))
    pairs = [(t, real[j]) for t, j in zip(real, order)]
    found = leak(claims, sources, pairs)
    print('Leak: word overlap alone tells real from decoy with AUC %.2f (0.5 = not at all, at most %.2f).' % (
          found, MARKS['leak_at_most']))
    if found > MARKS['leak_at_most']:
        raise common.Refused('the claims still give their sources away by their words. Have them written more generally')
    arms = [('real', t, t) for t in real] + [('decoy', t, o) for t, o in pairs]
    arms += [('control', t, t) for t in sorted(claims) if sources[t]['kind'] == 'control']
    pages = [{'context': {}, 'items': {'x': {'claim': claims[t], 'piece_A': sources[s]['A'], 'piece_B': sources[s]['B']}}}
             for _, t, s in arms]
    judge.write_batches(out, pages, QUESTION, MARKS, [[arm, t] for arm, t, _ in arms], fields=('a', 'b'), seed=seed, per_batch=40)


def score(key, judges, kappa=None, draws=2000):
    """One verdict per judge, and PASS only if all pass."""
    marks, verdicts = key['marks'], []
    for number, ratings in enumerate(judges, 1):
        held = {'real': {}, 'decoy': {}, 'control': {}}
        for ident, (page, _) in key['ids'].items():
            arm, t = key['data'][page]
            held[arm][t] = ratings[ident]['a'] >= 1 and ratings[ident]['b'] >= 1
        rate = {arm: 100.0 * sum(h.values()) / max(1, len(h)) for arm, h in held.items()}
        gaps = [100 * (held['real'][t] - held['decoy'][t]) for t in held['real']]
        mean, low, high = stats.paired_bootstrap(gaps, marks['level'])
        flip = lambda rng: sum(g * rng.choice((1, -1)) for g in gaps) / len(gaps)  # noqa: E731,B023  real or decoy: a coin
        p, _ = stats.permutation_null(mean, flip, draws)
        verdict = ('NO VERDICT, this judge misses the controls' if rate['control'] < marks['control_at_least'] else
                   'PASS' if mean >= marks['gain_at_least'] and low > 0 and p <= 0.05 else 'NOT PASSED')
        verdicts.append(verdict)
        print('Judge %d: holds with its own memories %.0f%%, with another dream\'s %.0f%%, controls %.0f%%; difference %+.0f, '
              'interval %+.0f to %+.0f, by a coin p %.4f -> %s' % (
                  number, rate['real'], rate['decoy'], rate['control'], mean, low, high, p, verdict))
        if rate['decoy'] >= marks['horoscope_from']:
            print('  HOROSCOPES: half of the claims or more fit memories they have nothing to do with.')
    passed = all(v == 'PASS' for v in verdicts)
    print('PASS: the connections belong to their memories.' if passed else 'No pass from every judge.')
    print('The first percentage is the one to live with: how many of your dreams hold at all.')
    return passed


def main(argv):
    a = common.arguments(argv, __doc__, ['texts', 'build', 'score'], n=60, moments=False)
    if a.command == 'texts':
        texts(a.out, a.n, seed=a.seed, db=a.db)
    elif a.command == 'build':
        build(a.out, a.seed)
    else:
        score(*judge.read_all(a.out, a.ratings))
    return 0


if __name__ == '__main__':
    common.run(main)
