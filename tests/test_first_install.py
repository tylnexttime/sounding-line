# -*- coding: utf-8 -*-
"""From nothing to a working memory, the way a stranger would do it: the real installer, then only `ct` commands.
Offline: the packages and the model are lent by this machine. Without them the parts that need them are skipped."""
import json
import os
import pathlib
import shutil
import sys

import harness as h

a = h.Home('workshop')
os.makedirs(os.path.join(a.base, 'empty'), exist_ok=True)
p = a.install('--no-model')
h.check('the installer finishes', p.returncode == 0, p.stdout[-1500:] + p.stderr[-1500:])
h.check('it puts everything in its place', all(os.path.isfile(os.path.join(a.memory, *f)) for f in (
    ('claude-memory.db',), ('ct',), ('ct.cmd',), ('workspace', 'recall.py'), ('workspace', 'ct_run.py'))))
with open(os.path.join(a.claude, 'CLAUDE.md'), encoding='utf-8') as fh:
    text = fh.read()
h.check('CLAUDE.md names the memory and the launcher', a.db.replace('\\', '/') in text and '/ct"' in text)
h.check('Drive was not touched', not os.path.exists(os.path.join(a.memory, 'claude-sync-state.json')))
h.check('nothing was written to settings.json', not os.path.exists(os.path.join(a.claude, 'settings.json')))

p = a.ct('bootstrap.py', '--version')
with open(os.path.join(h.REPO, 'VERSION'), encoding='utf-8') as fh:
    h.check('bootstrap.py --version', p.stdout.strip() == fh.read().strip(), p.stdout + p.stderr)
h.check('bootstrap.py --verify: the workspace is the code in the memory', a.ct('bootstrap.py', '--verify').returncode == 0)
p = a.ct('claude_memory_init.py', 'status')
h.check('status is healthy', p.returncode == 0 and 'health        ok' in p.stdout, p.stdout + p.stderr)
h.check('every documented script prints its help', all('ct ' in a.ct(s).stdout for s in (
    'recall.py --help'.split()[0], 'connect.py', 'dream_review.py', 'claude_crm.py', 'claude_memo.py',
    'claude_preference_engine.py', 'claude_crystallizer.py', 'claude_drive_sync.py', 'claude_dreamer.py')[1:]))

# A first day
session = a.write_json('session.json', {
    'summary': 'We repaired the okapi gate and wrote down how it works.',
    'lessons': ['The okapi gate opens to the left, so stand on the right when it swings.',
                'Café tables wobble because the floor is older than the tables.'],
    'decisions': [{'summary': 'Paint the okapi gate green', 'reasoning': 'Green calms the animals.',
                   'alternatives': ['red', 'no paint']}],
    'partner_insights': ['likes short answers before lunch'], 'texture': 'slow, then suddenly easy',
    'held_open': 'Who built the gate? We did not find out.', 'mood_valence': 0.4})
p = a.ct('claude_crystallizer.py', 'crystallize', '--file', session)
h.check('crystallize', p.returncode == 0 and 'Shards created: 5' in p.stdout, p.stdout + p.stderr)
h.check('checkpoint', a.ct('claude_crystallizer.py', 'checkpoint', 'Measured the hinge: 42 mm', '--facts', 'steel', 'M8'
                           ).returncode == 0)
h.check('journal', a.ct('claude_crystallizer.py', 'journal', '--entry', 'Today I learned to wait for the gate.', '--valence',
                        '0.5', '--tags', 'patience,gates').returncode == 0)
h.check('contact, preference, memo', all(x.returncode == 0 for x in (
    a.ct('claude_crm.py', 'add', 'Mirabel Quince', '--summary', 'keeper of the gate'),
    a.ct('claude_crm.py', 'primary', 'Mirabel Quince'),
    a.ct('claude_preference_engine.py', 'record', 'Quiet mornings', 'practice', '0.9', 'I think better'),
    a.ct('claude_memo.py', 'send', 'Oil the gate', 'The left hinge squeaks.'))))
p = a.ct('recall.py', '--fast', '--situation', 'which side should I stand on when the okapi gate swings?')
h.check('recall by words finds it', '1. [LESSON] lesson-the-okapi-gate-opens' in p.stdout, p.stdout + p.stderr)
h.check('recall understands accents', 'lesson-caf' in a.ct('recall.py', '--fast', '--situation', 'the café floor').stdout)

p = a.ct('claude_primer.py', 'generate')
h.check('the primer has the day in it', p.returncode == 0 and all(x in p.stdout for x in (
    'Your Soul', 'We repaired the okapi gate', 'Mirabel Quince', 'Quiet mornings'.lower(), 'Paint the okapi gate green',
    'Who built the gate?', 'Checkpoints Waiting (1)')), p.stdout[-3000:] + p.stderr)

if h.PACKAGES and h.MODEL:
    p = a.ct('recall.py', '--situation', 'the okapi gate')
    h.check('without the model recall says it searched by words only', 'BY WORDS ONLY' in p.stdout and
            'ct get_model.py' in p.stdout, p.stdout)
    p = a.ct('embed_missing.py')
    h.check('without the model embedding fails loudly', p.returncode == 1 and 'ct get_model.py' in p.stderr, p.stdout + p.stderr)
    p = a.ct('get_model.py', '--from', h.MODEL)
    h.check('get_model stores the model', p.returncode == 0 and a.ct('get_model.py', '--check').returncode == 0,
            p.stdout + p.stderr)
    p = a.ct('recall.py', '--k', '1', '--situation', 'the floor is so old that things on it are not steady')
    h.check('a memory without a vector is found by meaning too', 'tables-wobble' in p.stdout and 'by meaning: ok' in p.stdout,
            p.stdout + p.stderr)
    h.check('and nothing was stored by asking', a.rows('SELECT COUNT(*) FROM embeddings') == [(0,)])
    p = a.ct('embed_missing.py')
    h.check('every memory gets its vector', p.returncode == 0 and a.rows(
        "SELECT COUNT(*) FROM shards s LEFT JOIN embeddings e USING (shard_id) WHERE s.status = 'ACTIVE' AND "
        'e.shard_id IS NULL') == [(0,)], p.stdout + p.stderr)
    p = a.ct('recall.py', '--json', '--situation', 'where must a visitor wait so that the moving door cannot hit them?')
    got = json.loads(p.stdout)['selected'] if p.returncode == 0 else []
    h.check('recall finds it by meaning, in other words', [g['name'] for g in got[:3] if 'okapi-gate-opens' in g['name']],
            [(g['name'], g['meaning_rank'], g['word_rank']) for g in got])
else:
    h.skip('search by meaning on a fresh install', 'numpy, onnxruntime, tokenizers or the model are not on this machine')

p = a.ct('consolidate.py')
h.check('checkpoints become a memory', p.returncode == 0 and '42 mm' in a.ct(
    'recall.py', '--fast', '--situation', 'how thick is the hinge, 42 mm?').stdout, p.stdout + p.stderr)
h.check('and none is waiting any more', '0 checkpoint(s) waiting' in a.ct('claude_crystallizer.py', 'checkpoints').stdout)

# Running it again, and an existing memory
before = a.rows('SELECT COUNT(*) FROM shards')
p = a.install('--no-model')
h.check('installing again completes and changes no memory', p.returncode == 0 and a.rows('SELECT COUNT(*) FROM shards') == before
        and 'stays as it is' in p.stdout, p.stdout + p.stderr)
b = h.Home('old-timer')
os.makedirs(b.memory)
old = b'SQLite format 3\x00 not really'
import sqlite3                                            # noqa: E402

c = sqlite3.connect(b.db)
c.executescript("CREATE TABLE metadata (key TEXT, value TEXT); INSERT INTO metadata VALUES ('schema_version', '2.0');")
c.close()
with open(b.db, 'rb') as fh:
    old = fh.read()
p = b.install('--no-model')
with open(b.db, 'rb') as fh:
    h.check('an older memory is not touched, and upgrade.py is named', p.returncode == 3 and fh.read() == old and
            'upgrade.py' in p.stdout and os.listdir(b.memory) == ['claude-memory.db'], p.stdout + p.stderr)

# The setup scripts themselves
shells = []
if os.name == 'nt':
    shells += [(x, [x, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(h.REPO, 'setup.ps1'), '-NoPackages',
                    '-NoModel', '-NoPath', '-ClaudeTylHome']) for x in ('powershell', 'pwsh') if shutil.which(x)]
sh = shutil.which('sh') or os.path.join(os.environ.get('PROGRAMFILES', ''), 'Git', 'bin', 'sh.exe')
if os.path.exists(sh):
    shells.append(('sh', [sh, os.path.join(h.REPO, 'setup.sh').replace('\\', '/'), '--no-packages', '--no-model', '--no-path',
                          '--home']))
for name, cmd in shells:
    e = h.Home('by ' + name, folder='mind of ' + name)
    p = e.run(cmd + [e.memory])
    h.check('setup through %s' % name, p.returncode == 0 and e.ct('claude_memory_init.py', 'status').returncode == 0 and
            p.stdout.index('Sounding Line') < p.stdout.index('health') < p.stdout.index('Done.'), p.stdout + p.stderr)

# The packages: pip is really called, but finds only empty packages of the right names, made here
import zipfile                                            # noqa: E402

import bootstrap                                          # noqa: E402

g = h.Home('parcels')
wheels = os.path.join(g.base, 'wheels')
os.makedirs(wheels)
g.env.update(PIP_NO_INDEX='1', PIP_FIND_LINKS=pathlib.Path(wheels).as_uri(), PIP_NO_CACHE_DIR='1', PIP_CONFIG_FILE=os.devnull)
go = lambda: g.run([sys.executable, os.path.join(h.REPO, 'install.py'), '--no-path', '--no-model'])          # noqa: E731
p = go()
h.check('packages that cannot be installed: it says so, and how to go on', p.returncode == 1 and '-m pip install' in p.stderr and
        os.path.isfile(g.db), p.stdout + p.stderr)
h.check('and the memory can be used already', os.path.isfile(os.path.join(g.claude, 'CLAUDE.md')) and
        g.ct('claude_crystallizer.py', 'crystallize', '--summary', 'a day without packages').returncode == 0 and
        g.ct('claude_primer.py', 'generate').returncode == 0)
for name in bootstrap.PACKAGES:
    info = '%s-0.0.1.dist-info/' % name
    with zipfile.ZipFile(os.path.join(wheels, '%s-0.0.1-py3-none-any.whl' % name), 'w') as z:
        z.writestr('%s_stand_in.py' % name, '')
        z.writestr(info + 'METADATA', 'Metadata-Version: 2.1\nName: %s\nVersion: 0.0.1\n' % name)
        z.writestr(info + 'WHEEL', 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr(info + 'RECORD', '')
p = go()
got = g.run([bootstrap.venv_python(g.memory), '-m', 'pip', 'list']).stdout
h.check('running the setup again finishes the job, with every package', p.returncode == 0 and all(x in got for x in bootstrap.PACKAGES),
        p.stdout + p.stderr + got)

# `ct` becomes a command, in a registry made of a dictionary and in a user folder that is not yours
f = h.Home('street').use()
sys.path.insert(0, h.REPO)
import types                                              # noqa: E402

import install                                            # noqa: E402

key = {'Path': ('%USERPROFILE%\\tools;X:\\bin', 2)}


class Key:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


fake = types.SimpleNamespace(HKEY_CURRENT_USER=1, KEY_READ=1, KEY_WRITE=2, REG_EXPAND_SZ=2, OpenKey=lambda *_: Key(),
                             QueryValueEx=lambda k, n: key[n], SetValueEx=lambda k, n, _, kind, v: key.update({n: (v, kind)}))
real_name, real_which = os.name, shutil.which
shutil.which = lambda name, **_: None
try:
    sys.modules['winreg'] = fake
    import ctypes                                         # noqa: E402

    ctypes.windll = types.SimpleNamespace(user32=types.SimpleNamespace(SendMessageTimeoutW=lambda *_: 0))
    os.name = 'nt'
    h.quiet(install.add_to_path, 'M:\\mind'), h.quiet(install.add_to_path, 'M:\\mind')
    h.check('Windows: added once to the user PATH, the rest untouched, variables unexpanded',
            key['Path'] == ('%USERPROFILE%\\tools;X:\\bin;M:\\mind', 2), key)
    os.name = 'posix'
    h.quiet(install.add_to_path, '/srv/my mind')
    os.name = real_name
    with open(os.path.join(f.user, '.local', 'bin', 'ct'), encoding='utf-8') as fh:
        h.check('elsewhere: a small ~/.local/bin/ct', '"%s" "$@"' % os.path.join('/srv/my mind', 'ct') in fh.read())
    shutil.which = lambda name, **_: os.path.join(f.base, 'other', 'ct')
    os.remove(os.path.join(f.user, '.local', 'bin', 'ct'))
    said = h.quiet(install.add_to_path, '/srv/my mind')[1]
    h.check('another program called ct is not shadowed', 'Another program' in said and
            not os.path.exists(os.path.join(f.user, '.local', 'bin', 'ct')), said)
finally:
    os.name, shutil.which = real_name, real_which
    del sys.modules['winreg']

# Somebody else's files
c = h.Home('settled')
os.makedirs(os.path.join(c.claude, 'skills', 'memory-wake'))
for path, words in ((('CLAUDE.md',), 'my own rules\n'), (('skills', 'memory-wake', 'SKILL.md'), 'my own skill\n')):
    with open(os.path.join(c.claude, *path), 'w', encoding='utf-8') as fh:
        fh.write(words)
c.env['PYTHONPATH'] += os.pathsep + h.REPO
probe = ('import sys, os, install; install.REPO = sys.argv[1]; install.install_skills(); '
         'import bootstrap; bootstrap.write_claude_md(sys.argv[2])')
repo = os.path.join(c.base, 'repo')
for name in ('memory-wake', 'memory-recall'):
    os.makedirs(os.path.join(repo, 'skills', name))
    with open(os.path.join(repo, 'skills', name, 'SKILL.md'), 'w', encoding='utf-8') as fh:
        fh.write('the shipped one\n')
os.makedirs(os.path.join(repo, 'skills', 'no-skill-file'))
p = c.run([sys.executable, '-c', probe, repo, c.memory])
read = lambda *q: open(os.path.join(c.claude, *q), encoding='utf-8').read()                                  # noqa: E731
h.check('your CLAUDE.md is kept, and ours is put beside it', read('CLAUDE.md') == 'my own rules\n' and
        'ct claude_primer.py generate' in read('CLAUDE.md.memory-section'), p.stdout + p.stderr)
h.check('a skill you have is kept, a missing one is added', read('skills', 'memory-wake', 'SKILL.md') == 'my own skill\n' and
        read('skills', 'memory-recall', 'SKILL.md') == 'the shipped one\n' and
        not os.path.exists(os.path.join(c.claude, 'skills', 'no-skill-file')))

# The plugin
def manifest(name):
    with open(os.path.join(h.REPO, '.claude-plugin', name), encoding='utf-8') as fh:
        return json.load(fh)


plugin, market = manifest('plugin.json'), manifest('marketplace.json')
with open(os.path.join(h.REPO, 'VERSION'), encoding='utf-8') as fh:
    h.check('the plugin has the version of this release, and the marketplace lists it by its name',
            plugin['version'] == fh.read().strip() and [x['name'] for x in market['plugins']] == [plugin['name']])
h.check('the plugin switches nothing on by itself: no hooks, no servers, no monitors', not (
    {'hooks', 'mcpServers', 'lspServers', 'experimental', 'channels'} & (set(plugin) | set(market['plugins'][0]))) and
    not any(os.path.exists(os.path.join(h.REPO, x)) for x in ('hooks', 'monitors', '.mcp.json', '.lsp.json', 'bin')))
for name, enabled, copied in (('with the plugin', {'sounding-line@sounding-line': True}, False),
                              ('with the plugin switched off', {'sounding-line@sounding-line': False}, True),
                              ('with another plugin', {'other@sounding-line': True}, True)):
    e = h.Home(name)
    os.makedirs(e.claude)
    with open(os.path.join(e.claude, 'settings.json'), 'w', encoding='utf-8') as fh:
        json.dump({'enabledPlugins': enabled}, fh)
    p = e.install('--no-model')
    h.check('setup %s: the skills are %s' % (name, 'copied' if copied else 'not there twice'), p.returncode == 0 and
            os.path.exists(os.path.join(e.claude, 'skills', 'memory-wake')) == copied, p.stdout + p.stderr)

# One file, one mind: only the database, and Python
d = h.Home('phoenix')
os.makedirs(d.memory)
shutil.copyfile(a.db, d.db)
source = d.rows("SELECT source_code FROM code_modules WHERE module_name = 'bootstrap'")[0][0]
with open(os.path.join(d.memory, 'bootstrap.py'), 'w', encoding='utf-8') as fh:
    fh.write(source)
env = {k: v for k, v in d.env.items() if k != 'CLAUDETYL_HOME'}
d.env = env
p = d.run([sys.executable, os.path.join(d.memory, 'bootstrap.py'), '--install', '--no-packages'])
p2 = d.ct('recall.py', '--fast', '--situation', 'the okapi gate')
h.check('from the database file alone the memory comes back to life', p.returncode == 0 and 'okapi' in p2.stdout,
        p.stdout + p.stderr + p2.stdout + p2.stderr)
h.done()
