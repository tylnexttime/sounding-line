# -*- coding: utf-8 -*-
"""common.py -- what every experiment needs: the memory's own code, the memory as it was at a moment, and JSON files.

The memory is only ever opened read-only.
"""
import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_home = os.environ.get('CLAUDETYL_HOME') or os.path.join(os.path.expanduser('~'), '.claudetyl')
_places = [p for p in (os.environ.get('SOUNDING_SRC'), os.path.join(HERE, '..', 'src'), os.path.join(_home, 'workspace'))
           if p and os.path.isfile(os.path.join(p, 'recall_core.py'))]
if not _places:
    sys.exit('The memory code (recall_core.py) was not found. Set SOUNDING_SRC to the folder that holds it.')
sys.path.insert(0, os.path.abspath(_places[0]))

import paths                                              # noqa: E402
import recall_core                                        # noqa: E402


class Refused(Exception):
    """The experiment cannot be run or read as asked. The message says why."""


def stamp(text):
    """Any date of a memory or a transcript as UTC to the second, so that two of them can be compared as text."""
    text = (text or '').strip()
    try:
        when = datetime.datetime.fromisoformat(re.sub(r'\.\d+', '', text.replace('Z', '+00:00')))
    except ValueError:
        return text.replace(' ', 'T')[:19]
    if when.tzinfo:
        when = when.astimezone(datetime.timezone.utc)
    return when.isoformat()[:19]


class Past(recall_core.Corpus):
    """The memory as it was at one moment: what was written later cannot be found.

    Without this, a note about how a problem ended would be 'recalled' while the problem was still open. The search asks
    is_unkept_dream() which memories may take a place, so that is the one gate to close. What stays: later edits of an
    old memory, and how rare a word is, come from today's store.
    """

    def __init__(self, db_path=None):
        super().__init__(db_path)
        self.born, self.until, self._last = [stamp(c) for c in self.created], '', (None, None)

    def at(self, moment):
        self.until = stamp(moment.get('ts'))
        return self

    def is_unkept_dream(self, i):
        return super().is_unkept_dream(i) or bool(self.until and self.born[i] >= self.until)

    def rows(self):
        return [i for i in range(len(self)) if not self.is_unkept_dream(i)]

    def by_meaning(self, text, encode=None):
        """One moment is searched in several ways; its vector is made once."""
        if self._last[0] != text:
            self._last = (text, super().by_meaning(text, encode))
        return self._last[1]

    def card(self, i, length=380):
        """What a judge sees of a memory: its words, without its name, kind or age, which could give it away."""
        summary, body = self.summaries[i].strip(), self.bodies[i].strip()
        text = body if body.startswith(summary[:60]) else summary + ' ' + body
        return ' '.join(text.split())[:length]


def read_lines(path):
    """A JSON object per line."""
    with open(path, encoding='utf-8-sig') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def write_lines(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.writelines(json.dumps(r, ensure_ascii=False) + '\n' for r in rows)


def read_json(path):
    with open(path, encoding='utf-8-sig') as fh:
        return json.load(fh)


def write_json(path, value):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(value, fh, ensure_ascii=False, indent=1)


def context_of(moment, judge_by):
    """What the judges may know of a moment. 'text' shows only what was searched with, and flatters every search."""
    shown = {'end_of_the_reply_before': moment.get('before', ''), 'the_moment': moment['text']}
    if judge_by == 'next':
        shown['what_happened_next'] = moment['next']
    return {k: v for k, v in shown.items() if v}


def usable(moments, judge_by):
    """The moments that can be judged this way."""
    if judge_by == 'text':
        print('WARNING: judged by the text that was searched. This flatters the search; see trap 1 in README.md.')
        return moments
    kept = [m for m in moments if len(m.get('next') or '') >= 300]
    print('%d of %d moments have 300 characters or more of what happened next.' % (len(kept), len(moments)))
    if not kept:
        raise Refused('no moment says what happened next. Add "next", or use --judge-by text and believe it less')
    return kept


def arguments(argv, doc, commands, n, moments=True, tests=()):
    """The command line that the judged experiments share."""
    p = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=commands)
    p.add_argument('ratings', nargs='*', help='for score: one file from each judge')
    p.add_argument('--out', required=True, help='a new folder for this run')
    if moments:
        p.add_argument('--moments', help='for build: the file that moments.py wrote')
        p.add_argument('--judge-by', choices=['next', 'text'], default='next')
    if tests:
        p.add_argument('--test', choices=tests, default=tests[0], help='for build (default %(default)s)')
    p.add_argument('--n', type=int, default=n, help='how many at most (default %(default)s)')
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--db', help='another memory than your own')
    a = p.parse_intermixed_args(argv)
    if moments and a.command == 'build' and not a.moments:
        p.error('build needs --moments')
    return a


def run(main):
    """Start a script: UTF-8 output, and a refusal is one line and not a traceback."""
    import memory_schema
    paths.utf8_console()
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, OSError, ValueError, memory_schema.NoMemory) as exc:
        print('%s: %s' % (type(exc).__name__, exc), file=sys.stderr)
        sys.exit(1)
