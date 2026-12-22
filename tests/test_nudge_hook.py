# -*- coding: utf-8 -*-
"""The prompt hook: silence is the default, shadow shows nothing, an error is silent, and no message is ever logged."""
import json
import os
import sys
import time

import harness as h

a = h.Home('porch').put_memory()
if not (h.PACKAGES and h.MODEL):
    h.skip('the prompt hook', 'numpy, onnxruntime, tokenizers or the model are not on this machine')
    h.check('it can at least be called without them', a.run([sys.executable, os.path.join(h.SRC, 'memory_nudge_hook.py')],
                                                            text='{}').returncode == 0)
    h.done()
a.put_model()
a.use()
EDGE = os.path.join(a.memory, 'edge')
LOG = os.path.join(EDGE, 'nudge-log.jsonl')
os.makedirs(EDGE)
run = lambda *x: a.run([sys.executable, os.path.join(h.SRC, x[0])] + list(x[1:]))                            # noqa: E731
run('claude_crystallizer.py', 'crystallize', '--file', a.write_json('s.json', {'summary': 's', 'lessons': [
    'The okapi gate has to be locked with the brass key before the evening train passes.',
    'Before the evening train passes, somebody must lock the okapi gate with the brass key.',
    'Dough needs a warm corner of the kitchen.', 'A map without a scale is only a drawing.']}))
h.check('the memories have vectors', run('embed_missing.py').returncode == 0)
ASK = 'Which key do I need to lock the okapi gate before the evening train passes?'


def hook(prompt, mode=None, raw=None, session='S1', **env):
    path = os.path.join(EDGE, 'nudge-mode.txt')
    if mode:
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(mode)
    elif os.path.exists(path):
        os.remove(path)
    start = time.time()
    p = a.run([sys.executable, os.path.join(h.SRC, 'memory_nudge_hook.py')], timeout=60, **env,
              text=raw if raw is not None else json.dumps({'prompt': prompt, 'session_id': session}))
    return p.returncode, p.stdout, p.stderr, time.time() - start


def log():
    if not os.path.exists(LOG):
        return []
    with open(LOG, encoding='utf-8') as fh:
        return [json.loads(x) for x in fh]


h.check('no mode file: off, says nothing, logs nothing', hook(ASK)[:3] == (0, '', '') and not log())
got = hook(ASK, 'shadow')
h.check('shadow: shows nothing and is quick', got[:3] == (0, '', '') and got[3] < 3, got)
for _ in range(80):
    if log():
        break
    time.sleep(0.25)
first = log()
h.check('shadow: writes down what it would have said', len(first) == 1 and first[0].get('speak') is True, first)
with open(LOG, encoding='utf-8') as fh:
    h.check('the log holds no text of the message or of a memory', 'okapi' not in fh.read())
said = {x['shard_id'] for x in first[0].get('would', [])}
hook(ASK.replace('Which', 'What'), 'on')
h.check('on: never the same memory twice in a conversation', not said & {x['shard_id'] for x in log()[-1].get('would', [])})
code, out, err, _ = hook(ASK, 'on', session='S2')
h.check('on: at most two dated lines, marked as unasked', code == 0 and out.startswith('MEMORY (unasked') and
        1 <= out.count('\n- 20') <= 2 and 'brass key' in out, out + err)
n = len(log())
for text in ('yes please', '<task-notification>something long enough to pass the test of length</task-notification>',
             '/compact and a few more words after it', '[SYSTEM NOTIFICATION] a background task has finished just now'):
    hook(text, 'on')
h.check('short messages, commands and notices are not searched', len(log()) == n)
h.check('small talk: silence', hook('Thank you so much, that is lovely, have a great evening everyone!', 'on', session='S3')[1] == '')
name = first[0]['would'][0]['shard_id']
other = a.rows('SELECT canonical_name FROM shards WHERE shard_id <> ? AND canonical_name LIKE ?', name, 'lesson-%')[0][0]
run('connect.py', 'change', name, 'changed', other, 'the lock was replaced by a latch')
hook(ASK, 'on', session='S4')
h.check('a view that ended is never offered', name not in {x['shard_id'] for x in log()[-1].get('would', [])})
got = hook(ASK, 'on', session='S5', CLAUDETYL_DB=os.path.join(a.base, 'missing.db'))
h.check('no memory: silent, with the reason in the log', got[:3] == (0, '', '') and 'error' in log()[-1], got)
h.check('broken input: silent', hook('', 'on', raw='not json')[:3] == (0, '', ''))
h.done()
