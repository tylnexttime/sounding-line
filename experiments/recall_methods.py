# -*- coding: utf-8 -*-
"""recall_methods.py -- which way of searching finds what a real moment needed?

    python recall_methods.py build --moments out/moments.jsonl --out out/recall
    ... two judges rate out/recall/for-judges ...
    python recall_methods.py score --out out/recall JUDGE1.jsonl JUDGE2.jsonl

Every moment is searched as recall does it (the whole description, by words and by meaning, ranks joined), by words
only, by meaning only, with other weights than half and half, and at random (the floor). Only memories that were there
at that moment can be found.

The best weight is picked on one half of the moments and read on the other half. Picked and read on the same moments,
the best of several weights always looks good.
"""
import random

import common
import judge
import recall_core
import stats

K = recall_core.DEFAULT_K
WEIGHTS = {'mix10': 0.10, 'mix25': 0.25, 'mix75': 0.75, 'mix90': 0.90}     # the share of meaning; recall itself is 0.50
QUESTION = {
    'next': 'Read what happened next. Would this memory, had it been in view at that moment, have helped with what actually\n'
            'turned out to be needed? 0 = no, 1 = somewhat, 2 = directly. Sharing words with the moment is not helping.',
    'text': 'Would having this memory in view at that moment have helped? 0 = no, 1 = somewhat, 2 = directly.'}
MARKS = {'kappa': 0.40, 'random_at_most': 15.0, 'level': 0.95}


def search(corpus, text, rng):
    """{way: the K memories it returns, best first}, over what the corpus allows at this moment."""
    whole, scored, note, _ = recall_core.whole_situation(corpus, text)
    if not note.startswith('ok'):
        raise common.Refused('search by meaning does not work here: ' + note)
    words = recall_core.whole_situation(corpus, text, use_meaning=False)[0]
    found = {'whole': whole, 'words': words, 'meaning': sorted((i for i in scored if scored[i][1]), key=lambda i: scored[i][1])}
    for name, w in WEIGHTS.items():
        def total(i, w=w):
            _, by_meaning, by_word = scored[i]
            return sum(share / (recall_core.RRF_K + rank) for share, rank in ((w, by_meaning), (1 - w, by_word)) if rank)
        found[name] = sorted(scored, key=lambda i: (-total(i), corpus.names[i]))
    found['random'] = rng.sample(corpus.rows(), K)
    return {name: rows[:K] for name, rows in found.items()}


def build(moments, out, judge_by='next', n=40, seed=1, db=None):
    corpus, rng = common.Past(db), random.Random(seed)
    moments = common.usable(moments, judge_by)
    ready = [m for m in moments if len(corpus.at(m).rows()) >= 2 * K]        # with fewer, chance finds them too
    print('%d of these moments had at least %d memories to choose from.' % (len(ready), 2 * K))
    chosen = rng.sample(ready, min(n, len(ready)))
    if len(chosen) < 4:
        raise common.Refused('%d moments are too few' % len(chosen))
    pages, data = [], []
    for number, m in enumerate(chosen):
        found = search(corpus.at(m), m['text'], rng)
        pages.append({'context': common.context_of(m, judge_by),
                      'items': {corpus.ids[i]: corpus.card(i) for rows in found.values() for i in rows}})
        data.append({'half': 'TUNE' if number % 2 else 'READ', 'ways': {w: [corpus.ids[i] for i in r] for w, r in found.items()}})
    judge.write_batches(out, pages, QUESTION[judge_by], dict(MARKS, judged_by=judge_by), data, seed=seed)


def share(scores, page, names):
    """Useful places out of K, in percent. An empty place counts as not useful: finding little is not being right."""
    return 100.0 * sum(scores[page, n] >= 1 for n in names) / K


def score(key, judges, kappa, draws=2000):
    """Prints the table and the comparisons; returns {comparison: verdict}."""
    scores, data, marks = judge.means(key, judges), key['data'], key['marks']
    average = lambda way, pages, s=scores: sum(share(s, p, data[p]['ways'][way]) for p in pages) / len(pages)  # noqa: E731
    every, tune, read = range(len(data)), *([p for p, d in enumerate(data) if d['half'] == h] for h in ('TUNE', 'READ'))
    print('\nUseful places of %d, %d moments, judged by %s:' % (K, len(data), marks['judged_by']))
    for way in ('whole', 'words', 'meaning', *WEIGHTS, 'random'):
        print('  %-8s %5.1f%%' % (way, average(way, every)))
    if kappa < marks['kappa'] or average('random', every) > marks['random_at_most']:
        print('NO VERDICT: the judges do not agree enough, or random memories count as useful.')
        return {}
    best = max(('whole', *WEIGHTS), key=lambda way: average(way, tune))      # 'whole' is first: it wins a tie
    print('Best weight on the tuning half: %s\n' % (
          best if best != 'whole' else 'none beats half and half, so there is nothing to read'))
    verdicts, level = {}, 1 - (1 - marks['level']) / 3    # three comparisons share the risk of one false alarm
    for a, b, pages in (('whole', 'words', every), ('whole', 'meaning', every),
                        (best, 'whole', read))[:3 if best != 'whole' else 2]:
        gap = lambda s: [share(s, p, data[p]['ways'][a]) - share(s, p, data[p]['ways'][b]) for p in pages]  # noqa: E731,B023
        gaps = gap(scores)
        mean, low, high = stats.paired_bootstrap(gaps, level)
        p_null, _ = stats.permutation_null(mean, lambda rng: sum(gap(judge.shuffle_within_pages(scores, rng))) / len(gaps), draws)
        sign = stats.exact_paired(sum(g > 0 for g in gaps), sum(g < 0 for g in gaps))
        verdict = 'BETTER' if low > 0 and p_null <= 0.05 else 'WORSE' if high < 0 else 'NO DECISION'
        verdicts['%s against %s' % ('tuned' if b == 'whole' else a, b)] = verdict
        print('%s against %s: %+.1f points, %.1f%% interval %+.1f to %+.1f; sign test p %.3f; shuffled ratings do as well '
              'with p %.4f -> %s' % (a, b, mean, 100 * level, low, high, sign, p_null, verdict))
        if verdict == 'NO DECISION':
            print('  This is not "no difference": anything inside that interval is still possible.')
    return verdicts


def main(argv):
    a = common.arguments(argv, __doc__, ['build', 'score'], n=40)
    if a.command == 'build':
        build(common.read_lines(a.moments), a.out, a.judge_by, a.n, a.seed, a.db)
    else:
        score(*judge.read_all(a.out, a.ratings))
    return 0


if __name__ == '__main__':
    common.run(main)
