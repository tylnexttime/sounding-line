#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""paths.py -- where everything lives. Every other module takes its paths from here.

The memory home is the first of:
  1. CLAUDETYL_HOME, if it is set
  2. the folder above this file, if it holds claude-memory.db (an installed workspace knows its own home,
     so a hook or a scheduled task that starts with an almost empty environment still finds the right memory)
  3. ~/.claudetyl

    ct paths.py            print what was resolved
"""
import os
import socket
import sys

DB_NAME = 'claude-memory.db'


def _absolute(path):
    return os.path.abspath(os.path.expanduser(path.strip()))


def _resolve_home():
    env = os.environ.get('CLAUDETYL_HOME')
    if env and env.strip():
        return _absolute(env)
    above = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.isfile(os.path.join(above, DB_NAME)):
        return above
    return os.path.join(os.path.expanduser('~'), '.claudetyl')


CLAUDETYL_HOME = _resolve_home()
DB_PATH = _absolute(os.environ['CLAUDETYL_DB']) if os.environ.get('CLAUDETYL_DB', '').strip() \
    else os.path.join(CLAUDETYL_HOME, DB_NAME)
WORKSPACE_DIR = os.path.join(CLAUDETYL_HOME, 'workspace')
MODEL_DIR = os.path.join(CLAUDETYL_HOME, 'models', 'all-MiniLM-L6-v2')
EDGE_DIR = os.path.join(CLAUDETYL_HOME, 'edge')              # small state files: hook mode and log, dream review
SYNC_STATE_PATH = os.path.join(CLAUDETYL_HOME, 'claude-sync-state.json')
SYNC_BASE_PATH = os.path.join(CLAUDETYL_HOME, 'claude-sync-base.json')         # what Drive held at the last sync
SYNC_STAGING = os.path.join(CLAUDETYL_HOME, '.sync-staging')
BACKUP_DIR = os.path.join(CLAUDETYL_HOME, 'backups')
DREAM_CUES_PATH = os.path.join(CLAUDETYL_HOME, 'dream-cues.txt')
DREAM_WORLD_PATH = os.path.join(EDGE_DIR, 'dream-world.txt')

# Claude Code's own folder: settings.json, CLAUDE.md, skills/.
CLAUDE_DIR = _absolute(os.environ['CLAUDE_CONFIG_DIR']) if os.environ.get('CLAUDE_CONFIG_DIR', '').strip() \
    else os.path.join(os.path.expanduser('~'), '.claude')

# Google Drive, through rclone. Nothing syncs until you run claude_drive_sync.py yourself.
RCLONE_REMOTE = os.environ.get('CLAUDETYL_RCLONE_REMOTE', '').strip() or 'gdrive'
DRIVE_ROOT = os.environ.get('CLAUDETYL_DRIVE_ROOT', '').strip().strip('/') or 'ClaudeTyl/Memory'


def bench_id():
    """This machine's name. Scores, memos and merge notes are kept per machine under it.

    CLAUDETYL_BENCH overrides the host name: set it if your host name changes from network to network.
    """
    name = os.environ.get('CLAUDETYL_BENCH', '').strip() or socket.gethostname().strip()
    if not name:
        raise RuntimeError('This machine has no host name. Set CLAUDETYL_BENCH to a name of your choice.')
    return name


def resolve_voice():
    """Who signs a journal entry: CLAUDE_VOICE if set, otherwise this machine's name."""
    return (os.environ.get('CLAUDE_VOICE', '').strip() or bench_id()).lower()


def utf8_console():
    """Print UTF-8 everywhere. A Windows code page or LANG=C would otherwise crash on the first accent."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')


if __name__ == '__main__':
    utf8_console()
    print('memory home   %s' % CLAUDETYL_HOME)
    print('database      %s%s' % (DB_PATH, '' if os.path.isfile(DB_PATH) else '   (does not exist yet)'))
    print('workspace     %s' % WORKSPACE_DIR)
    print('model         %s%s' % (MODEL_DIR, '' if os.path.isdir(MODEL_DIR) else '   (not fetched yet)'))
    print('Claude Code   %s' % CLAUDE_DIR)
    print('Drive folder  %s:%s' % (RCLONE_REMOTE, DRIVE_ROOT))
    print('this machine  %s' % bench_id())
