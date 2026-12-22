# -*- coding: utf-8 -*-
"""Stands in for rclone: the remote `gdrive:` is the folder named in FAKE_DRIVE. Only what the sync uses.

FAKE_RCLONE=offline makes every call fail the way a lost connection does.
"""
import os
import shutil
import sys

args = [a for a in sys.argv[1:] if not a.startswith('--') and a != '1']
flags = set(sys.argv[1:]) - set(args)
if os.environ.get('FAKE_RCLONE') == 'offline':
    print('Failed: dial tcp: no such host', file=sys.stderr)
    sys.exit(1)


def local(path):
    return os.path.join(os.environ['FAKE_DRIVE'], *path.split(':', 1)[1].split('/')) if path.startswith('gdrive:') else path


def absent():
    print('directory not found', file=sys.stderr)
    sys.exit(3)


cmd = args[0]
if cmd == 'listremotes':
    print('gdrive:')
elif cmd == 'cat':
    if not os.path.isfile(local(args[1])):
        absent()
    with open(local(args[1]), 'rb') as fh:
        sys.stdout.buffer.write(fh.read())
elif cmd == 'lsf':
    path = local(args[1])
    if os.path.isfile(path):
        print(os.path.basename(path))
    elif os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            if os.path.isdir(os.path.join(path, name)):
                print(name + '/')
            elif '--dirs-only' not in flags:
                print(name)
    else:
        absent()
elif cmd == 'copyto':
    source, target = local(args[1]), local(args[2])
    if not os.path.isfile(source):
        absent()
    if not ('--ignore-existing' in flags and os.path.exists(target)):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
else:
    print('the stand-in does not know: %s' % cmd, file=sys.stderr)
    sys.exit(2)
