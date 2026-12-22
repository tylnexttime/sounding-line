#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""secret_guard.py -- a password or an API key must not become a memory.

    ct secret_guard.py [DATABASE]      look for keys in every text of a memory (default: yours)

Keys do not get into a memory through configuration files. They get in through honest notes: "set up the account, key
sk-...". So the check runs before the write and refuses it; a report afterwards comes too late, because by then the
row has been copied to other machines.

A refused memory is a loss too, so false alarms matter: a pattern never matches inside a word ("risk-and-..."), most
patterns also need the randomness of a real key, and well-known placeholders pass.
To let a text through once: CLAUDETYL_ALLOW_SECRETS=1.
"""
import hashlib
import math
import os
import re
import sys

# name, pattern, least entropy in bits per character, action. 'report' prints a note and lets the text pass.
PATTERNS = [
    ('anthropic oauth token', r'(?<![A-Za-z0-9])sk-ant-oat\d{2}-[A-Za-z0-9_\-]{40,}', 3.0, 'refuse'),
    ('anthropic api key', r'(?<![A-Za-z0-9])sk-ant-api\d{2}-[A-Za-z0-9_\-]{40,}', 3.0, 'refuse'),
    ('project api key', r'(?<![A-Za-z0-9])sk-(?:proj|ws|svcacct|or-v1)-[A-Za-z0-9_\-]{40,}', 3.2, 'refuse'),
    ('api key', r'(?<![A-Za-z0-9])sk-[A-Za-z0-9]{28,}', 3.2, 'refuse'),
    ('github token', r'(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{30,}', 3.2, 'refuse'),
    ('github token', r'(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{40,}', 3.2, 'refuse'),
    ('slack token', r'(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9\-]{20,}', 3.0, 'refuse'),
    ('aws access key id', r'(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}', 2.5, 'refuse'),
    ('google api key', r'(?<![A-Za-z0-9])AIza[0-9A-Za-z_\-]{35}', 3.2, 'refuse'),
    ('hugging face token', r'(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}', 3.2, 'refuse'),
    ('json web token', r'(?<![A-Za-z0-9])eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\.', 3.5, 'report'),
    # Put together from pieces, so that a scan of this file does not find itself.
    ('private key', '-' * 5 + 'BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY' + '-' * 5, 0.0, 'refuse'),
]
PLACEHOLDERS = ('sk-123456789', 'sk-xxxx', 'sk-your', 'sk-abc123', 'sk-test', 'your_key_here', 'your-api-key',
                'redacted', 'example')
_COMPILED = [(n, re.compile(p), e, a) for n, p, e, a in PATTERNS]


class SecretInWriteRefused(Exception):
    """The text holds something shaped like a credential. Nothing was written."""


def entropy(text):
    """Bits per character. Keys are above about 3.2, English words below about 3.0."""
    return -sum(n / len(text) * math.log2(n / len(text)) for n in (text.count(c) for c in set(text))) if text else 0.0


def scan(text):
    """[{name, action, start, end, shown}]. `shown` is enough to recognise the key by and not enough to use it."""
    found = []
    for name, pattern, least, action in _COMPILED:
        for m in pattern.finditer(text or ''):
            token = m.group(0)
            if any(p in token.lower() for p in PLACEHOLDERS) or entropy(token) < least:
                continue
            if any(f['start'] <= m.start() < f['end'] for f in found):
                continue                                    # already found by a more precise pattern
            found.append({'name': name, 'action': action, 'start': m.start(), 'end': m.end(),
                          'shown': '%s...%s (fingerprint %s)' % (
                              token[:6], token[-3:], hashlib.sha256(token.encode()).hexdigest()[:12])})
    return found


def assert_clean(text, context='memory'):
    """Raise SecretInWriteRefused if `text` holds a credential. Call it before the write."""
    found = scan(str(text)) if text else []
    for f in found:
        if f['action'] == 'report':
            print('  [secret_guard] note (%s): this may be a %s: %s' % (context, f['name'], f['shown']))
    refused = [f for f in found if f['action'] == 'refuse']
    if not refused:
        return
    what = '; '.join('%s %s' % (f['name'], f['shown']) for f in refused)
    if os.environ.get('CLAUDETYL_ALLOW_SECRETS') == '1':
        print('  [secret_guard] LET THROUGH by CLAUDETYL_ALLOW_SECRETS (%s): %s' % (context, what))
        return
    raise SecretInWriteRefused('REFUSED (%s): the text holds %s. Nothing was written. Keep the value in a password '
                               'manager and write down only where it is.' % (context, what))


def scan_database(conn):
    """[(table, column, rowid, finding)] over every text value of a database."""
    hits = []
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                          "AND name NOT LIKE 'search_index%'").fetchall()
    for (table,) in tables:
        cur = conn.execute('SELECT rowid, * FROM [%s]' % table)
        cols = [d[0] for d in cur.description]
        for row in cur:
            hits += [(table, c, row[0], f) for c, v in zip(cols[1:], row[1:]) if isinstance(v, str) for f in scan(v)]
    return hits


def main(argv):
    import memory_schema
    import paths
    paths.utf8_console()
    if len(argv) > 1 or argv[:1] in (['-h'], ['--help']):
        print(__doc__)
        return 2
    conn = memory_schema.connect(argv[0] if argv else paths.DB_PATH, write=False)
    try:
        hits = scan_database(conn)
    finally:
        conn.close()
    for table, column, rowid, f in hits:
        print('%s.%s row %s: %s %s' % (table, column, rowid, f['name'], f['shown']))
    print('%d credential-shaped text(s) found.' % len(hits))
    return 1 if hits else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
