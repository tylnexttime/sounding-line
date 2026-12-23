#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sounding Line: install a persistent memory for Claude Code.

    setup.ps1 (Windows) and setup.sh (Linux, macOS) find a Python and start this; you can also run it directly:
    python install.py [options]

    --home DIR         where the memory lives (default: CLAUDETYL_HOME, or ~/.claudetyl)
    --hooks            also add the hooks to Claude Code's settings.json (ct install_hooks.py does the same later)
    --no-model         do not fetch the 91 MB language model now (ct get_model.py does it later)
    --no-packages      do not install Python packages (recall then searches by words only)
    --no-path          do not make the command `ct` known to your shell

What it does: puts an empty memory into the memory home, writes its code beside it, makes a virtual environment with four
packages, fetches the model, puts the skills where Claude Code finds them (unless the plugin brings them), and writes ~/.claude/CLAUDE.md if you have
none. It never overwrites a memory, a skill or a CLAUDE.md that is already there. Google Drive is not touched; see
ct claude_drive_sync.py setup.
"""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys

REPO = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(REPO, 'claude-memory-template.db')
sys.path.insert(0, os.path.join(REPO, 'src'))


class InstallError(Exception):
    pass


def check_python():
    if sys.version_info < (3, 9):
        raise InstallError('Python 3.9 or later is needed, this is %s' % sys.version.split()[0])
    conn = sqlite3.connect(':memory:')
    try:
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(x, tokenize = 'unicode61 remove_diacritics 2')")
        conn.execute("SELECT json_extract('{\"a\": 1}', '$.a')")
    except sqlite3.Error as exc:
        raise InstallError('the SQLite inside this Python (%s) lacks something this memory needs: %s. A Python from '
                           'python.org has it' % (sqlite3.sqlite_version, exc))
    finally:
        conn.close()


def claude_dir():
    return os.environ.get('CLAUDE_CONFIG_DIR', '').strip() or os.path.join(os.path.expanduser('~'), '.claude')


def plugin_enabled():
    """Is this also an enabled plugin of the user? Then Claude Code has the skills already, and a copy would show each twice."""
    try:
        with open(os.path.join(claude_dir(), 'settings.json'), encoding='utf-8-sig') as fh:
            plugins = json.load(fh).get('enabledPlugins')
        return any(name.split('@')[0] == 'sounding-line' and on for name, on in plugins.items())
    except (OSError, ValueError, AttributeError):          # no settings, or not in a shape we know
        return False


def install_skills():
    """Copy each folder in skills/ that has a SKILL.md, unless a skill of that name is already there."""
    if plugin_enabled():
        print('  skills: the sounding-line plugin brings them; none were copied')
        return
    source, target = os.path.join(REPO, 'skills'), os.path.join(claude_dir(), 'skills')
    for name in sorted(os.listdir(source)) if os.path.isdir(source) else []:
        if os.path.isfile(os.path.join(source, name, 'SKILL.md')):
            if os.path.exists(os.path.join(target, name)):
                print('  skill %s: you already have one of that name; it was not touched' % name)
            else:
                shutil.copytree(os.path.join(source, name), os.path.join(target, name))
                print('  skill %s: installed' % name)


def add_to_path(home):
    """Make `ct` a command. Windows: the memory home joins your user PATH. Elsewhere: a two-line ~/.local/bin/ct."""
    known = shutil.which('ct')
    if known and os.path.dirname(os.path.abspath(known)) not in (os.path.abspath(home), local_bin()):
        print('  Another program is already called ct (%s). Use the full path: %s' % (known, os.path.join(home, 'ct')))
        return
    if os.name == 'nt':
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            try:
                value, kind = winreg.QueryValueEx(key, 'Path')      # as written, with its %VARIABLES% unexpanded
            except FileNotFoundError:
                value, kind = '', winreg.REG_EXPAND_SZ
            if os.path.normcase(home) in [os.path.normcase(p.rstrip('\\')) for p in value.split(';')]:
                return
            winreg.SetValueEx(key, 'Path', 0, kind, value + (';' if value and not value.endswith(';') else '') + home)
        import ctypes
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, 'Environment', 2, 1000, None)     # tell the desktop
        print('  %s was added to your PATH; new terminals know the command ct' % home)
        return
    target = os.path.join(local_bin(), 'ct')
    os.makedirs(local_bin(), exist_ok=True)
    with open(target, 'w', encoding='utf-8') as fh:
        fh.write('#!/bin/sh\nexec "%s" "$@"\n' % os.path.join(home, 'ct'))
    os.chmod(target, 0o755)
    print('  written: %s' % target)
    if local_bin() not in os.environ.get('PATH', '').split(os.pathsep):
        print('  %s is not on your PATH. Add this line to your shell profile: export PATH="$HOME/.local/bin:$PATH"' %
              local_bin())


def local_bin():
    return os.path.join(os.path.expanduser('~'), '.local', 'bin')


def run_ct(home, *args):
    """As `ct ARGS` would: with the workspace's own Python."""
    import bootstrap
    env = dict(os.environ, CLAUDETYL_HOME=home)
    sys.stdout.flush()
    return subprocess.run([bootstrap.venv_python(home), os.path.join(home, 'workspace', 'ct_run.py')] + list(args),
                          env=env).returncode


def finish(home, a):
    """Everything around the memory: code, packages, model, skills, CLAUDE.md, the command. Also used by upgrade.py."""
    import bootstrap
    print('Code')
    bootstrap.extract(home)
    print('Claude Code')
    bootstrap.write_claude_md(home)
    install_skills()
    if not a.no_path:
        add_to_path(home)
    print('Python')                                       # after the rest: if pip fails, the memory can be used already
    bootstrap.make_venv(home, not a.no_packages)
    if a.hooks:
        run_ct(home, 'install_hooks.py')
    print('Model')
    if a.no_model or a.no_packages:
        print('  not fetched (as asked). Later: ct get_model.py')
    elif run_ct(home, 'get_model.py') == 0:
        run_ct(home, 'embed_missing.py')
    print('Check')
    return run_ct(home, 'claude_memory_init.py', 'status')


def options(description):
    p = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--home')
    for name in ('--hooks', '--no-model', '--no-packages', '--no-path'):
        p.add_argument(name, action='store_true')
    return p


def home_of(a):
    path = a.home or os.environ.get('CLAUDETYL_HOME', '').strip() or os.path.join(os.path.expanduser('~'), '.claudetyl')
    return os.path.abspath(os.path.expanduser(path))


def main(argv):
    a = options(__doc__).parse_args(argv)
    check_python()
    import bootstrap
    import memory_schema
    home, version = home_of(a), bootstrap.release(home_of(a))
    db = os.path.join(home, bootstrap.DB_NAME)
    print('Sounding Line %s, memory home %s' % (version, home))
    if os.path.exists(db):
        conn = memory_schema.connect(db, write=False)
        try:
            found = memory_schema.get_meta(conn, 'release_version')
        finally:
            conn.close()
        if found != version:
            print('\nThere is already a memory here, from %s. It was not touched.\nTo bring it to this release, first '
                  'look, then do it:\n  python "%s" --dry-run\n  python "%s"' % (
                      'release ' + found if found else 'an older release', *[os.path.join(REPO, 'upgrade.py')] * 2))
            return 3
        print('A memory of this release is already here. It stays as it is; the rest is completed around it.')
    else:
        os.makedirs(home, exist_ok=True)
        shutil.copyfile(TEMPLATE, db + '.part')           # whole or not at all
        conn = sqlite3.connect(db + '.part')
        memory_schema.set_meta(conn, 'created_at', memory_schema.now())
        conn.commit()
        conn.close()
        os.rename(db + '.part', db)
        print('An empty memory was put here.')
    code = finish(home, a)
    print("""
Done. Next:
  1. Open a new terminal and restart Claude Code.
  2. Say hello. Claude reads its memory at the start and asks who you are.
  3. If you want a checkpoint before every conversation that is shortened:
     ct install_hooks.py --dry-run   and then   ct install_hooks.py   (its reminder stays switched off until you want it)
  4. More than one machine?  ct claude_drive_sync.py setup""")
    return code


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:                               # noqa: BLE001  a sentence helps more than a traceback here
        print('\nThe installation stopped: %s: %s\nWhat was done so far stays; you can run it again.' % (
            type(exc).__name__, exc), file=sys.stderr)
        sys.exit(1)
