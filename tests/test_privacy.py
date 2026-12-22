# -*- coding: utf-8 -*-
"""The guards themselves: the privacy check finds what is planted, wherever it hides, and never repeats it; and the test
guard stops a test that reaches for the real world. The private things below are invented and put together here."""
import gzip
import lzma
import os
import sqlite3
import subprocess
import sys
import zlib

import harness as h

a = h.Home('vault').use()
sys.path.insert(0, os.path.join(h.REPO, 'tools'))
import build_template                                     # noqa: E402
import privacy_check                                      # noqa: E402

# In pieces, so that this file passes the check that it tests.
NAME, TERM, TOWN = 'Okapi' + 'son', 'wobble' + 'gate', 'quux' + 'ford'
LIST = os.path.join(a.base, 'my-denylist.txt')
with open(LIST, 'w', encoding='utf-8') as fh:
    fh.write('# invented\nZanzibar %s\n%s => gate\n%s ~> town\n' % (NAME, TERM, TOWN))
deny = build_template.load_denylist(LIST)
folder = os.path.join(a.base, 'project')
os.makedirs(folder)
B, S = '\\', '/'
PLANTS = {
    'a name': 'written by zanzibar  ' + NAME.upper(), 'a renamed term': 'see %s.py' % TERM, 'another': 'in %s_office' % TOWN.title(),
    'an email address': 'mail keeper' + '@' + 'gate-of-okapi.org', 'a private address': 'http://192.168' + '.7.20:80',
    'another network': 'host 10.0' + '.0.7', 'a Windows user': 'C:' + B + 'Users' + B + 'zed' + B + 'x', 'a Mac user': S + 'Users' + S + 'zed',
    'a Linux user': 'cd ' + S + 'home' + S + 'zed', 'a drive': 'open D:' + S + 'okapi' + S + 'gate.txt',
    'a key': 'sk-' + 'aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY', 'a token': 'ghp_' + 'aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY',
    'an assigned secret': 'pass' + 'word = "correct-horse-battery"', 'a phone': 'call +44 20' + ' 7946 0958',
    'a birth year': 'their daughter' + ' (2011)'}
FINE = ('plain words', 'you' + '@' + 'example.com', '127.0.0.1', 'version 10.2', S + 'home' + S + 'you' + S + 'x', 'https://example.org/a:/b',
        'a risk-and-reward-analysis', 'Fragment A:' + B + 'n%s', 'the wobble of the gate', 'release 2026-01-02')


def scan(write, name='plant'):
    """The findings for a folder that holds one planted file."""
    path = os.path.join(folder, name)
    write(path)
    _, found = privacy_check.check(folder, deny)
    os.remove(path)
    return found


def as_text(text):
    def write(path):
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('first line\n%s\n' % text)
    return write


def in_db(value, deleted=False):
    def write(path):
        c = sqlite3.connect(path)
        c.execute('PRAGMA secure_delete = OFF')
        c.execute('CREATE TABLE t (a, b)')
        c.execute('INSERT INTO t VALUES (1, ?)', (value,))
        c.commit()
        if deleted:
            c.execute('DELETE FROM t')
            c.commit()
        c.close()
    return write


for name, text in PLANTS.items():
    found = scan(as_text(text))
    h.check('found in a file: %s' % name, found and 'line 2' in found[0], found)
h.check('harmless lines pass', not scan(as_text('\n'.join(FINE))), scan(as_text('\n'.join(FINE))))
name = PLANTS['a name']
h.check('found in a file name', scan(as_text('x'), TERM + '.txt') and TERM not in ' '.join(scan(as_text('x'), TERM + '.txt')))
h.check('found across a line break', scan(as_text('by Zanzibar\n' + NAME)))
h.check('found in a value of a database', any('t.b row 1' in f for f in scan(in_db(name))))
for how, data in (('as bytes', name.encode()), ('zlib', zlib.compress(name.encode())), ('gzip', gzip.compress(name.encode())),
                  ('lzma', lzma.compress(name.encode()))):
    h.check('found in a blob, %s' % how, any('t.b row 1' in f for f in scan(in_db(data))), scan(in_db(data)))
h.check('found in a deleted row', any('bytes of the file' in f for f in scan(in_db(name, deleted=True))))
h.check('found in a compressed file', scan(lambda p: open(p, 'wb').write(gzip.compress(name.encode())) and None))
found = [f for text in PLANTS.values() for f in scan(as_text(text)) + scan(in_db(text))]
h.check('no finding repeats what it found', found and not any(
    w in ' '.join(found).lower() for w in (NAME.lower(), TERM, TOWN, 'zed', 'keeper', '192.168', 'ab3d', '7946', '2011')))

run = lambda *x: a.run([sys.executable] + list(x))        # noqa: E731
tool = os.path.join(h.REPO, 'tools', 'privacy_check.py')
h.check('no deny-list, no answer', run(tool).returncode == 2 and run(tool, '--denylist', os.path.join(a.base, 'none')).returncode == 2)
empty = os.path.join(a.base, 'empty.txt')
open(empty, 'w').close()
h.check('an empty deny-list is none', run(tool, '--denylist', empty).returncode == 2)
p = run(tool, '--denylist', LIST)
h.check('this whole repository passes with an invented list', p.returncode == 0, p.stdout[-3000:] + p.stderr)

out = os.path.join(a.base, 'claude-memory-template.db')
h.check('the template builds and passes the guard', build_template.build(out, deny) and os.path.isfile(out))
src = os.path.join(a.base, 'src')
os.makedirs(src)
with open(os.path.join(src, 'bad.py'), 'w', encoding='utf-8') as fh:
    fh.write('# thanks to %s\n' % name)
said = h.raises(build_template.GuardError, build_template.build, out, deny, src)
h.check('one name in one comment: no template at all', said and NAME.lower() not in said.lower() and not os.path.exists(out), said)

# --- the guard around these tests
stop = lambda code: subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=dict(     # noqa: E731
    a.env, SOUNDING_TEST_ROOT=os.path.join(h.ROOT, 'inner'))).stderr
os.makedirs(os.path.join(h.ROOT, 'inner'))
outside = os.path.join(a.base, 'outside')
for what, code in (('a write outside', 'open(%r, "w")' % outside), ('a database outside', 'import sqlite3; sqlite3.connect(%r)' % outside),
                   ('a folder outside', 'import os; os.mkdir(%r)' % outside),
                   ('the network', 'import socket; socket.create_connection(("example.com", 80))'),
                   ('a download', 'import urllib.request as u; u.urlopen("https://example.com")')):
    h.check('the test guard stops %s' % what, 'TEST GUARD' in stop(code) and not os.path.exists(outside))
h.check('and lets the rest pass', 'TEST GUARD' not in stop('import tempfile, os; open(os.path.join(%r, "x"), "w").close()' %
                                                          os.path.join(h.ROOT, 'inner')))
h.done()
