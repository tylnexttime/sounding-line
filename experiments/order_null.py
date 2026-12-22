# -*- coding: utf-8 -*-
"""order_null.py -- you want to add a sentence to each memory so that it is found better. Does it have to be THAT sentence?

    python order_null.py --pairs pairs.jsonl --sentences sentences.jsonl [--draws 200]

    pairs.jsonl       {"situation": "a moment, described", "memory": "the name of the memory that should be found"}
    sentences.jsonl   {"memory": "name", "sentence": "the sentence to add"}

Write the sentences without looking at the situations. A sentence written by somebody who knows the question is an
oracle: it shows what would be possible, and is not a method.

Any added text changes the ranks, so "better than before" is not enough. The sentences are compared with
  OWNERS  the same sentences, each given to another memory: does its own sentence matter?
  ORDER   each sentence with its words shuffled: does what it says matter, or only the words in it?
Measured by meaning only: the mean of 1/rank of the right memory (MRR). Nothing is written to the memory.
"""
import argparse

import common
import embed_missing
import fast_encoder
import stats

MARKS = {'p': 0.05, 'least_sentences': 5, 'few_pairs': 20}


class Test:
    def __init__(self, pairs, sentences, db=None):
        import numpy as np
        self.np, self.corpus = np, common.Past(db)
        self.encode, note = fast_encoder.get_encoder()
        if self.encode is None:
            raise common.Refused('search by meaning does not work here: ' + note)
        place = {n: i for names in (self.corpus.ids, self.corpus.names) for i, n in enumerate(names)}
        lost = sorted({x['memory'] for x in pairs + sentences} - set(place))
        if lost or len(sentences) < MARKS['least_sentences']:
            raise common.Refused('unknown memories: %s' % ', '.join(lost[:5]) if lost else
                                 '%d sentences are too few' % len(sentences))
        self.owners = [place[s['memory']] for s in sentences]
        self.sentences = [s['sentence'] for s in sentences]
        self.targets = [place[p['memory']] for p in pairs]
        self.questions = np.stack([self.encode(p['situation']) for p in pairs])
        self.before = np.array([self.corpus.by_meaning(p['situation'])[0] for p in pairs])
        self.rows = self.corpus.rows()

    def mrr(self, sentences=None):
        """Mean of 1/rank of the right memory. A tie counts as half a place lost."""
        closeness = self.before.copy()
        if sentences:
            c = self.corpus
            new = self.encode(['%s %s' % (embed_missing.index_text(c.names[i], c.summaries[i], c.bodies[i][:500]), s)
                               for i, s in zip(self.owners, sentences)])
            closeness[:, self.owners] = self.questions @ self.np.asarray(new).T
        total = 0.0
        for line, target in zip(closeness, self.targets):
            others, mine = line[[i for i in self.rows if i != target]], line[target]
            total += 1 / (1 + float((others > mine).sum()) + 0.5 * float((others == mine).sum()))
        return total / len(self.targets)

    def other_owner(self, rng):
        return self.mrr([self.sentences[j] for j in stats.derange(len(self.sentences), rng)])

    def other_order(self, rng):
        return self.mrr([' '.join(rng.sample(s.split(), len(s.split()))) for s in self.sentences])


def score(pairs, sentences, db=None, draws=200):
    test = Test(pairs, sentences, db)
    base, real = test.mrr(), test.mrr(test.sentences)
    print('Mark, fixed beforehand: better than without, and p at most %.2f against OWNERS.' % MARKS['p'])
    print('%d situations, %d sentences. MRR without them %.3f, with them %.3f.' % (len(pairs), len(sentences), base, real))
    p = {}
    for name, null in (('OWNERS', test.other_owner), ('ORDER', test.other_order)):
        p[name], top = stats.permutation_null(real, null, draws)
        print('  %-7s 95%% of %d shuffles stay below %.3f; as good as the real ones with p %.3f' % (name, draws, top, p[name]))
    verdict = 'NO HELP' if real <= base else 'ANY SENTENCE WOULD DO' if p['OWNERS'] > MARKS['p'] else 'ITS OWN SENTENCE HELPS'
    print('-> %s%s' % (verdict, '' if verdict != 'ITS OWN SENTENCE HELPS' else
                       ', and what it says matters' if p['ORDER'] <= MARKS['p'] else ', but a list of its words may do as well'))
    if len(pairs) < MARKS['few_pairs']:
        print('  %d situations are few: read this as a direction, not as a result.' % len(pairs))
    return verdict


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--pairs', required=True)
    p.add_argument('--sentences', required=True)
    p.add_argument('--draws', type=int, default=200)
    p.add_argument('--db')
    a = p.parse_args(argv)
    score(common.read_lines(a.pairs), common.read_lines(a.sentences), a.db, a.draws)
    return 0


if __name__ == '__main__':
    common.run(main)
