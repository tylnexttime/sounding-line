#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recall.py -- what do I already know that belongs to this moment?

    ct recall.py --situation "the moment you are in, in a sentence or two"
    ct recall.py --situation-file FILE        the same, from a UTF-8 text file
    ct recall.py --shard NAME                 the whole text of one memory, by its exact name or its id
    ct recall.py --what-do-you-hold           what is in this memory, without a question

    --k N                   how many (default 7; 0 = all)
    --fast                  by words only; does not load the model
    --include-dreams        dreams may take places too
    --include-checkpoints   also search the checkpoints that were not consolidated yet
    --verbose, --json, --db FILE

A memory you no longer hold is shown with NO LONGER HELD, since when, and what replaced it. Read-only.
"""
import argparse
import json
import sys

import memory_schema
import paths
import recall_core


def main(argv):
    paths.utf8_console()
    p = argparse.ArgumentParser(prog='ct recall.py', add_help=False, allow_abbrev=False)
    p.add_argument('-h', '--help', action='store_true')
    p.add_argument('words', nargs='*')                    # `ct recall.py the text of the moment` works too
    for name in ('--situation', '--situation-file', '--shard', '--db'):
        p.add_argument(name)
    p.add_argument('--k', type=int, default=recall_core.DEFAULT_K)
    for name in ('--what-do-you-hold', '--fast', '--include-dreams', '--include-checkpoints', '--verbose', '--json'):
        p.add_argument(name, action='store_true')
    a = p.parse_args(argv)
    if a.help:
        print(__doc__)
        return 0
    if a.situation_file:
        with open(a.situation_file, encoding='utf-8-sig') as fh:
            a.situation = fh.read()
    if a.shard:
        out, text = recall_core.fetch(a.shard, a.db), recall_core.render_shard
    elif a.what_do_you_hold:
        out = recall_core.inventory(a.db)
        text = lambda inv: '\n'.join('%-22s %s' % (k.replace('_', ' '), ', '.join('%s %d' % kv for kv in v.items())   # noqa: E731
                                                   if isinstance(v, dict) else v) for k, v in inv.items())
    else:
        out = recall_core.recall(a.situation or ' '.join(a.words), k=a.k, use_meaning=not a.fast, db_path=a.db,
                                 include_dreams=a.include_dreams, include_checkpoints=a.include_checkpoints)
        text = lambda o: recall_core.render(o, a.verbose)  # noqa: E731
    print(json.dumps(out, indent=2, ensure_ascii=False) if a.json else text(out))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (memory_schema.NoMemory, recall_core.RecallError, OSError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
