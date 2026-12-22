#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sounding Line: bring a memory made by an older release (v3.1, claudetyl) to this one.

    python upgrade.py --dry-run        do everything on a copy, compare, report, change nothing
    python upgrade.py                  the same, then replace the memory; the old one stays as a backup beside it
    python upgrade.py [--home DIR] [--hooks] [--no-model] [--no-packages] [--no-path]      as in install.py

Every row of the old memory is compared with the new one; if a single one is missing or different, nothing is changed.
The old code files that this release no longer has are moved to workspace/old-code.
Close Claude Code first. On several machines: pull and push with the old release everywhere first, then upgrade every machine before the next sync.
"""
import os
import sys

import install


def move_old_code(home):
    """Old modules would still be importable beside the new ones."""
    import bootstrap
    import memory_upgrade
    workspace = os.path.join(home, 'workspace')
    now = {name for _, name, _, _ in bootstrap.modules(os.path.join(home, bootstrap.DB_NAME))}
    for name in memory_upgrade.OLD_CODE:
        path = os.path.join(workspace, name + '.py')
        if name + '.py' not in now and os.path.isfile(path):
            os.makedirs(os.path.join(workspace, 'old-code'), exist_ok=True)
            os.replace(path, os.path.join(workspace, 'old-code', name + '.py'))


def main(argv):
    p = install.options(__doc__)
    p.add_argument('--dry-run', action='store_true')
    a = p.parse_args(argv)
    install.check_python()
    import bootstrap
    import memory_upgrade
    home = install.home_of(a)
    print('Sounding Line %s, memory home %s' % (bootstrap.release(home), home))
    done = memory_upgrade.upgrade_file(os.path.join(home, bootstrap.DB_NAME), code_from=install.TEMPLATE, dry_run=a.dry_run)
    if a.dry_run or not done:
        return 0
    move_old_code(home)
    code = install.finish(home, a)
    print('\nDone. Restart Claude Code. If anything is wrong, close it and put the backup back:\n  %s' % done)
    return code


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:                               # noqa: BLE001
        print('\nThe upgrade stopped: %s: %s' % (type(exc).__name__, exc), file=sys.stderr)
        sys.exit(1)
