# -*- coding: utf-8 -*-
"""The template is this release: its code is src/, its schema is current, and the package can stand on its own."""
import ast
import io
import os
import sys
import tokenize

import harness as h

h.Home('a').use()
sys.path.insert(0, os.path.join(h.REPO, 'tools'))
import sqlite3                                            # noqa: E402

import bootstrap                                          # noqa: E402
import build_template                                     # noqa: E402
import claude_drive_sync                                  # noqa: E402
import memory_schema                                      # noqa: E402

conn = sqlite3.connect('file:%s?mode=ro' % h.TEMPLATE.replace('\\', '/'), uri=True)
one = lambda sql: conn.execute(sql).fetchone()[0]         # noqa: E731
with open(os.path.join(h.REPO, 'VERSION'), encoding='utf-8') as fh:
    VERSION = fh.read().strip()

files = {name: text for _, name, _, text in build_template.modules()}
stored = dict(conn.execute('SELECT entry_point, source_code FROM code_modules').fetchall())
h.check('the code in the template is exactly src/', stored == files,
        'differs: %s  (python tools/build_template.py)' % sorted(n for n in set(stored) | set(files)
                                                                 if stored.get(n) != files.get(n)))
h.check('release_version comes from VERSION', one("SELECT value FROM metadata WHERE key = 'release_version'") == VERSION)
h.check('the schema is current and complete', memory_schema.problems(conn) == [], memory_schema.problems(conn))
h.check('it is whole', one('PRAGMA integrity_check') == 'ok')
for table in ('session_crystallizations', 'journal_entries', 'crm_contacts', 'crm_interactions', 'instance_memos',
              'identity_snapshots', 'dream_reports', 'shard_scores', 'embeddings', 'entities', 'merge_conflicts'):
    if one('SELECT COUNT(*) FROM %s' % table):
        h.check('%s is empty' % table, False)
h.check('it holds only the four memories every new mind starts with', sorted(r[0] for r in conn.execute(
    'SELECT canonical_name FROM shards')) == ['claude-identity', 'claude-soul', 'memory-architecture', 'welcome-first-session'])
h.check('for every table it is decided how the sync treats it', {t for t, _, _ in claude_drive_sync.MERGE_TABLES} |
        set(claude_drive_sync.NOT_MERGED) == set(memory_schema.shape(conn)))
conn.close()

# The package is complete: what a module needs at its top level is shipped, or part of Python.
shipped = {n[:-3] for n in files if n.endswith('.py')}
allowed = shipped | set(sys.stdlib_module_names if hasattr(sys, 'stdlib_module_names') else ())
if hasattr(sys, 'stdlib_module_names'):
    bad, lazy = [], set()
    for name, text in files.items():
        if not name.endswith('.py'):
            continue
        tree = ast.parse(text)
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) else []
            for wanted in (n.split('.')[0] for n in names):
                if wanted not in allowed:
                    (bad.append('%s needs %s' % (name, wanted)) if node in tree.body else lazy.add(wanted))
    h.check('no module needs, at its top level, one that is not shipped', not bad, bad)
    h.check('the only outside packages, used inside functions, are the documented ones',
            lazy <= {'numpy', 'onnxruntime', 'tokenizers', 'sentence_transformers'}, sorted(lazy))
    h.check('and the documented ones are what gets installed', {'numpy', 'onnxruntime', 'tokenizers'} <= set(bootstrap.PACKAGES))
else:
    h.skip('completeness of the package', 'needs Python 3.10 to know the standard library')


def newer_than_39(text):
    """Things Python 3.9 cannot read, found without having a Python 3.9 at hand."""
    found = []
    tree = ast.parse(text, feature_version=(3, 9))
    lazy = any(isinstance(n, ast.ImportFrom) and n.module == '__future__' for n in tree.body)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not lazy:
            notes = [a.annotation for a in node.args.args + node.args.kwonlyargs] + [node.returns]
            found += ['line %d: X | Y in a type' % n.lineno for n in notes if isinstance(n, ast.BinOp)]
        if type(node).__name__ in ('Match', 'TryStar'):
            found.append('line %d: %s' % (node.lineno, type(node).__name__))
        if isinstance(node, ast.With) and len(node.items) > 1 and text.splitlines()[node.lineno - 1].rstrip().endswith('('):
            found.append('line %d: with (...)' % node.lineno)
    if sys.version_info >= (3, 12):                       # only since 3.12 is an f-string more than one token
        depth = []
        for t in tokenize.generate_tokens(io.StringIO(text).readline):
            kind = tokenize.tok_name[t.type]
            if kind == 'FSTRING_START':
                if depth and t.string[-1] == depth[-1]:
                    found.append('line %d: the same quote inside an f-string' % t.start[0])
                depth.append(t.string[-1])
            elif kind == 'FSTRING_END':
                depth.pop()
            elif kind == 'STRING' and depth and t.string[-1] == depth[-1]:
                found.append('line %d: the same quote inside an f-string' % t.start[0])
    return found


late = {}
for root, _, names in os.walk(h.REPO):
    for name in names:
        if name.endswith('.py') and '.git' not in root:
            with open(os.path.join(root, name), encoding='utf-8') as fh:
                got = newer_than_39(fh.read())
            if got:
                late[name] = got
h.check('nothing needs a Python newer than 3.9', not late, late)
h.check('and that check can fail', newer_than_39('def f(a: int | str): pass') and
        (sys.version_info < (3, 12) or newer_than_39("x = f'{d['a']}'")))
h.done()
