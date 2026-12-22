#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_template.py -- for maintainers: make claude-memory-template.db from src/.

    python tools/build_template.py --denylist FILE [--output FILE]

The template is an empty memory at the current schema that carries the code of this release. Run it after every change in
src/; tests/test_template.py fails while the two differ.

THE PRIVACY GUARD. Every build ends with a scan of the whole output: every table, every column, every blob both as it is
and decompressed, and the raw bytes of the file. The deny-list holds the names, places and accounts that must never be
published. It is yours, private, and lives outside this repository. One hit deletes the output, and the report says
where, never what. No deny-list, no build: a guard with no list is not a guard.

The deny-list is a text file, one term per line; # starts a comment. `term => other` and `term ~> other` also deny `term`.
"""
import argparse
import ast
import lzma
import os
import re
import sqlite3
import sys
import zlib
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'src')
sys.path.insert(0, SRC)

import claude_memory_init                                 # noqa: E402
import memory_schema                                      # noqa: E402
from provenance import hash_values                        # noqa: E402

OUTPUT = os.path.join(REPO, 'claude-memory-template.db')
LANGUAGE = {'.py': 'python', '.cmd': 'bat', '': 'sh'}

EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})')
FINE_DOMAINS = ('example.com', 'example.org', 'example.net')          # reserved for documentation
FINE_ADDRESSES = ('git@github.com',)
PHONE = re.compile(r'(?<![0-9A-Za-z.])\+[1-9]\d{0,2}[ -]?(?:\(?\d{1,4}\)?[ -]?){2,4}\d{2,4}(?![0-9A-Za-z])'
                   r'|(?<![0-9A-Za-z])0[2-478]\d{2}[ -]\d{3}[ -]\d{3}(?![0-9A-Za-z])')
FAMILY = 'son|sons|daughter|daughters|partner|wife|husband|spouse|mother|father|mum|mom|dad|brother|sister|child|children|kid|kids'
BIRTH_YEAR = re.compile(r'\b(?:%s)\b[^A-Za-z0-9\n]{0,4}(?:(?:b\.|born)\s*)?(?:19|20)\d{2}(?![\d-])|\((?:b\.|born)\s*(?:19|20)\d{2}\)'
                        % FAMILY, re.I)
MOST = 64 * 1024 * 1024                                   # do not unpack more than this from one blob


class GuardError(Exception):
    pass


def load_denylist(*files):
    """One regular expression over every term of every file, whole words, any case."""
    terms = []
    for path in files:
        if not path or not os.path.isfile(path):
            raise GuardError('there is no deny-list at %s; refusing to go on without one' % path)
        with open(path, encoding='utf-8-sig') as fh:
            for line in (x.strip() for x in fh):
                if line and not line.startswith('#'):
                    terms.append(re.split(r'\s(?:=>|~>)\s', line)[0].strip())
    if not terms:
        raise GuardError('the deny-list is empty; refusing to go on')
    each = [r'\s+'.join(re.escape(w) for w in t.split()) for t in sorted(set(terms), key=len, reverse=True)]
    return re.compile(r'(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])' % '|'.join(each), re.I)


def kinds(text, deny):
    """What sort of private thing is in this text. Never the text itself."""
    out = ['deny-list'] if deny.search(text) else []
    if any(m.group(1).lower() not in FINE_DOMAINS and m.group(0).lower() not in FINE_ADDRESSES
           for m in EMAIL.finditer(text)):
        out.append('email address')
    if PHONE.search(text):
        out.append('phone number')
    if BIRTH_YEAR.search(text):
        out.append('birth year')
    return out


def unpacked(blob):
    """Every text the blob might be hiding: as it is, and through each decompressor that accepts it."""
    yield 'raw', blob.decode('latin-1')
    for name, bits in (('zlib', 15), ('deflate', -15), ('gzip', 31)):
        try:
            data = zlib.decompressobj(bits).decompress(blob, MOST)
        except zlib.error:
            continue
        if data:
            yield name, data.decode('utf-8', errors='replace')
    try:
        yield 'lzma', lzma.LZMADecompressor().decompress(blob, MOST).decode('utf-8', errors='replace')
    except (lzma.LZMAError, EOFError):
        pass


def is_sqlite(path):
    with open(path, 'rb') as fh:
        return fh.read(16) == b'SQLite format 3\x00'


def scan_database(path, look):
    """['table.column row N: kind'] for every value. look(text) -> [kind]."""
    found = []
    conn = sqlite3.connect(Path(os.path.abspath(path)).as_uri() + '?mode=ro', uri=True)
    try:
        for name, sql in conn.execute('SELECT name, sql FROM sqlite_master').fetchall():
            found += ['schema of %s: %s' % (name, k) for k in look('%s\n%s' % (name, sql or ''))]
        for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            cur = conn.execute('SELECT * FROM [%s]' % table)
            cols = [d[0] for d in cur.description]
            for n, row in enumerate(cur, 1):
                for col, value in zip(cols, row):
                    texts = [('', value)] if isinstance(value, str) else unpacked(value) if isinstance(value, bytes) else ()
                    found += ['%s.%s row %d%s: %s' % (table, col, n, ' (%s)' % how if how else '', k)
                              for how, text in texts for k in look(text)]
    finally:
        conn.close()
    return found


def scan_bytes(path, look):
    """The file as bytes: SQLite keeps deleted text in free pages, where no query finds it."""
    with open(path, 'rb') as fh:
        return ['somewhere in the bytes of the file: %s' % k for k in look(fh.read().decode('latin-1'))]


def modules(src=SRC):
    """[(module name, file name, language, source with \\n line ends)]"""
    out = []
    for name in sorted(os.listdir(src)):
        stem, ext = os.path.splitext(name)
        if ext in LANGUAGE and os.path.isfile(os.path.join(src, name)):
            with open(os.path.join(src, name), encoding='utf-8') as fh:
                text = fh.read()
            if ext == '.py':
                ast.parse(text)
            out.append((stem if ext != '.cmd' else stem + '_cmd', name, LANGUAGE[ext], text))
    return out


def describe(text):
    head = next((x for x in text.splitlines() if x.startswith('"""') or re.match(r'(#|rem) ct - ', x)), '')
    return re.split(r' --? ', head.strip('"'), maxsplit=1)[-1] or '(no description)'


def build(output, deny, src=SRC, stamp=None):
    with open(os.path.join(REPO, 'VERSION'), encoding='utf-8') as fh:
        version = fh.read().strip()
    stamp, part = stamp or memory_schema.now(), output + '.building'
    for path in (output, part):
        if os.path.exists(path):
            os.remove(path)
    try:
        claude_memory_init.create_memory(part, stamp)
        conn = sqlite3.connect(part)
        try:
            conn.executemany('INSERT INTO metadata (key, value, updated_at) VALUES (?,?,?)', [
                ('release_version', version, stamp), ('template_created', stamp, stamp)])
            conn.executemany(
                "INSERT INTO code_modules (module_name, description, source_code, version, language, entry_point, "
                "created_at, updated_at, content_hash, modified_by) VALUES (?,?,?,?,?,?,?,?,?,'template')",
                [(m, describe(text), text, version, lang, name, stamp, stamp, hash_values((text,)))
                 for m, name, lang, text in modules(src)])
            for key, value in conn.execute('SELECT key, value FROM metadata').fetchall():
                conn.execute("UPDATE metadata SET content_hash = ?, modified_by = 'template' WHERE key = ?",
                             (hash_values((value,)), key))
            conn.commit()
            bad = memory_schema.problems(conn)
            conn.execute('VACUUM INTO ?', (output,))      # a clean file: no free pages with leftovers
        finally:
            conn.close()
        look = lambda text: kinds(text, deny)              # noqa: E731
        bad += scan_database(output, look) + scan_bytes(output, look)
        if bad:
            os.remove(output)
            raise GuardError('the template was not made (%d problems):\n  %s' % (len(bad), '\n  '.join(bad[:40])))
    finally:
        if os.path.exists(part):
            os.remove(part)
    return version


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--denylist', action='append', required=True, metavar='FILE')
    p.add_argument('--output', default=OUTPUT)
    a = p.parse_args(argv)
    try:
        version = build(os.path.abspath(a.output), load_denylist(*a.denylist))
    except GuardError as exc:
        print('build_template: %s' % exc, file=sys.stderr)
        return 1
    print('%s: release %s, %d modules, %.0f KB, guard passed' % (
        a.output, version, len(modules()), os.path.getsize(a.output) / 1024))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
