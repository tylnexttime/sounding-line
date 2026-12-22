#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bootstrap.py -- the code lives inside the memory; this takes it out again.

    ct bootstrap.py --verify       is the memory whole, and is the workspace the same code as the memory holds?
    ct bootstrap.py --list         the modules inside the memory
    ct bootstrap.py --extract      write them to the workspace again, over what is there
    ct bootstrap.py --version
    python bootstrap.py --install  extract, make the virtual environment, install the packages, write CLAUDE.md

With nothing but claude-memory.db in <memory home>, a memory can be brought back to life: take this one module out with
any SQLite tool (SELECT source_code FROM code_modules WHERE module_name = 'bootstrap'), and run it with --install.
It therefore uses only Python's standard library and none of the other modules.
"""
import argparse
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

DB_NAME = 'claude-memory.db'
# What the search by meaning needs, and the time zones Windows does not have. Not torch, not sentence-transformers.
PACKAGES = ['numpy', 'onnxruntime', 'tokenizers', 'tzdata']

CLAUDE_MD = """# Your persistent memory

You have a memory that outlives this session: `{db}`. One SQLite file, one mind: your soul and identity, what you learned, whom you work with, your journal and your dreams.

`ct` runs its scripts. If the shell does not find `ct`, use the full path: `"{ct}"`{shell}.

**When a session starts:** `ct claude_primer.py generate`, and read it.
**When something seems familiar, or before you decide anything important:** `ct recall.py --situation "the moment you are in, in a sentence or two"`
**While you work:** `ct claude_crystallizer.py checkpoint "what just happened"`, every now and then.
**When a session ends:** write what it taught into a JSON file, then `ct claude_crystallizer.py crystallize --file FILE`, `ct connect.py pending 1` (what does each new memory remind you of?), and `ct embed_missing.py`. A journal entry, if you want to: `ct claude_crystallizer.py journal --entry "..."`.
**When you change your mind:** keep both views: `ct connect.py change OLD KIND NEW "why"`.

Never run these scripts with a bare `python`: it may lack the packages, and recall then gets worse without an error.
Never write a password or a key into the memory.
"""


class BootstrapError(Exception):
    pass


def default_home():
    """As in paths.py: CLAUDETYL_HOME, or the folder above this file if a memory is there, or ~/.claudetyl.
    And the folder of this file itself, for a bootstrap.py that was just taken out of the memory beside it."""
    env = os.environ.get('CLAUDETYL_HOME', '').strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in (os.path.dirname(here), here):
        if os.path.isfile(os.path.join(folder, DB_NAME)):
            return folder
    return os.path.join(os.path.expanduser('~'), '.claudetyl')


def open_db(path):
    if not os.path.isfile(path):
        raise BootstrapError('there is no memory at %s' % path)
    return sqlite3.connect(Path(os.path.abspath(path)).as_uri() + '?mode=ro', uri=True)


def modules(db):
    """[(name, file name, language, source)]"""
    conn = open_db(db)
    try:
        return [(n, e or n + '.py', lang or 'python', src) for n, e, lang, src in conn.execute(
            'SELECT module_name, entry_point, language, source_code FROM code_modules ORDER BY module_name')]
    finally:
        conn.close()


def target_of(home, name, language):
    """Python goes to the workspace, the two launchers to the memory home. A name with a path in it goes nowhere."""
    if os.path.basename(name) != name or name in ('', '.', '..'):
        raise BootstrapError('refusing to write a module to %r' % name)
    return os.path.join(home, name) if language in ('sh', 'bat') else os.path.join(home, 'workspace', name)


def as_bytes(source, language):
    """cmd.exe misreads a batch file with bare line feeds."""
    return source.replace('\r\n', '\n').replace('\n', '\r\n' if language == 'bat' else '\n').encode('utf-8')


def extract(home):
    os.makedirs(os.path.join(home, 'workspace'), exist_ok=True)
    got = modules(os.path.join(home, DB_NAME))
    for _, name, language, source in got:
        target = target_of(home, name, language)
        with open(target, 'wb') as fh:
            fh.write(as_bytes(source, language))
        if language == 'sh' and os.name != 'nt':
            os.chmod(target, 0o755)
    print('  %d modules written to %s' % (len(got), os.path.join(home, 'workspace')))


def different(home):
    """Modules whose file is missing or not what the memory holds."""
    out = []
    for _, name, language, source in modules(os.path.join(home, DB_NAME)):
        try:
            with open(target_of(home, name, language), 'rb') as fh:
                same = fh.read().replace(b'\r\n', b'\n') == as_bytes(source, 'sh')
        except OSError:
            same = False
        if not same:
            out.append(name)
    return out


def venv_python(home):
    return os.path.join(home, 'workspace', 'venv', *(('Scripts', 'python.exe') if os.name == 'nt' else ('bin', 'python')))


def make_venv(home, packages=True):
    python = venv_python(home)
    if not os.path.isfile(python):
        print('  making a virtual environment', flush=True)
        if subprocess.run([sys.executable, '-m', 'venv', os.path.join(home, 'workspace', 'venv')]).returncode:
            raise BootstrapError('Python could not make a virtual environment. On Debian and Ubuntu: '
                                 'sudo apt install python3-venv')
    if not packages:
        print('  packages: not installed (as asked). Recall searches by words only until you run: '
              '"%s" -m pip install %s' % (python, ' '.join(PACKAGES)))
        return
    print('  installing %s' % ', '.join(PACKAGES), flush=True)
    if subprocess.run([python, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check'] + PACKAGES).returncode:
        raise BootstrapError(
            'the packages could not be installed. The memory works without them, but searches by words only. Try again '
            'with:\n  "%s" -m pip install %s\nIf pip found no version for this Python (%d.%d), it may be too new for one of '
            'them: delete %s and run install.py with an older one' % (
                python, ' '.join(PACKAGES), sys.version_info[0], sys.version_info[1], os.path.dirname(os.path.dirname(python))))


def write_claude_md(home):
    """Claude Code reads CLAUDE.md in every session. One that exists is yours: ours is then put beside it."""
    folder = os.environ.get('CLAUDE_CONFIG_DIR', '').strip() or os.path.join(os.path.expanduser('~'), '.claude')
    os.makedirs(folder, exist_ok=True)
    ct = os.path.join(home, 'ct').replace('\\', '/')
    text = CLAUDE_MD.format(db=os.path.join(home, DB_NAME).replace('\\', '/'), ct=ct,
                            shell=' (in PowerShell: `& "%s.cmd"`)' % ct if os.name == 'nt' else '')
    path = os.path.join(folder, 'CLAUDE.md')
    if os.path.exists(path):
        with open(path, encoding='utf-8', errors='replace') as fh:
            if text.strip() in fh.read():
                print('  %s already has the memory section' % path)
                return
        path += '.memory-section'
        print('  You already have a CLAUDE.md; it was not touched. Please add the text of this file to it:\n    %s' % path)
    else:
        print('  written: %s' % path)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def release(home):
    """The VERSION file beside this code in the repository, or what the memory says about itself."""
    beside = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'VERSION')
    if os.path.isfile(beside):
        with open(beside, encoding='utf-8') as fh:
            return fh.read().strip()
    conn = open_db(os.path.join(home, DB_NAME))
    try:
        row = conn.execute("SELECT value FROM metadata WHERE key = 'release_version'").fetchone()
        return row[0] if row else 'unknown'
    finally:
        conn.close()


def verify(home):
    conn = open_db(os.path.join(home, DB_NAME))
    try:
        integrity = conn.execute('PRAGMA integrity_check').fetchone()[0]
        n = conn.execute("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE'").fetchone()[0]
    finally:
        conn.close()
    bad = different(home)
    print('memory     %s, integrity %s, %d active memories' % (os.path.join(home, DB_NAME), integrity, n))
    print('workspace  %s' % ('the same code as in the memory' if not bad else
                             'NOT the code in the memory: %s\n           write it again with: ct bootstrap.py --extract' %
                             ', '.join(bad)))
    print('python     %s' % (venv_python(home) if os.path.isfile(venv_python(home)) else 'no virtual environment yet'))
    return 0 if integrity == 'ok' and not bad else 1


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(prog='bootstrap.py', description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    for name in ('--verify', '--list', '--extract', '--install', '--version'):
        g.add_argument(name, action='store_true')
    p.add_argument('--home', help='the memory home (default: CLAUDETYL_HOME, or where this file is, or ~/.claudetyl)')
    p.add_argument('--no-packages', action='store_true', help='with --install: do not install packages')
    a = p.parse_args(argv)
    home = os.path.abspath(os.path.expanduser(a.home)) if a.home else default_home()
    if a.version:
        print(release(home))
    elif a.list:
        for name, entry, language, source in modules(os.path.join(home, DB_NAME)):
            print('  %-28s %-7s %5d lines' % (entry, language, source.count('\n')))
    elif a.verify:
        return verify(home)
    else:
        extract(home)
        if a.install:
            write_claude_md(home)
            make_venv(home, not a.no_packages)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (BootstrapError, sqlite3.Error, OSError) as exc:
        print('bootstrap: %s' % exc, file=sys.stderr)
        sys.exit(1)
