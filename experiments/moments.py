# -*- coding: utf-8 -*-
"""moments.py -- real moments from your own Claude Code conversations, for the other experiments.

    python moments.py --out out/messages.jsonl                    what you typed, and what happened next
    python moments.py --what recalls --out out/moments.jsonl      the moments when the assistant called recall.py

*** THE OUTPUT HOLDS YOUR PRIVATE CONVERSATIONS: what you wrote, what was answered, what was in your files. ***
*** Never commit it, post it or attach it. Share your percentages, not this file or anything made from it.   ***

It reads ~/.claude/projects/*/*.jsonl on this computer, writes one file, and sends nothing anywhere. A line is
    {"ts": when, "text": the moment, "before": the end of the reply before it, "next": what happened next}
You can also write such a file by hand; only "text" is a must.

Read the file before you use it, and delete lines that you did not type: where another program or an older version wrote
to the conversation, the transcript does not always say so.

The format of these transcripts is not a promise. If a later Claude Code changes it, this finds too little: check the
count that it prints. A 'recalls' moment has one more flaw: the assistant had really been shown what recall found, and
what it did next may lean towards that.
"""
import argparse
import glob
import json
import os
import random
import re
import shlex

import common
import memory_nudge_hook as hook
import paths

BEFORE, NEXT, EACH = 400, 3000, {'person': 700, 'wrote': 700, 'did': 260, 'saw': 260}
RECALL = re.compile(r'\brecall(\.py)?\b')
LABEL = {'person': 'THE PERSON SAID', 'wrote': 'WROTE', 'did': 'DID', 'saw': 'SAW'}


def plain(content):
    """The text of a message or of a tool's result, which is a string or a list of parts."""
    if isinstance(content, str):
        return content
    return '\n'.join(p.get('text') or '' for p in content or [] if isinstance(p, dict) and p.get('type') == 'text')


def blocks(path):
    """The main conversation of one transcript as [{kind, ts, text, tool}], without subagents, notices and summaries."""
    out = []
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue                                  # the last line of a conversation that is still running
            if not isinstance(r, dict) or r.get('type') not in ('user', 'assistant') or any(
                    r.get(k) for k in ('isSidechain', 'isMeta', 'isCompactSummary')) or str(r.get('entrypoint')).startswith('sdk'):
                continue
            content = (r.get('message') or {}).get('content')
            parts = [{'type': 'text', 'text': content}] if isinstance(content, str) else content or []
            typed = (r.get('origin') or {}).get('kind', 'human') == 'human' and r.get('promptSource') != 'system'
            words = plain(parts)
            if words.strip() and (r['type'] == 'assistant' or typed):
                out.append({'kind': 'wrote' if r['type'] == 'assistant' else 'person',
                            'ts': r.get('timestamp'), 'text': words, 'tool': None})
            for p in parts:
                if p.get('type') == 'tool_use':
                    out.append({'kind': 'did', 'ts': r.get('timestamp'), 'tool': p.get('id'), 'input': p.get('input') or {},
                                'text': json.dumps(p.get('input') or {}, ensure_ascii=False)})
                elif p.get('type') == 'tool_result':
                    out.append({'kind': 'saw', 'ts': r.get('timestamp'), 'tool': p.get('tool_use_id'),
                                'text': plain(p.get('content'))})
    return out


def situation_of(block):
    """The words given to `ct recall.py --situation "..."`, or ''."""
    command = str(block.get('input', {}).get('command') or '')
    if not RECALL.search(command) or '--situation' not in command:
        return ''
    try:
        words = shlex.split(command)
    except ValueError:                                    # an odd number of quote marks
        return ''
    return next((b if a == '--situation' else a[12:] for a, b in zip(words, words[1:] + [''])
                 if a == '--situation' or a.startswith('--situation=')), '')


def what_happened_next(rest):
    """What was said and done after the moment. What recall answered is cut out: it would judge itself."""
    out, recalls = '', {b['tool'] for b in rest if b['kind'] == 'did' and RECALL.search(str(b['input'].get('command')))}
    for b in rest:
        if (b['tool'] and b['tool'] in recalls) or b['text'].lstrip().startswith('RECALL: '):
            continue
        out += '\n[%s] %s' % (LABEL[b['kind']], ' '.join(b['text'].split())[:EACH[b['kind']]])
        if len(out) > NEXT:
            break
    return out[:NEXT].strip()


def moments_of(all_blocks, what):
    before = ''
    for n, b in enumerate(all_blocks):
        if b['kind'] == 'wrote':
            before = b['text']
        text = situation_of(b) if what == 'recalls' else hook.own_words(b['text']) if b['kind'] == 'person' else ''
        # The reminder's own rule for what is a message, so that this tests the messages it would really see.
        if len(text) >= 25 and not (what == 'messages' and hook.NOT_A_MESSAGE.search(b['text'][:400])):
            # Starting at n keeps the call itself in view, so that what it answered is known and left out.
            rest = what_happened_next(all_blocks[n + (what == 'messages'):])
            yield {'ts': b['ts'], 'text': text[:4000], 'before': before[-BEFORE:], 'next': rest}


def collect(folder, what='messages', n=0, seed=1, since=''):
    found, files = {}, sorted(glob.glob(os.path.join(glob.escape(folder), '*', '*.jsonl')))
    for path in files:
        for m in moments_of(blocks(path), what):
            if (m['ts'] or '') >= since:
                found.setdefault(m['text'], m)            # a resumed conversation repeats its beginning in a new file
    rows = sorted(found.values(), key=lambda m: (m['ts'] or '', m['text']))
    print('%d conversations, %d different moments.' % (len(files), len(rows)))
    return random.Random(seed).sample(rows, n) if 0 < n < len(rows) else rows


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--what', choices=['messages', 'recalls'], default='messages')
    p.add_argument('--out', required=True)
    p.add_argument('--projects', default=os.path.join(paths.CLAUDE_DIR, 'projects'))
    p.add_argument('--n', type=int, default=0, help='a random sample of this many; 0 = all')
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--since', default='', help='only from this date on, like 2026-10-01')
    a = p.parse_args(argv)
    rows = collect(a.projects, a.what, a.n, a.seed, a.since)
    common.write_lines(a.out, rows)
    print('%d moments written to %s\nTHIS FILE HOLDS YOUR PRIVATE CONVERSATIONS. Do not share it, or the batches made from it.' % (
        len(rows), a.out))
    return 0


if __name__ == '__main__':
    common.run(main)
