# -*- coding: utf-8 -*-
"""Stands in for the `claude` command. Writes down how it was called and gives a prepared answer.

FAKE_CLAUDE      what to answer: insight (default), none, error, slow, key, mixed (one of insight, none and error, by the prompt)
FAKE_CLAUDE_LOG  a folder that gets one JSON file for each call
"""
import json
import os
import sys
import time
import uuid
import zlib

if '--help' in sys.argv:
    print('Usage: claude [options]\n  --safe-mode\n  --tools <tools...>\n  --system-prompt <prompt>')
    sys.exit(0)
prompt = sys.stdin.buffer.read().decode('utf-8')
log = os.environ.get('FAKE_CLAUDE_LOG')
if log:                                                   # one file for each call: four of them run at the same time
    os.makedirs(log, exist_ok=True)
    with open(os.path.join(log, uuid.uuid4().hex + '.json'), 'w', encoding='utf-8') as fh:
        json.dump({'argv': sys.argv[1:], 'prompt': prompt}, fh)
mode = os.environ.get('FAKE_CLAUDE', 'insight')
if mode == 'mixed':
    mode = ('insight', 'none', 'error')[zlib.crc32(prompt.encode('utf-8')) % 3]
if mode == 'slow':
    time.sleep(30)
if mode == 'error':
    print('API Error: 529 overloaded')
    sys.exit(0)                                           # it does this: an error, on stdout, with exit code 0
print({'none': 'NO_CONNECTION', 'key': 'The thread is sk-' + 'aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY'}.get(
    mode, 'Both show that a pause keeps a record whole.'))
