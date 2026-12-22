#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run every test:   python tests/run_all.py [part of a name ...]

No network, no call to a language model, and never your real memory: see tests/guard. A test counts by its exit code.
With numpy, onnxruntime, tokenizers and the model on this machine everything runs; without them some checks are skipped,
and the last lines say which.
"""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def main(names):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    files = [f for f in sorted(os.listdir(HERE)) if re.fullmatch(r'test_\w+\.py', f)
             and (not names or any(n in f for n in names))]
    failed, skipped, total, start = [], [], [0, 0, 0], time.time()
    for name in files:
        try:
            p = subprocess.run([sys.executable, os.path.join(HERE, name)], capture_output=True, text=True, encoding='utf-8',
                               errors='replace', timeout=900, stdin=subprocess.DEVNULL)
            text, code = p.stdout + p.stderr, p.returncode
        except subprocess.TimeoutExpired:
            text, code = 'no end within 15 minutes', 'timeout'
        m = re.search(r'RESULT (\d+) passed, (\d+) failed, (\d+) skipped, (\d+) s', text)
        for i in range(3):
            total[i] += int(m.group(i + 1)) if m else 0
        print('%-6s %-32s %s' % ('ok' if code == 0 else 'FAILED', name, m.group(0)[7:] if m else 'no result line'))
        skipped += re.findall(r'\[SKIP\] .*', text)
        if code != 0:
            failed.append(name)
            print('\n'.join('       ' + x for x in text.splitlines() if 'PASS' not in x)[-6000:])
    for line in skipped:
        print(line)
    print('\n%d files, %d checks passed, %d failed, %d skipped, %.0f s%s' % (
        len(files), *total, time.time() - start, '   FAILED: ' + ', '.join(failed) if failed else ''))
    return 1 if failed or not files else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
