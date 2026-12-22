# -*- coding: utf-8 -*-
"""The experiment kit, on an invented memory of a bakery and a garden: every step runs, nothing is written to the memory,
and every scorer can say no. Works from tests/ and from experiments/."""
import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, 'tests'), os.path.join(REPO, 'experiments')]
import harness as h                                       # noqa: E402

a = h.Home('bakery').use().put_memory()
import common                                             # noqa: E402
import judge                                              # noqa: E402
import moments                                            # noqa: E402
import stats                                              # noqa: E402

near = lambda x, y: abs(x - y) < 0.002  # noqa: E731
h.check('kappa: same 1, reversed below 0, one value only 0', stats.weighted_kappa([0, 1, 2], [0, 1, 2]) == 1 and
        stats.weighted_kappa([0, 1, 2], [2, 1, 0]) < 0 and stats.weighted_kappa([1, 1], [1, 1]) == 0)
h.check('exact paired test, against values worked out by hand', near(stats.exact_paired(8, 0), 2 / 256) and
        near(stats.exact_paired(1, 5), 14 / 64) and stats.exact_paired(3, 3) == 1 and stats.exact_paired(0, 0) == 1)
low, high = stats.binomial_interval(8, 12)
h.check('exact interval: 8 of 12 is 35 to 90%', near(low, 0.349) and near(high, 0.901), (low, high))
h.check('exact interval: none of 10, and a large n', near(stats.binomial_interval(0, 10)[1], 0.308) and
        0.48 < stats.binomial_interval(2500, 5000)[0] < 0.5)
h.check('bootstrap: a clear gain excludes 0, noise does not', stats.paired_bootstrap([5, 6, 7, 5, 6] * 4)[1] > 0 and
        stats.paired_bootstrap([5, -5] * 10)[1] < 0)
h.check('permutation: a value like all others has p 1, a value above all a small one',
        stats.permutation_null(1, lambda r: 1, 99)[0] == 1 and stats.permutation_null(2, lambda r: 1, 99)[0] == 0.01)

# --- moments from an invented transcript


def record(kind, content, day, **more):
    return dict({'type': kind, 'timestamp': '2026-05-0%dT08:00:00.000Z' % day, 'message': {'role': kind, 'content': content}}, **more)


ASK, DESCRIBED = 'Which flour did we order for the rye loaves last week?', 'the rye loaves came out flat again this morning'
talk = [record('assistant', [{'type': 'text', 'text': 'The oven is warm.'}], 1), record('user', ASK, 2), record('user', 'yes', 2),
        record('user', 'A notice from the system that nobody has typed at all', 2, isMeta=True),
        record('user', 'A finished job that reports back to the conversation', 2, origin={'kind': 'task-notification'}),
        record('user', 'What a program asked through the command line', 2, entrypoint='sdk-cli'),
        record('user', 'What a helper was asked to do in the side conversation', 2, isSidechain=True),
        record('assistant', [{'type': 'tool_use', 'id': 't1', 'name': 'Bash',
                             'input': {'command': 'ct recall.py --situation "%s"' % DESCRIBED}}], 3),
        record('user', [{'type': 'tool_result', 'tool_use_id': 't1', 'content': 'RECALL: secret of the sourdough'}], 3),
        record('assistant', [{'type': 'text', 'text': 'It was the dark flour.'}], 4)]
folder = os.path.join(a.claude, 'projects', 'shop')
common.write_lines(os.path.join(folder, 'one.jsonl'), talk)
common.write_lines(os.path.join(folder, 'resumed.jsonl'), talk[:3])
typed, _ = h.quiet(moments.collect, os.path.dirname(folder))
h.check('moments: only what a person typed, once', [m['text'] for m in typed] == [ASK], typed)
h.check('moments: what came before and after, without the answer of recall', typed[0]['before'] == 'The oven is warm.' and
        'dark flour' in typed[0]['next'] and 'sourdough' not in typed[0]['next'], typed)
called, _ = h.quiet(moments.collect, os.path.dirname(folder), 'recalls')
h.check('moments: the calls of recall', [m['text'] for m in called] == [DESCRIBED] and 'sourdough' not in called[0]['next'], called)
OUT = os.path.join(a.base, 'out')
_, said = h.quiet(moments.main, ['--out', os.path.join(OUT, 'm.jsonl')])
h.check('moments: warns that the file is private', 'PRIVATE' in said and len(common.read_lines(os.path.join(OUT, 'm.jsonl'))) == 1)

# --- judge
box = os.path.join(OUT, 'judge')
pages = [{'context': {'the_moment': 'key ghp' + '_aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY'},
          'items': {'x%d' % i: 'loaf %d' % i for i in range(3)}}] * 2
h.quiet(judge.write_batches, box, pages, 'Is it bread?', {})
key = common.read_json(os.path.join(box, 'key.json'))
with open(os.path.join(box, 'for-judges', 'batch1.json'), encoding='utf-8') as fh:
    shown = fh.read()
h.check('judge: the batch shows neither the names nor a password', 'x1' not in shown and 'aB3d' not in shown and 'loaf 1' in shown)
h.check('judge: batches are never made twice', 'exists' in h.raises(common.Refused, judge.write_batches, box, pages, 'Q', {}))
GOOD = [{'id': i, 'r': 1} for i in key['ids']]


def answers(rows, name='r.jsonl', where=OUT):
    path = os.path.join(where, name)
    common.write_lines(path, rows)
    return path


h.check('judge: complete ratings are read', len(judge.read_ratings(key, answers(GOOD))) == 6)
for what, rows in (('a missing id', GOOD[1:]), ('an id twice', GOOD + GOOD[:1]), ('an unknown id', GOOD + [{'id': 'P9', 'r': 0}]),
                   ('a 3', [{'id': GOOD[0]['id'], 'r': 3}] + GOOD[1:]), ('a true', [{'id': GOOD[0]['id'], 'r': True}] + GOOD[1:])):
    h.check('judge: refuses %s' % what, h.raises(common.Refused, judge.read_ratings, key, answers(rows)))
h.check('judge: refuses a single judge', 'two' in h.raises(common.Refused, judge.read_all, box, [answers(GOOD)]))

if not h.PACKAGES:
    h.skip('the experiments on the invented memory', 'numpy, onnxruntime or tokenizers is not on this machine')
    h.done()

import dreams                                             # noqa: E402
import embed_missing                                      # noqa: E402
import fast_encoder                                       # noqa: E402
import memory_nudge_hook                                  # noqa: E402
import memory_schema                                      # noqa: E402
import order_null                                         # noqa: E402
import recall_core                                        # noqa: E402
import recall_methods                                     # noqa: E402
import reminder                                           # noqa: E402
import shard_write                                        # noqa: E402

fast_encoder._CACHED = h.fake_encoder()
encode, conn = fast_encoder._CACHED[0], memory_schema.connect(a.db)
THINGS = ('rye oven crust flour yeast salt butter honey basket scale apron window tulip hedge spade compost rake pond '
          'gravel fence seedling pruning ladder bucket').split()


def add(name, text, body='', kind='LESSON', day='2026-03-01'):
    sid = shard_write.insert_shard(conn, canonical_name=name, shard_type=kind, summary=text, full_content=body or text,
                                   writer='test',
                                   created_at=day + 'T00:00:00+00:00')
    embed_missing.store(conn, sid, encode('%s: %s' % (name, text)))
    return sid


ids = {t: add('about-%s' % t, 'The %s needs care: %s first, then %s.' % (t, t, t), ' '.join(
    '%s is looked after on day %d by whoever comes early.' % (t, d) for d in range(8))) for t in THINGS}
later = add('about-the-future', 'The rye oven crust was mended later on.', day='2026-08-01')
for x, y in zip(THINGS[::2], THINGS[1::2]):
    add('dream-%s-%s' % (x, y), 'Patience.',
        'Source A: %s-note: The %s waits.\nSource B: %s-note: The %s waits.\n\nDream insight: Good '
        'things take patience, %s and %s alike.' % (x, x, y, y, x, y), 'DREAM')
conn.commit()
conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
conn.close()
digest = lambda: hashlib.sha256(open(a.db, 'rb').read()).hexdigest()  # noqa: E731,SIM115
BEFORE = digest()
MOMENTS = [{'ts': '2026-05-01T08:00:00Z', 'text': 'We are busy with the %s and wonder what the %s needs' % (t, t),
            'next': 'Then the %s was done. ' % t * 20}
           for t in THINGS] + [{'ts': '2026-05-01T09:00:00Z', 'text': 'Good evening, talk number %d, sunny weather today' % i,
                                'next': 'Nothing came of it. ' * 20} for i in range(40)]


def rate(out, truth, shuffled=False):
    """Two judges who know the truth, or who deal the same ratings out at random. Returns what a scorer takes."""
    key = common.read_json(os.path.join(out, 'key.json'))
    rows = [dict({'id': i}, **truth(key, *place)) for i, place in key['ids'].items()]
    if shuffled:
        marks = [{f: r[f] for f in key['fields']} for r in rows]
        random.Random(5).shuffle(marks)
        rows = [dict({'id': r['id']}, **m) for r, m in zip(rows, marks)]
    return h.quiet(judge.read_all, out, [answers(rows, 'one.jsonl', out), answers(rows, 'two.jsonl', out)])[0]


# --- recall_methods
corpus = common.Past(a.db).at(MOMENTS[0])
found = recall_methods.search(corpus, MOMENTS[0]['text'], random.Random(1))
h.check('recall: "whole" is what recall itself returns', [corpus.ids[i] for i in found['whole']] == [
    e['shard_id'] for e in recall_core.recall(MOMENTS[0]['text'], corpus=corpus)['selected']])
h.check('recall: nothing from after the moment, and no dream', later in corpus.ids and all(
    corpus.ids[i] != later and corpus.types[i] != 'DREAM' for way in found.values() for i in way))
out = os.path.join(OUT, 'recall')
h.quiet(recall_methods.build, MOMENTS[:24], out, 'next', 24, 1, a.db)
with open(os.path.join(out, 'for-judges', 'batch1.json'), encoding='utf-8') as fh:
    first = json.load(fh)[0]
h.check('recall: judges see what happened next, and no name', 'what_happened_next' in first and 'about-' not in json.dumps(first))
h.check('recall: refuses moments without what happened next', 'next' in h.raises(
    common.Refused, recall_methods.build, [{'text': 'x' * 40}] * 9, out + '2', 'next', 9, 1, a.db))
DATA = common.read_json(os.path.join(out, 'key.json'))['data']
only_whole = lambda key, page, name: {'r': 2 * (name in DATA[page]['ways']['whole'][:5] and  # noqa: E731
                                          name not in DATA[page]['ways']['words'][:1])}
result, text = h.quiet(recall_methods.score, *rate(out, only_whole), draws=200)
h.check('recall: a real gain over words only is seen', result.get('whole against words') == 'BETTER', text)
result, text = h.quiet(recall_methods.score, *rate(out, only_whole, shuffled=True), draws=200)
h.check('CAN FAIL: shuffled ratings show no better way of searching', 'BETTER' not in result.values(), text)
key, judges, _ = rate(out, only_whole)
h.check('CAN FAIL: judges who do not agree give no verdict', h.quiet(recall_methods.score, key, judges, 0.1)[0] == {})

# --- reminder, by the next step
memory_nudge_hook.SPEAK_AT = 0.3                          # the stand-in for the model has another scale than the model
reminder.NEXT_STEP['speaks_from'] = 0.3
SPOKEN = [dict(MOMENTS[i], text='Look after the %s and the %s, first the %s and then the %s' % ((t, THINGS[(i + step) % 24]) * 2))
          for step in (1, 5) for i, t in enumerate(THINGS)]
out = os.path.join(OUT, 'next')
_, built = h.quiet(reminder.build_next_step, SPOKEN + MOMENTS[24:] + SPOKEN[:3], out, 100, 1, a.db)
key = common.read_json(os.path.join(out, 'key.json'))
seen = {}
for f in ('for-judges-a', 'for-judges-b'):
    for name in sorted(n for n in os.listdir(os.path.join(out, f)) if n.startswith('batch')):
        seen.setdefault(f, []).extend(common.read_json(os.path.join(out, f, name)))
told = {f: [p['the_moment'] for p in v] for f, v in seen.items()}
N = len(told['for-judges-a'])
h.check('next step: every moment once in each folder, never twice in one', N >= 40 and all(
    len(v) == len(set(v)) == N for v in told.values()) and set(told['for-judges-a']) == set(told['for-judges-b']) and
    len(set(told['for-judges-a']) - {m['text'] for m in SPOKEN}) <= 4, built)
by_page = {p['items'][0]['id']: p for v in seen.values() for p in v}
both = {}
for i, (page, _) in key['ids'].items():
    both.setdefault(key['data'][page][0], {})[key['data'][page][1]] = by_page[i]
h.check('next step: the two pages of a moment share the moment and no memory; offers are dated', len(both) == N and all(
    x['own']['the_moment'] == x['foreign']['the_moment'] and
    not set(x['own']['items'][0]['offer']) & set(x['foreign']['items'][0]['offer']) and
    x['own']['items'][0]['offer'][0].startswith('2026-03-01: ') for x in both.values()))
h.check('next step: both arms in both folders', all(
    sum(key['data'][key['ids'][i][0]][1] == 'own' for i in v) in (N // 2, N - N // 2) for v in key['folders'].values()))


def next_step(better, misled, where=out, shuffled=False):
    """The verdict when two judges for each folder answer by these rules of (is it its own offer, number of the moment)."""
    key, files = common.read_json(os.path.join(where, 'key.json')), []
    marks = {i: {'better': int(better(arm == 'own', m)), 'misled': int(misled(arm == 'own', m))}
             for i, (page, _) in key['ids'].items() for m, arm in [key['data'][page]]}
    if shuffled:
        marks = dict(zip(marks, random.Random(5).sample(list(marks.values()), len(marks))))
    for folder, ids_ in key['folders'].items():
        files += [answers([dict({'id': i}, **marks[i]) for i in ids_], '%s-%d.jsonl' % (folder, j), where) for j in (1, 2)]
    return h.quiet(lambda: reminder.score_next_step(*judge.read_folders(where, files)))


helps, never = (lambda own, m: own and m % 3 == 0), (lambda own, m: False)
h.check('next step: a reminder that helps passes', next_step(helps, never)[0] == 'PASS', next_step(helps, never)[1])
h.check('CAN FAIL: shuffled ratings do not pass', next_step(lambda own, m: own, never, shuffled=True)[0] == 'NOT PASSED')
h.check('CAN FAIL: a reminder that helps and misleads', next_step(helps, lambda own, m: own and m % 4 == 0)[0] == 'NOT PASSED')
h.check('CAN FAIL: help that any offer would give', next_step(lambda own, m: m % 3 == 0, never)[0] == 'NOT PASSED')
h.check('CAN FAIL: help that is too rare', next_step(lambda own, m: own and m % 12 == 0, never)[0] == 'NOT PASSED')
few = os.path.join(OUT, 'few')
h.quiet(reminder.build_next_step, SPOKEN[:20], few, 100, 1, a.db)
h.check('next step: fewer than 30 moments give no verdict', next_step(helps, never, few)[0] == 'NO VERDICT')
files = [os.path.join(out, 'for-judges-%s-%d.jsonl' % x) for x in (('a', 1), ('a', 2), ('b', 1))]
h.check('next step: refuses three files, or one of them twice', all(h.raises(
    common.Refused, judge.read_folders, out, f) for f in (files, files + files[2:])))
counted = next(x for x in next_step(helps, never)[1].splitlines() if 'better own' in x).split(';')[0]
groups = judge.read_folders(out, files + [os.path.join(out, 'for-judges-b-2.jsonl')])[1]
groups['for-judges-a'][0] = {i: {'better': 1, 'misled': 0} for i in groups['for-judges-a'][0]}
h.check('next step: a yes of one judge alone does not count', counted in h.quiet(
    reminder.score_next_step, key, groups)[1])

# --- reminder, tuned on one half
out = os.path.join(OUT, 'reminder')
h.quiet(reminder.build_tune, MOMENTS, out, 'next', 64, 1, a.db)
truth = lambda key, page, name: {'r': 2 * (name in key['data'][page]['shown'] and  # noqa: E731
                                       key['data'][page]['best'] >= 0.3)}
result, text = h.quiet(reminder.score, *rate(out, truth), draws=200)
h.check('reminder: a number that knows when to speak passes', result == {'shipped': True, 'yours': True}, text)
result, text = h.quiet(reminder.score, *rate(out, truth, shuffled=True), draws=200)
h.check('CAN FAIL: with shuffled ratings no reminder passes', result == {'shipped': False, 'yours': False}, text)
files = [os.path.join(out, 'one.jsonl'), os.path.join(out, 'two.jsonl')]
h.quiet(reminder.score_once, out, files)
h.check('reminder: the second reading is the first one again', 'read before' in h.quiet(reminder.score_once, out, [])[1])

# --- dreams
out = os.path.join(OUT, 'dreams')
h.quiet(dreams.texts, out, db=a.db)
sources = common.read_json(os.path.join(out, 'sources.json'))
claims = lambda f: common.write_lines(os.path.join(out, 'claims.jsonl'),  # noqa: E731
                                          [{'id': t, 'claim': f(s)} for t, s in sources.items()])
claims(lambda s: s['text'])
h.check('CAN FAIL: claims that name their sources are refused',
        'give their sources away' in h.raises(common.Refused, dreams.build, out))
claims(lambda s: 'Good things take patience')
h.quiet(dreams.build, out)
truth = lambda key, page, name: dict.fromkeys('ab', int(key['data'][page][0] != 'decoy'))  # noqa: E731
h.check('dreams: connections that hold pass', h.quiet(dreams.score, *rate(out, truth), draws=200)[0] is True)
h.check('CAN FAIL: shuffled ratings do not', h.quiet(dreams.score, *rate(out, truth, shuffled=True), draws=200)[0] is False)
result, text = h.quiet(dreams.score, *rate(out, lambda *x: {'a': 1, 'b': 1}), draws=200)
h.check('CAN FAIL: a judge who says yes to everything: horoscopes', result is False and 'HOROSCOPES' in text, text)

# --- order_null
PAIRS = [{'situation': 'somebody rings about wish%d' % i, 'memory': 'about-' + t} for i, t in enumerate(THINGS)]
own = [{'memory': 'about-' + t, 'sentence': 'when somebody rings about wish%d' % i} for i, t in enumerate(THINGS)]
same = [{'memory': 'about-' + t, 'sentence': 'when somebody rings about wishes'} for t in THINGS]
result, text = h.quiet(order_null.score, PAIRS, own, a.db, 40)
h.check('order: its own sentence helps; the stand-in cannot read word order, and that shows', result == 'ITS OWN SENTENCE HELPS' and
        'a list of its words' in text, text)
h.check('CAN FAIL: one sentence for all does not count as help', h.quiet(order_null.score, PAIRS, same, a.db, 40)[0] in (
    'ANY SENTENCE WOULD DO', 'NO HELP'))

h.check('the memory is byte for byte what it was', digest() == BEFORE)
for name in ('recall_methods', 'reminder', 'dreams', 'order_null', 'moments', 'judge'):
    p = a.run([sys.executable, os.path.join(os.path.dirname(common.__file__), name + '.py'), '--help'])
    h.check('%s.py explains itself' % name, p.returncode == 0 and name + '.py' in p.stdout, p.stderr)
h.done()
