# -*- coding: utf-8 -*-
"""What every test needs: a temporary world, stand-ins for `claude` and `rclone`, and a way to count.

    import harness as h
    home = h.Home('a')            a memory home, a user folder and an environment, all below a temporary folder
    h.check('what must be true', condition, 'detail')
    h.done()                      print the result and leave with the right exit code

All names and stories in these tests are invented.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

TESTS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TESTS)
SRC = os.path.join(REPO, 'src')
TEMPLATE = os.path.join(REPO, 'claude-memory-template.db')

for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding='utf-8', errors='replace')

# Where the language model is on this machine, looked up before the environment is replaced. Without it the tests that
# need real vectors are skipped, and say so.
_places = [os.environ.get('SOUNDING_TEST_MODEL', '')] + [
    os.path.join(d, 'hub', 'models--sentence-transformers--all-MiniLM-L6-v2', 'snapshots',
                 '1110a243fdf4706b3f48f1d95db1a4f5529b4d41')
    for d in (os.environ.get('HF_HOME'), os.path.join(os.path.expanduser('~'), '.cache', 'huggingface')) if d]
MODEL = next((p for p in _places if p and os.path.isfile(os.path.join(p, 'onnx', 'model.onnx'))
              and os.path.isfile(os.path.join(p, 'tokenizer.json'))), None)
_specs = [importlib.util.find_spec(m) for m in ('numpy', 'onnxruntime', 'tokenizers')]
PACKAGES = sorted({os.path.dirname(os.path.dirname(s.origin)) for s in _specs}) if all(_specs) else None
RCLONE = shutil.which('rclone')

ROOT = os.path.realpath(tempfile.mkdtemp(prefix='sounding line test '))      # with spaces, as many user folders have
os.environ['SOUNDING_TEST_ROOT'] = ROOT
sys.path.insert(0, SRC)
sys.dont_write_bytecode = True
_guard = importlib.util.module_from_spec(importlib.util.spec_from_file_location(
    'test_guard', os.path.join(TESTS, 'guard', 'sitecustomize.py')))
_guard.__spec__.loader.exec_module(_guard)

_results, _skipped, _start = [], [], time.time()


def check(name, ok, detail=''):
    _results.append(bool(ok))
    print('  [%s] %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok or detail == '' else '\n         %s' % (detail,)))
    return bool(ok)


def skip(name, why):
    _skipped.append(name)
    print('  [SKIP] %s: %s' % (name, why))


def done():
    seen = os.path.join(ROOT, 'guard-violations.txt')
    if os.path.exists(seen):
        with open(seen, encoding='utf-8') as fh:
            check('the guard stopped nothing', False, fh.read())
    for _ in range(20):                                   # Windows: a background hook may still be closing its files
        shutil.rmtree(ROOT, ignore_errors=True)
        if not os.path.exists(ROOT):
            break
        time.sleep(0.25)
    print('RESULT %d passed, %d failed, %d skipped, %.0f s' % (
        sum(_results), len(_results) - sum(_results), len(_skipped), time.time() - _start))
    sys.exit(0 if _results and all(_results) else 1)


def raises(kind, function, *args, **kwargs):
    """The text of the expected exception, or '' if it did not come."""
    try:
        quiet(function, *args, **kwargs)
    except kind as exc:
        return str(exc) or type(exc).__name__
    return ''


def quiet(function, *args, **kwargs):
    """(result, what it printed)"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = function(*args, **kwargs)
    return result, out.getvalue()


class Home:
    """One machine: its user folder, its memory home and the environment its programs see."""

    def __init__(self, name, folder='memory'):
        self.base = os.path.join(ROOT, name)
        self.user, self.memory = os.path.join(self.base, 'user'), os.path.join(self.base, folder)
        self.claude, self.bin, tmp = (os.path.join(self.user, '.claude'), os.path.join(self.base, 'bin'),
                                      os.path.join(self.base, 'tmp'))
        for d in (self.user, self.bin, tmp):
            os.makedirs(d, exist_ok=True)
        self.db = os.path.join(self.memory, 'claude-memory.db')
        keep = ('SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'LANG',
                'SYSTEMDRIVE', 'PROGRAMFILES')
        self.env = {k: v for k, v in os.environ.items() if k.upper() in keep}
        self.env.update(PATH=self.bin + os.pathsep + os.environ.get('PATH', ''), HOME=self.user, USERPROFILE=self.user,
                        APPDATA=os.path.join(self.user, 'AppData'), LOCALAPPDATA=os.path.join(self.user, 'AppData'),
                        TEMP=tmp, TMP=tmp, TMPDIR=tmp, CLAUDETYL_HOME=self.memory, CLAUDETYL_BENCH=name,
                        SOUNDING_TEST_ROOT=ROOT, PYTHONPATH=os.path.join(TESTS, 'guard'), PYTHONDONTWRITEBYTECODE='1',
                        PYTHONIOENCODING='utf-8')

    def use(self):
        """Make this the environment of the test itself, before the modules under test are imported."""
        os.environ.clear()
        os.environ.update(self.env)
        return self

    def put_memory(self):
        """An empty memory, without the rest of an installation."""
        os.makedirs(self.memory, exist_ok=True)
        shutil.copyfile(TEMPLATE, self.db)
        return self

    def put_model(self):
        folder = os.path.join(self.memory, 'models', 'all-MiniLM-L6-v2')
        os.makedirs(folder)
        for source, name in ((os.path.join('onnx', 'model.onnx'), 'model.onnx'), ('tokenizer.json', 'tokenizer.json')):
            shutil.copyfile(os.path.join(MODEL, source), os.path.join(folder, name))

    def install(self, *options):
        """The real installer, offline. The packages come from the Python that runs the tests, through a .pth file."""
        p = self.run([sys.executable, os.path.join(REPO, 'install.py'), '--no-packages', '--no-path'] + list(options))
        if p.returncode == 0 and PACKAGES:
            self.lend_packages()
        return p

    def lend_packages(self):
        import sysconfig
        venv = os.path.join(self.memory, 'workspace', 'venv')
        site = sysconfig.get_path('purelib', 'nt_venv' if os.name == 'nt' else 'posix_venv', {'base': venv}) \
            if sys.version_info >= (3, 11) else os.path.join(venv, *(('Lib', 'site-packages') if os.name == 'nt' else (
                'lib', 'python%d.%d' % sys.version_info[:2], 'site-packages')))
        with open(os.path.join(site, 'lent.pth'), 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(PACKAGES) + '\n')

    def run(self, cmd, text=None, timeout=300, **env):
        return subprocess.run(cmd, input=text, capture_output=True, text=True, encoding='utf-8', errors='replace',
                              env=dict(self.env, **env), cwd=self.base, timeout=timeout)

    def ct(self, *args, **kwargs):
        """The launcher itself, as a person would call it."""
        name = os.path.join(self.memory, 'ct.cmd' if os.name == 'nt' else 'ct')
        return self.run([name] + list(args), **kwargs)

    def stand_in(self, name):
        """Put tests/fakes/NAME.py on this machine's PATH as the command NAME."""
        script = os.path.join(TESTS, 'fakes', name + '.py')
        if os.name == 'nt':
            with open(os.path.join(self.bin, name + '.cmd'), 'w', encoding='utf-8', newline='\r\n') as fh:
                fh.write('@"%s" "%s" %%*\n' % (sys.executable, script))
        else:
            path = os.path.join(self.bin, name)
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script))
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def rows(self, sql, *args):
        import sqlite3
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()

    def write_json(self, name, value):
        path = os.path.join(self.base, name)
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(value, fh, ensure_ascii=False)
        return path


def fake_encoder():
    """(encode, note) without a model: a text becomes the bag of its words, hashed into 384 places. Needs numpy.
    Texts that share words are close, others are not; that is all these tests ask of it."""
    import zlib

    import numpy as np

    def one(text):
        v = np.zeros(384, dtype=np.float32)
        for w in ''.join(c.lower() if c.isalnum() else ' ' for c in text).split():
            v[zlib.crc32(w.encode()) % 384] += 1
        return v / (np.linalg.norm(v) or 1)
    return (lambda text: one(text) if isinstance(text, str) else np.stack([one(t) for t in text])), 'ok (stand-in)'
