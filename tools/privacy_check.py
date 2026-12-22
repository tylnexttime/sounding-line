#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""privacy_check.py -- for maintainers: is there anything private in this repository?

    python tools/privacy_check.py --denylist FILE [--denylist FILE ...] [FOLDER]

Run it before every push. It reads every file of the folder (this repository by default; .git excepted), and inside
every SQLite file every value, compressed or not. It refuses: the terms of your deny-list, email addresses, phone
numbers, birth years, addresses of private networks, folders of a user, paths with a drive letter, and anything shaped
like a key or a token.

It says where and what kind, never the text itself, so its output can be shown to anyone. Exit code 0 = nothing found.
"""
import argparse
import os
import re
import sys

import build_template as guard                             # the same guard the template build uses

import secret_guard                                        # noqa: E402  from src/, which build_template put on the path

PRIVATE_NETWORK = re.compile(r'(?<![\d.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}'
                             r'|169\.254(?:\.\d{1,3}){2}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])(?:\.\d{1,3}){2})(?![\d.]*\d)')
USER_FOLDER = re.compile(r'(?:[\\/]Users|(?<![\w.~$])/home)[\\/]+(?P<name>[A-Za-z0-9][\w.-]*)', re.I)
DRIVE_PATH = re.compile(r'(?<![A-Za-z0-9%])[A-Za-z]:[\\/](?![\\/])[\w.$~-]{2,}')
ASSIGNED_SECRET = re.compile(r'(?:password|passwd|secret|token|api[_-]?key)["\']?\s*[:=]\s*["\'][^"\'\s]{12,}["\']', re.I)
PLACEHOLDER_NAMES = ('you', 'your-name', 'name', 'username')
SKIP = ('.git', '__pycache__')


def look_with(deny):
    def look(text):
        found = guard.kinds(text, deny)
        if PRIVATE_NETWORK.search(text):
            found.append('address of a private network')
        if any(m.group('name').lower() not in PLACEHOLDER_NAMES for m in USER_FOLDER.finditer(text)):
            found.append('folder of a user')
        if DRIVE_PATH.search(text):
            found.append('path with a drive letter')
        if ASSIGNED_SECRET.search(text):
            found.append('something assigned to a password or key')
        return found + ['shaped like a credential (%s)' % f['name'] for f in secret_guard.scan(text)]
    return look


def check(folder, deny):
    """(number of files read, ['file: where: kind'])"""
    look, found, count = look_with(deny), [], 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for name in sorted(files):
            path = os.path.join(root, name)
            shown = os.path.relpath(path, folder).replace(os.sep, '/')
            count += 1
            hits = ['file name: %s' % k for k in look('/' + shown)]
            if hits:
                shown = '(file %d of the walk)' % count    # the name itself is what must not be shown
            if guard.is_sqlite(path):
                hits += guard.scan_database(path, look) + guard.scan_bytes(path, look)
            else:
                with open(path, 'rb') as fh:
                    data = fh.read()
                try:
                    lines = data.decode('utf-8').splitlines()
                    hits += ['line %d: %s' % (n, k) for n, line in enumerate(lines, 1) for k in look(line)]
                    # A term can be broken over two lines.
                    hits += ['over a line break: %s' % k for k in guard.kinds(' '.join(lines), deny) if k == 'deny-list'
                             and not any(h.endswith(k) for h in hits)]
                except UnicodeDecodeError:
                    hits += ['%s: %s' % (how, k) for how, text in guard.unpacked(data) for k in look(text)]
            found += ['%s: %s' % (shown, h) for h in hits]
    return count, found


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--denylist', action='append', required=True, metavar='FILE')
    p.add_argument('folder', nargs='?', default=guard.REPO)
    a = p.parse_args(argv)
    try:
        count, found = check(os.path.abspath(a.folder), guard.load_denylist(*a.denylist))
    except guard.GuardError as exc:
        print('privacy_check: %s' % exc, file=sys.stderr)
        return 2
    print('\n'.join(found))
    print('%d files read, %d finding(s).' % (count, len(found)))
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
