# -*- coding: utf-8 -*-
"""stats.py -- the few statistics the experiments need. Standard library only, so that you can read all of it."""
import math
import random


def weighted_kappa(a, b, values=(0, 1, 2)):
    """Agreement of two judges beyond chance, quadratic weights: 1 = always, 0 = no more than chance.

    Two judges who both give everything the same mark get 0 here: they agree, but it shows nothing."""
    if len(a) != len(b) or not a:
        raise ValueError('two judges must rate the same items')
    n = len(a)
    seen = sum((x - y) ** 2 for x, y in zip(a, b)) / n
    chance = sum(a.count(x) * b.count(y) * (x - y) ** 2 for x in values for y in values) / n ** 2
    return 1 - seen / chance if chance else 0.0


def _tail(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p), through logarithms so that a large n does not overflow."""
    if k < 0 or p >= 1:
        return 0.0 if k < n else 1.0
    if k >= n or p <= 0:
        return 1.0
    logs = (math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log(1 - p)
            for i in range(k + 1))
    return min(1.0, math.fsum(math.exp(x) for x in logs))


def exact_paired(wins, losses):
    """Two-sided p of the exact sign test. Ties are left out before. On yes/no pairs this is McNemar's exact test:
    wins = pairs where only A was right, losses = pairs where only B was right."""
    n = wins + losses
    return min(1.0, 2 * _tail(min(wins, losses), n, 0.5)) if n else 1.0


def binomial_interval(k, n, level=0.95):
    """The exact (Clopper-Pearson) interval for k of n. Wide when n is small, and that is the point of it."""
    if not n:
        return 0.0, 1.0
    out = (1 - level) / 2

    def solve(holds):                                     # the p at which `holds` stops being true
        low, high = 0.0, 1.0
        for _ in range(60):
            mid = (low + high) / 2
            low, high = (mid, high) if holds(mid) else (low, mid)
        return low
    return (0.0 if k == 0 else solve(lambda p: 1 - _tail(k - 1, n, p) < out),
            1.0 if k == n else solve(lambda p: _tail(k, n, p) > out))


def paired_bootstrap(differences, level=0.95, draws=10000, seed=1):
    """(mean, low, high) of one difference per moment. Whole moments are drawn, never single memories: seven results
    for the same moment are not seven independent facts."""
    n, rng = len(differences), random.Random(seed)
    means = sorted(sum(rng.choices(differences, k=n)) / n for _ in range(draws))
    cut = int((1 - level) / 2 * draws)
    return sum(differences) / n, means[cut], means[draws - 1 - cut]


def permutation_null(real, shuffled, draws=2000, seed=1):
    """(p, 95th percentile of the null). `shuffled(rng)` gives the same statistic after the link in question was
    broken. p counts the real value as one of the draws, so it is never 0."""
    rng = random.Random(seed)
    null = sorted(shuffled(rng) for _ in range(draws))
    return (1 + sum(x >= real - 1e-12 for x in null)) / (draws + 1), null[min(draws - 1, int(0.95 * draws))]


def auc(ones, others):
    """How often one of `ones` scores above one of `others`: 0.5 = no difference, 1 = always."""
    return sum((a > b) + 0.5 * (a == b) for a in ones for b in others) / (len(ones) * len(others))


def derange(n, rng, forbidden=lambda i, j: False, tries=20000):
    """A shuffle in which nobody keeps their own, and no forbidden pair occurs."""
    order = list(range(n))
    for _ in range(tries):
        rng.shuffle(order)
        if not any(i == j or forbidden(i, j) for i, j in enumerate(order)):
            return list(order)
    raise ValueError('no shuffle gives everybody somebody else\'s; there are too few, or they share too much')
