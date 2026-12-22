# -*- coding: utf-8 -*-
"""judge.py -- blind judging: make the batches, check what comes back, turn it into scores.

THIS FILE CALLS NO MODEL AND NO NETWORK. It writes files; you give them to whoever judges: two people, two different
language models, yourself on another day. The batches hold your own memories and messages. Whoever judges them reads them.

    OUT/for-judges/     INSTRUCTIONS.txt and batch1.json ...: give a judge this folder and nothing else
    OUT/key.json        what each neutral id stands for, and the pass marks. Do not show it to a judge.

A test may make two such folders, for different judges, when nobody may see both.
Each judge returns one file with one line of JSON per id.

    python judge.py check OUT RATINGS.jsonl [RATINGS.jsonl ...]
"""
import argparse
import datetime
import itertools
import os
import random

import common
import secret_guard
import stats

INSTRUCTIONS = """You are a judge. Work alone, from these files only, and do not look for others.

Each batch is a list of pages. A page may describe a moment, and it holds items, each with an id.
For every item answer this question:

%(question)s

Allowed answers: %(allowed)s. The items are in random order; do not try to guess where they come from. Most may deserve a 0.

Give back one line for every id, in one file, and nothing else in it. Every id once, none left out:
%(example)s
"""


def without_keys(value):
    """Blank whatever looks like a password or a key, in any depth: a judge may be a service on the internet."""
    if isinstance(value, dict):
        return {k: without_keys(v) for k, v in value.items()}
    if isinstance(value, list):
        return [without_keys(v) for v in value]
    if isinstance(value, str):
        for f in reversed(sorted(secret_guard.scan(value), key=lambda f: f['start'])):
            value = value[:f['start']] + '[a key was here]' + value[f['end']:]
    return value


def write_batches(out, pages, question, marks, data=None, fields=('r',), allowed=(0, 1, 2), seed=1, per_batch=10):
    """pages: [{'context': {...}, 'items': {name of the item: text or dict}, 'folder': 'for-judges' if left out}].
    All ways of searching are pooled in one
    `items`, so a memory that three of them found is judged once and nobody can see who found it."""
    path = os.path.join(out, 'key.json')
    if os.path.exists(path):
        raise common.Refused('%s exists. New batches would separate the ratings from their key; use another folder' % path)
    rng, ids, folders, shown = random.Random(seed), {}, {}, {}
    order = list(range(len(pages)))
    rng.shuffle(order)
    for n, p in enumerate(order, 1):
        names, folder = sorted(pages[p]['items']), pages[p].get('folder', 'for-judges')
        rng.shuffle(names)
        items = []
        for k, name in enumerate(names, 1):
            ident, item = 'P%03d-%02d' % (n, k), pages[p]['items'][name]
            ids[ident] = [p, name]
            folders.setdefault(folder, []).append(ident)
            items.append(dict({'id': ident}, **(item if isinstance(item, dict) else {'memory': item})))
        shown.setdefault(folder, []).append(dict({'page': 'P%03d' % n}, **without_keys(pages[p]['context']),
                                                  items=without_keys(items)))
    example = '{"id": "P001-01", %s}' % ', '.join('"%s": %d' % (f, allowed[0]) for f in fields)
    for folder, its_pages in shown.items():
        for b in range(0, len(its_pages), per_batch):
            common.write_json(os.path.join(out, folder, 'batch%d.json' % (b // per_batch + 1)), its_pages[b:b + per_batch])
        with open(os.path.join(out, folder, 'INSTRUCTIONS.txt'), 'w', encoding='utf-8') as fh:
            fh.write(INSTRUCTIONS % {'question': question, 'allowed': ', '.join(map(str, allowed)), 'example': example})
    common.write_json(path, {'written': datetime.datetime.now().isoformat(timespec='seconds'), 'marks': marks,
                             'fields': list(fields), 'allowed': list(allowed), 'ids': ids, 'folders': folders, 'data': data})
    print('%d items on %d pages are in %s, in %s. The key and the pass marks are in %s.' % (
        len(ids), len(pages), out, ' and '.join(sorted(folders)), path))
    return ids


def folder_of(key, ident):
    return next((f for f, ids in key['folders'].items() if ident in ids), None)


def read_ratings(key, path):
    """{id: {field: value}} for the folder that the first id belongs to.
    A missing, repeated, unknown or strange answer is a refusal, never a silent zero."""
    out, wrong, rows = {}, [], [r if isinstance(r, dict) else {} for r in common.read_lines(path)]
    mine = next(filter(None, (folder_of(key, r.get('id')) for r in rows)), None)
    expected = key['folders'].get(mine, list(key['ids']))
    for row in rows:
        ident = row.get('id')
        if ident not in expected:
            wrong.append('unknown id %r' % (ident,))
        elif ident in out:
            wrong.append('%s twice' % ident)
        elif any(type(row.get(f)) is not int or row[f] not in key['allowed'] for f in key['fields']):
            wrong.append('%s needs %s in %s' % (ident, ' and '.join(key['fields']), key['allowed']))
        else:
            out[ident] = {f: row[f] for f in key['fields']}
    missing = [i for i in expected if i not in out]
    if wrong or missing:
        raise common.Refused('%s: %d wrong line(s): %s; %d id(s) without a good answer: %s' % (
            os.path.basename(path), len(wrong), ', '.join(wrong[:5]), len(missing), ', '.join(missing[:5])))
    return out


def read_folders(out, files):
    """(key, {folder: the ratings of each of its judges})"""
    key = common.read_json(os.path.join(out, 'key.json'))
    groups = {f: [] for f in key['folders']}
    for path in files:
        ratings = read_ratings(key, path)
        groups[folder_of(key, next(iter(ratings)))].append(ratings)
    if len({os.path.abspath(f) for f in files}) < len(files) or any(len(g) < 2 for g in groups.values()):
        raise common.Refused('two judges at least for each of: %s. One alone cannot show that the question has an answer'
                             % ', '.join(groups))
    return key, groups


def read_all(out, files):
    """(key, the ratings of every judge, the lowest agreement between two of them), for a test with one folder."""
    key, groups = read_folders(out, files)
    (judges,) = groups.values()
    columns = [[j[i][f] for i in key['ids'] for f in key['fields']] for j in judges]
    kappa = min(stats.weighted_kappa(a, b, key['allowed']) for a, b in itertools.combinations(columns, 2))
    print('Pass marks, written %s: %s' % (key['written'], key['marks']))
    print('%d judges, %d items, agreement (weighted kappa) %.2f' % (len(judges), len(key['ids']), kappa))
    return key, judges, kappa


def means(key, judges):
    """{(page, item): mean rating}. USEFUL means 1 or more: both say somewhat, or one says directly."""
    return {(p, name): sum(j[i]['r'] for j in judges) / len(judges) for i, (p, name) in key['ids'].items()}


def shuffle_within_pages(scores, rng):
    """The same ratings, dealt out again among the memories of the same moment."""
    pages = {}
    for page, name in scores:
        pages.setdefault(page, []).append(name)
    out = {}
    for page, names in pages.items():
        for name, other in zip(names, rng.sample(names, len(names))):
            out[page, name] = scores[page, other]
    return out


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['check'])
    p.add_argument('out')
    p.add_argument('ratings', nargs='+')
    a = p.parse_args(argv)
    key = common.read_json(os.path.join(a.out, 'key.json'))
    for path in a.ratings:
        print('%s: complete, %d ratings' % (path, len(read_ratings(key, path))))
    return 0


if __name__ == '__main__':
    common.run(main)
