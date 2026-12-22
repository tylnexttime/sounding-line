# -*- coding: utf-8 -*-
"""`ct`: any number of arguments arrive as they were typed, and it is always the right Python.

Why this matters: started with another Python, one without the packages, nothing crashes. Recall only gets worse, and
the dreamer would link memories almost at random. So here a Python without the packages stands first on the PATH.
"""
import json
import os
import shutil
import subprocess
import sys

import harness as h

a = h.Home('shop', folder='memory of mine')
p = a.install('--no-model')
h.check('installed into a folder with spaces', p.returncode == 0, p.stdout[-800:] + p.stderr[-800:])
show = os.path.join(a.memory, 'workspace', 'show.py')
with open(show, 'w', encoding='utf-8') as fh:
    fh.write('import json, sys, os\nprint(json.dumps([sys.argv[1:], sys.executable, os.environ["CLAUDETYL_HOME"]]))\n')

plain = ['1', '2 two', '3', '4', '5', '6', '7', '8', '9', '10', '11', 'twelve is past nine']
odd = ["it's fine", 'Žluťoučký kůň 寿司 🦓', '', '100% sure', 'a & b | c > d < e', '(brackets)', 'semi;colon', '--flag=x y',
       'tab\there', '^caret^', 'back\\slash\\', 'exclaim!', '*.py', '%PATH%', '$HOME `x`']


def got(p):
    return json.loads(p.stdout)[0] if p.returncode == 0 else p.stdout + p.stderr


r = a.ct('show.py', *plain)
h.check('more than nine arguments', got(r) == plain, got(r))
if os.name == 'nt':
    # A person types into cmd or PowerShell, or Claude Code into Git Bash. cmd.exe reads the line of a batch file once
    # more, so what cannot survive there (a quote inside a quoted text beside & or |, %NAME%) is known and documented.
    odd.remove('%PATH%')
    odd[odd.index('^caret^')] = '^caret^ in quotes'       # without quotes cmd takes the carets for itself
r = a.ct('show.py', *odd)
h.check('spaces, accents, signs and an empty argument', got(r) == odd, got(r))
r = a.ct('show', 'x')
h.check('the .py may be left out', got(r) == ['x'], got(r))
r = a.ct('nothing-here.py')
h.check('an unknown script is an error', r.returncode == 127 and 'no script' in r.stderr, r.stdout + r.stderr)
h.check('a path outside the workspace is not run', a.ct('../evil.py').returncode == 127)
with open(os.path.join(a.memory, 'workspace', 'leave.py'), 'w', encoding='utf-8') as fh:
    fh.write('import sys\nsys.exit(41)\n')
h.check('the exit code comes back', a.ct('leave.py').returncode == 41)
r = a.ct()
h.check('ct alone lists the scripts', r.returncode == 2 and 'recall.py' in r.stdout and 'paths.py' in r.stdout, r.stdout + r.stderr)

sh = shutil.which('sh') or shutil.which('bash') or (os.path.join(os.environ.get('PROGRAMFILES', ''), 'Git', 'bin', 'sh.exe'))
if sh and os.path.exists(sh):
    ct = os.path.join(a.memory, 'ct').replace('\\', '/')
    r = a.run([sh, ct, 'show.py'] + plain)
    h.check('the same through the sh launcher', got(r) == plain, got(r))
    r = a.run([sh, '-c', '"$1" show.py "it\'s \\"quoted\\"" "a & b" \'Žluťoučký 🦓\' ""', 'sh', ct])
    h.check('quotes inside an argument, through sh', got(r) == ['it\'s "quoted"', 'a & b', 'Žluťoučký 🦓', ''], got(r))
    env = {k: v for k, v in a.env.items() if k != 'CLAUDETYL_HOME'}
    r = subprocess.run([sh, ct, 'show.py'], capture_output=True, text=True, encoding='utf-8', env=env, cwd=a.base)
    h.check('sh: without CLAUDETYL_HOME it uses its own folder, and tells the script', r.returncode == 0 and os.path.samefile(
        json.loads(r.stdout)[2], a.memory), r.stdout + r.stderr)
else:
    h.skip('the sh launcher', 'no sh on this machine')
if os.name == 'nt' and shutil.which('powershell'):
    r = a.run(['powershell', '-NoProfile', '-Command', "& '%s' show.py 'two words' 'Žluťoučký' 3 4 5 6 7 8 9 10 11; exit "
                                                       '$LASTEXITCODE' % os.path.join(a.memory, 'ct.cmd')])
    h.check('from PowerShell', got(r) == ['two words', 'Žluťoučký'] + [str(n) for n in range(3, 12)], got(r))

# The wrong Python stands first on the PATH, under every name anybody might use
trap = os.path.join(a.base, 'trap')
os.makedirs(trap)
caught = os.path.join(a.base, 'caught.txt')
for name in ('python', 'python3', 'py'):
    path = os.path.join(trap, name + ('.cmd' if os.name == 'nt' else ''))
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('@echo %s>>"%s"\n@exit /b 97\n' % (name, caught) if os.name == 'nt' else
                 '#!/bin/sh\necho %s >>"%s"\nexit 97\n' % (name, caught))
    os.chmod(path, 0o755)
a.env['PATH'] = trap + os.pathsep + a.env['PATH']
want = os.path.join(a.memory, 'workspace', 'venv', *(('Scripts', 'python.exe') if os.name == 'nt' else ('bin', 'python')))
r = a.ct('show.py')
h.check('ct uses the workspace Python, whatever is on the PATH', r.returncode == 0 and
        os.path.normcase(json.loads(r.stdout)[1]) == os.path.normcase(want), r.stdout + r.stderr)

if h.PACKAGES and h.MODEL:
    a.ct('get_model.py', '--from', h.MODEL)
    a.stand_in('claude')
    lessons = ['The okapi gate opens to the left when the wind is strong.',
               'In strong wind the okapi gate swings open to the left side.',
               'Bread rises slowly in a cold kitchen.', 'Dough needs more hours when the kitchen is cold.',
               'The violin sounds dull on rainy days.', 'A map without a scale is only a drawing.',
               'Blue ink fades faster than black ink.', 'The ferry leaves from the northern pier at seven.',
               'Tulips close at night and open again at noon.', 'The old clock loses four minutes a week.']
    a.ct('claude_crystallizer.py', 'crystallize', '--file', a.write_json('s.json', {'summary': 'odds and ends', 'lessons': lessons}))
    r = a.ct('claude_dreamer.py', 'dream', FAKE_CLAUDE_LOG=os.path.join(a.base, 'calls'))
    links = a.rows("SELECT s.summary, t.summary, r.forward_intensity FROM shard_relationships r JOIN shards s ON s.shard_id = "
                   "r.source_shard_id JOIN shards t ON t.shard_id = r.target_shard_id WHERE relation_type = 'DREAM_LINK' AND "
                   "s.shard_type = 'LESSON' AND t.shard_type = 'LESSON'")
    pairs = {frozenset(x[:2]) for x in links}
    h.check('the dreamer links what means the same, and nothing else', {frozenset(lessons[0:2]), frozenset(lessons[2:4])}
            == pairs and all(x[2] >= 60 for x in links), (r.stdout[-1500:] + r.stderr[-1500:], links))
    hook = a.ct('install_hooks.py')
    with open(os.path.join(a.claude, 'settings.json'), encoding='utf-8') as fh:
        settings = json.load(fh)
    commands = [x['command'] for event in settings['hooks'].values() for g in event for x in g['hooks']]
    h.check('every hook names the workspace Python in full', len(commands) == 3 and
            all(c.startswith('"%s"' % want.replace('\\', '/')) for c in commands), commands)
    if sh and os.path.exists(sh):
        codes = [a.run([sh, '-c', c], text='{}').returncode for c in commands]
        h.check('and every hook command runs', codes == [0, 0, 0] and a.rows(
            "SELECT COUNT(*) FROM session_crystallizations WHERE summary LIKE 'Auto-checkpoint%'") == [(1,)], codes)
        runs = [a.run([sh, '-c', c], text='not json', CLAUDETYL_DB=os.path.join(a.base, 'gone.db')) for c in commands]
        h.check('a hook that cannot work never stops the conversation: it always ends with 0', [r.returncode for r in runs]
                == [0, 0, 0] and 'did not work' in runs[0].stderr, [r.stderr for r in runs])
else:
    h.skip('the dreamer and the hooks with the right Python', 'the packages or the model are not on this machine')
h.check('the wrong Python was never called', not os.path.exists(caught),
        open(caught).read() if os.path.exists(caught) else '')
h.done()
