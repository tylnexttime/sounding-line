#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ct_run.py -- what the launchers `ct` and `ct.cmd` start: run one script of the workspace.

    ct SCRIPT.py [arguments]        `ct recall ...` works like `ct recall.py ...`
    ct                              list the scripts
    ct_run.py --hook SCRIPT.py      for Claude Code's hooks: whatever happens, the exit code is 0

The launchers only find the workspace's own Python and hand everything over, so there is one place that decides, the
same on every system, and no limit on the number of arguments.
"""
import os
import runpy
import sys


def hook(argv):
    """Exit code 2 from a hook makes Claude Code stop what the person was doing. A memory must never do that."""
    try:
        code = main(argv)
    except SystemExit as exc:
        code = exc.code
    except BaseException as exc:                           # noqa: BLE001
        code = '%s: %s' % (type(exc).__name__, exc)
    if code not in (0, None):
        print('claudetyl: the hook %s did not work: %s' % (argv[:1], code), file=sys.stderr)
    return 0


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        print('Scripts:')
        for name in sorted(os.listdir(here)):
            if name.endswith('.py') and name != 'ct_run.py':
                with open(os.path.join(here, name), encoding='utf-8') as fh:
                    head = next((x for x in fh if x.startswith('"""')), '').strip('"\n')
                if ' -- ' in head and "if __name__ == '__main__':" in open(os.path.join(here, name), encoding='utf-8').read():
                    print('  %-28s %s' % (name, head.split(' -- ', 1)[1]))
        return 0 if argv else 2
    for name in (argv[0], argv[0] + '.py'):
        script = os.path.join(here, name)
        if os.path.dirname(name) == '' and os.path.isfile(script):
            sys.argv = [script] + argv[1:]
            runpy.run_path(script, run_name='__main__')
            return 0
    print('ct: there is no script %r in %s' % (argv[0], here), file=sys.stderr)
    return 127


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(hook(sys.argv[2:]) if sys.argv[1:2] == ['--hook'] else main(sys.argv[1:]))
