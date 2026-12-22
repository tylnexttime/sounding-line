# -*- coding: utf-8 -*-
"""reminder.py -- would the memory that speaks up by itself help you, or nag?

    python reminder.py build --moments out/messages.jsonl --out out/reminder
    ... two judges rate for-judges-a, two others for-judges-b ...
    python reminder.py score --out out/reminder A1.jsonl A2.jsonl B1.jsonl B2.jsonl

--test next-step (the default) takes the moments when the shipped reminder would speak, and shows each of them twice: with
its own offer, and with the offer of another moment. Judges who know what happened next say whether reading it first
would have improved the next steps, or misled. No judge sees a moment twice.

--test tune asks a softer question, whether an offered memory was useful, and reads two rules for when to speak:
  SHIPPED  the number in memory_nudge_hook.py. It was chosen elsewhere, so all your messages are new to it.
  YOURS    the best number on one half of your messages, read ONCE on the other half. The reading is kept in
           OUT/reading.txt, and asking again shows that one: a second look, after changing something, is tuning.
Its batches are in one folder, for-judges, and it takes one file from each of two judges.
"""
import contextlib
import io
import os
import random

import common
import fast_encoder
import judge
import memory_nudge_hook as hook
import recall_methods
import stats

# MARKS are for --test tune, NEXT_STEP for --test next-step.
MARKS = {'kappa': 0.40, 'right_when_it_speaks': 0.60, 'silent_at_least': 0.50, 'catches_at_least': 1 / 3, 'null_p': 0.05}
NEXT_STEP = {'speaks_from': hook.SPEAK_AT, 'better_at_least': 0.20, 'foreign_better_at_most': 0.05, 'misled_at_most': 0.10,
             'kappa_on_better': 0.40, 'moments_at_least': 30}
NEXT_QUESTION = """Each page tells of a moment, of what happened next, and of an offer: one or
two dated memories that could have been shown to the assistant at that moment. Some offers belong to other
moments. Two answers for each offer, 1 = yes, 0 = no:
"better"  Had the assistant read this first, would its next steps have been better than what happened? Say yes only if you
          can name the step that would have changed. Being on the topic, being known already, or being found a step later
          at no cost is a no.
"misled"  Would acting on this offer have sent the assistant wrong?"""


def offers(moments, corpus, rng):
    """(moment, {id of a memory that was there: its row}, what the reminder would show, how close it is), in random order."""
    encode, note = fast_encoder.get_encoder()
    if encode is None:
        raise common.Refused('search by meaning does not work here: ' + note)
    moments = list({m['text']: m for m in moments}.values())
    for m in rng.sample(moments, len(moments)):
        there = {corpus.ids[i]: i for i in corpus.at(m).rows()}
        shown, best = hook.offer(m['text'][:4000], corpus.db_path, set(corpus.ids) - set(there), encode)
        if shown:
            yield m, there, shown, best


def build_next_step(moments, out, n=100, seed=1, db=None):
    corpus, rng, spoken = common.Past(db), random.Random(seed), []
    for m, there, shown, best in offers(common.usable(moments, 'next'), corpus, rng):
        if best >= NEXT_STEP['speaks_from']:
            spoken.append((m, set(there), {s['shard_id'] for s in shown},
                           {'offer': ['%s: %s' % (s['date'], corpus.card(there[s['shard_id']])) for s in shown]}))
        if len(spoken) == n:
            break
    pages, data, used = [], [], [0] * len(spoken)
    for m, there, own, offer in spoken:
        # Nothing newer than the moment: its date would tell the judge that the offer is foreign.
        others = [k for k, x in enumerate(spoken) if not x[2] & own and x[2] <= there]
        if not others:
            continue
        k = min(others, key=lambda k: (used[k], rng.random()))      # every offer serves as a foreign one about equally often
        used[k] += 1
        own_folder = len(pages) // 2 % 2
        for arm, what, folder in (('own', offer, own_folder), ('foreign', spoken[k][3], 1 - own_folder)):
            pages.append({'context': common.context_of(m, 'next'), 'items': {'offer': what}, 'folder': 'for-judges-' + 'ab'[folder]})
            data.append([(len(pages) - 1) // 2, arm])
    print('The reminder would speak at %d moments; %d of them have a foreign offer to compare with. %d different '
          'offers serve as foreign ones; if these are few, the same memories come up everywhere.' % (len(spoken), len(pages) // 2, sum(map(bool, used))))
    if len(pages) < 4:
        raise common.Refused('that is too few')
    if len(pages) // 2 < NEXT_STEP['moments_at_least']:
        print('WARNING: fewer than %d moments. There will be no verdict.' % NEXT_STEP['moments_at_least'])
    judge.write_batches(out, pages, NEXT_QUESTION, dict(NEXT_STEP, test='next-step'), data, ('better', 'misled'), (0, 1), seed)


def score_next_step(key, groups):
    """'PASS', 'NOT PASSED' or 'NO VERDICT'. A yes counts only when all judges of that folder say yes."""
    if any(len(g) != 2 for g in groups.values()):
        raise common.Refused('this test takes two judges for each folder')
    marks, n = key['marks'], len(key['data']) // 2
    pairs = {i: (g[0][i], g[1][i]) for g in groups.values() for i in g[0]}
    kappa = stats.weighted_kappa(*([p[k]['better'] for p in pairs.values()] for k in (0, 1)), values=(0, 1))
    print('Pass marks, written %s: %s' % (key['written'], marks))
    share = {}
    for field in ('better', 'misled'):
        for arm in ('own', 'foreign'):
            asked = [p for i, p in pairs.items() if key['data'][key['ids'][i][0]][1] == arm]
            yes = sum(x[field] and y[field] for x, y in asked)
            low, high = stats.binomial_interval(yes, n)
            share[field, arm] = yes / n
            print('  %-6s %-7s offer: %d of %d (%.0f%%, 95%% interval %.0f to %.0f%%); one judge or both: %d' % (
                field, arm, yes, n, 100 * yes / n, 100 * low, 100 * high, sum(x[field] or y[field] for x, y in asked)))
    print('Agreement on "better" (kappa): %.2f' % kappa)
    if n < marks['moments_at_least'] or kappa < marks['kappa_on_better']:
        verdict = 'NO VERDICT'
        print('Too few moments.' if n < marks['moments_at_least'] else
              'The judges do not agree enough, or nearly never said yes, and then agreement cannot be measured: read the counts.')
    else:
        verdict = 'PASS' if (share['better', 'own'] >= marks['better_at_least'] and
                             share['better', 'foreign'] <= marks['foreign_better_at_most'] and
                             share['misled', 'own'] <= marks['misled_at_most']) else 'NOT PASSED'
    print('-> ' + verdict)
    return verdict


def build_tune(moments, out, judge_by='next', n=100, seed=1, db=None):
    corpus, rng, pages, data = common.Past(db), random.Random(seed), [], []
    for m, there, shown, best in offers(common.usable(moments, judge_by), corpus, rng):
        shown = [s['shard_id'] for s in shown]
        others = [i for i in there if i not in shown]
        if not others:
            continue
        floor = rng.choice(others)                        # one random memory, so that a judge cannot say yes to everything
        pages.append({'context': common.context_of(m, judge_by),
                      'items': {s: corpus.card(there[s]) for s in shown + [floor]}})
        data.append({'half': 'READ' if len(pages) % 2 else 'TUNE', 'best': best, 'shown': shown, 'floor': floor})
        if len(pages) == n:
            break
    if len(pages) < 10:
        raise common.Refused('%d messages are too few' % len(pages))
    judge.write_batches(out, pages, recall_methods.QUESTION[judge_by], dict(MARKS, test='tune', judged_by=judge_by), data, seed=seed)


def count(rows, threshold):
    """rows: [(closeness, was one of the two useful)]. What happens if it speaks from this closeness on."""
    speaks = [good for best, good in rows if best >= threshold]
    offers = sum(good for _, good in rows)
    return {'speaks': len(speaks), 'right': sum(speaks), 'silent': len(rows) - len(speaks), 'offers': offers, 'all': len(rows)}


def reaches(c, marks):
    return bool(c['speaks'] and c['offers'] and c['right'] / c['speaks'] >= marks['right_when_it_speaks']
                and c['silent'] / c['all'] >= marks['silent_at_least'] and c['right'] / c['offers'] >= marks['catches_at_least'])


def tune(rows, marks):
    """The threshold that is right most often, among those that speak on a tenth of the messages and reach the marks."""
    fits = [(c['right'] / c['speaks'], c['right'], t) for t in sorted({best for best, _ in rows}) for c in [count(rows, t)]
            if c['speaks'] >= max(3, len(rows) / 10) and reaches(c, marks)]
    return max(fits)[2] if fits else None


def read(name, rows, threshold, marks, draws=2000):
    """Print one reading and return True if it passes."""
    c = count(rows, threshold)
    low, high = stats.binomial_interval(c['right'], c['speaks'])
    goods = [good for _, good in rows]

    def shuffled(rng):                                    # the same usefulness, at messages chosen without the number
        return sum(rng.sample(goods, c['speaks']))
    p, _ = stats.permutation_null(c['right'], shuffled, draws)
    ok = reaches(c, marks) and p <= marks['null_p']
    print('%s, speaks from %.3f: speaks on %d of %d, right %d (95%% interval %.0f to %.0f%%), catches %d of %d; speaking at '
          'random does as well with p %.4f -> %s' % (name, threshold, c['speaks'], c['all'], c['right'], 100 * low, 100 * high,
                                                     c['right'], c['offers'], p, 'PASS' if ok else 'NOT PASSED'))
    if ok and low < marks['right_when_it_speaks']:
        print('  It passes, but the interval reaches below the mark: a reason to run it in shadow mode, not a proof.')
    return ok


def score(key, judges, kappa, draws=2000):
    """{'shipped': passed, 'yours': passed}, or {} without a verdict."""
    scores, data, marks = judge.means(key, judges), key['data'], key['marks']
    rows = [(d['half'], d['best'], any(scores[p, s] >= 1 for s in d['shown'])) for p, d in enumerate(data)]
    print('Something useful was on offer at %d of %d messages; the random memory was useful at %d.' % (
        sum(good for _, _, good in rows), len(rows), sum(scores[p, d['floor']] >= 1 for p, d in enumerate(data))))
    if kappa < marks['kappa']:
        print('NO VERDICT: the judges do not agree enough.')
        return {}
    half = lambda name: [(best, good) for h, best, good in rows if h == name]  # noqa: E731
    result = {'shipped': read('SHIPPED', half('READ') + half('TUNE'), hook.SPEAK_AT, marks, draws), 'yours': False}
    threshold = tune(half('TUNE'), marks)
    if threshold is None:
        print('YOURS: no number reaches the marks even on the half it is chosen on. The other half was not used.')
    else:
        result['yours'] = read('YOURS, on the other half', half('READ'), threshold, marks, draws)
    return result


def score_once(out, files):
    path = os.path.join(out, 'reading.txt')
    if os.path.exists(path):
        print('This was read before. The first reading stands:\n')
    else:
        got = judge.read_all(out, files)                  # a refusal here is not a reading
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            score(*got)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.getvalue())
    with open(path, encoding='utf-8') as fh:
        print(fh.read())


def main(argv):
    a = common.arguments(argv, __doc__, ['build', 'score'], n=100, tests=('next-step', 'tune'))
    if a.command == 'score':
        if common.read_json(os.path.join(a.out, 'key.json'))['marks']['test'] == 'tune':
            score_once(a.out, a.ratings)
        else:
            score_next_step(*judge.read_folders(a.out, a.ratings))
    elif a.test == 'tune':
        build_tune(common.read_lines(a.moments), a.out, a.judge_by, a.n, a.seed, a.db)
    elif a.judge_by == 'text':
        raise common.Refused('--test next-step is always judged by what happened next')
    else:
        build_next_step(common.read_lines(a.moments), a.out, a.n, a.seed, a.db)
    return 0


if __name__ == '__main__':
    common.run(main)
