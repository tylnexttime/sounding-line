# -*- coding: utf-8 -*-
"""install_hooks.py changes settings.json with care; get_model.py keeps only files with the right fingerprint."""
import hashlib
import json
import os

import harness as h

a = h.Home('office').put_memory().use()
import get_model                                          # noqa: E402
import install_hooks                                      # noqa: E402
import paths                                              # noqa: E402

PATH = os.path.join(a.claude, 'settings.json')
python = install_hooks.python_path()
os.makedirs(os.path.dirname(python))
open(python, 'w').close()
os.makedirs(a.claude)
go = lambda *x: h.quiet(install_hooks.main, list(x))      # noqa: E731


def put(value):
    with open(PATH, 'w', encoding='utf-8') as fh:
        fh.write(value if isinstance(value, str) else json.dumps(value, indent=4))


def get():
    with open(PATH, encoding='utf-8') as fh:
        return json.load(fh)


backups = lambda: sorted(f for f in os.listdir(a.claude) if '.backup-' in f)                                 # noqa: E731
theirs = {'type': 'command', 'command': 'echo "žlutý kůň"', 'timeout': 5}
mine = {'model': 'opus', 'permissions': {'allow': ['Bash(ls:*)']}, 'hooks': {
    'UserPromptSubmit': [{'matcher': '', 'hooks': [theirs]}], 'Stop': [{'hooks': [theirs]}],
    'PreCompact': [{'hooks': [{'type': 'command', 'command': 'python claude_crystallizer.py checkpoint "old form"', 'timeout': 30}]}]}}
put(mine)
code, text = go('--dry-run')
h.check('a dry run shows the change and writes nothing', code == 0 and 'memory_nudge_hook.py' in text and get() == mine and
        not backups() and not os.path.exists(os.path.join(paths.EDGE_DIR, 'nudge-mode.txt')), text)
code, text = go()
new = get()
ours = [x for e in new['hooks'].values() for g in e for x in g['hooks'] if x != theirs]
h.check('three hooks of ours, and an old one of ours corrected instead of doubled', len(ours) == 3 and
        all(x['command'].startswith('"%s"' % python.replace('\\', '/')) for x in ours), ours)
h.check('everything else is as it was', {k: v for k, v in new.items() if k != 'hooks'} == {
    k: v for k, v in mine.items() if k != 'hooks'} and new['hooks']['Stop'] == mine['hooks']['Stop'] and
        new['hooks']['UserPromptSubmit'][0] == mine['hooks']['UserPromptSubmit'][0])
with open(os.path.join(a.claude, backups()[0]), encoding='utf-8') as fh:
    h.check('the file as it was is kept', len(backups()) == 1 and json.load(fh) == mine)
with open(os.path.join(paths.EDGE_DIR, 'nudge-mode.txt'), encoding='utf-8') as fh:
    h.check('the prompt hook starts in shadow', fh.read().strip() == 'shadow')
with open(PATH, encoding='utf-8') as fh:
    h.check('accents stay readable', 'žlutý kůň' in fh.read())
code, text = go()
h.check('a second time changes nothing and makes no backup', code == 0 and 'Nothing to change' in text and get() == new and
        len(backups()) == 1)
with open(os.path.join(paths.EDGE_DIR, 'nudge-mode.txt'), 'w', encoding='utf-8') as fh:
    fh.write('on')
go()
h.check('your choice of mode is kept', install_hooks.os.path.getsize(os.path.join(paths.EDGE_DIR, 'nudge-mode.txt')) == 2)
import time                                               # noqa: E402

time.sleep(1.1)                                           # backups are named by the second
go('--remove')
want = json.loads(json.dumps(mine))
del want['hooks']['PreCompact']
h.check('--remove leaves exactly what was not ours', get() == want, get())
for name, value in (('broken JSON', '{"model": "opus",}'), ('a comment in it', '// hi\n{}'), ('a list', '[]'),
                    ('hooks of an unknown shape', '{"hooks": {"PreCompact": "x"}}')):
    put(value)
    n = len(backups())
    said = h.raises(install_hooks.Refused, install_hooks.main, [])
    with open(PATH, encoding='utf-8') as fh:
        h.check('%s: refused, not touched' % name, said and fh.read() == value and len(backups()) == n, said)
os.remove(PATH)
code, _ = go()
h.check('no settings.json yet: one is made', code == 0 and set(get()) == {'hooks'})
os.remove(python)
h.check('without the workspace Python nothing is installed', 'run the setup' in h.raises(install_hooks.Refused, install_hooks.main, []))

# --- the model, first with two small invented files
shelf = os.path.join(a.base, 'shelf of files')
os.makedirs(os.path.join(shelf, 'onnx'))
real = dict(get_model.FILES)
small = {'tokenizer.json': ('tokenizer.json', b'{"okapi": 1}'), 'model.onnx': ('onnx/model.onnx', b'\x08\x07' * 5000)}
for name, (where, data) in small.items():
    with open(os.path.join(shelf, *where.split('/')), 'wb') as fh:
        fh.write(data)
    get_model.FILES[name] = (where, len(data), hashlib.sha256(data).hexdigest())
h.check('--check says what is missing', h.quiet(get_model.main, ['--check'])[0] == 1)
h.check('files are fetched, checked and stored', h.quiet(get_model.main, ['--from', shelf])[0] == 0 and
        get_model.missing(paths.MODEL_DIR) == [])
code, text = h.quiet(get_model.main, ['--from', os.path.join(a.base, 'nowhere')])
h.check('what is there is not fetched again', code == 0 and 'already here' in text, text)
with open(os.path.join(paths.MODEL_DIR, 'model.onnx'), 'r+b') as fh:
    fh.write(b'xx')
h.check('a damaged file is noticed', get_model.missing(paths.MODEL_DIR) == ['model.onnx'])
for name, data in (('a file with other content', b'\x08\x08' * 5000), ('a file that is too long', b'\x08\x07' * 5001),
                   ('a file that broke off', b'\x08\x07' * 10)):
    with open(os.path.join(shelf, 'onnx', 'model.onnx'), 'wb') as fh:
        fh.write(data)
    said = h.raises(get_model.BadFile, get_model.fetch, 'model.onnx', 'file:' + get_model.Path(shelf).as_uri()[5:], paths.MODEL_DIR)
    h.check('%s is thrown away' % name, said and not os.path.exists(os.path.join(paths.MODEL_DIR, 'model.onnx.part')), said)
get_model.FILES.update(real)
h.check('it asks for one fixed revision of the official repository, over https', get_model.BASE_URL ==
        'https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/')
if h.MODEL:
    h.check('the real files on this machine have the fingerprints in the code', all(
        os.path.getsize(os.path.join(h.MODEL, *w.split('/'))) == size and
        get_model.sha256(os.path.join(h.MODEL, *w.split('/'))) == digest for w, size, digest in real.values()))
else:
    h.skip('the fingerprints of the real model', 'it is not on this machine')
if h.MODEL and h.PACKAGES:
    import fast_encoder                                   # noqa: E402

    h.check('with damaged files it says why there is no search by meaning', fast_encoder.load()[0] is None)
    import shutil                                         # noqa: E402

    shutil.rmtree(paths.MODEL_DIR)
    a.put_model()
    encode, note = fast_encoder.load()
    v = encode(['The gate squeaks.', 'The door creaks.', 'Soup needs salt.'])
    h.check('the model in the memory home is used, and close meanings are close', note == 'ok' and v.shape == (3, 384) and
            v[0] @ v[1] > 0.4 > v[0] @ v[2] and abs(float(v[0] @ v[0]) - 1) < 1e-5, (note, float(v[0] @ v[1]), float(v[0] @ v[2])))
h.done()
