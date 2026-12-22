#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""install_hooks.py -- let Claude Code call the memory by itself. Changes ~/.claude/settings.json.

    ct install_hooks.py --dry-run      show what would change
    ct install_hooks.py                add the hooks (again: nothing changes, or an old path is corrected)
    ct install_hooks.py --remove       take them out again

PreCompact         before a long conversation is shortened: save a checkpoint, and give new memories their vector
UserPromptSubmit   memory_nudge_hook.py, which starts in SHADOW: it shows nothing and only writes down what it would say

Everything else in the file stays as it is, a dated copy is made first, and a file that is not valid JSON is not touched.
Restart Claude Code afterwards.
"""
import copy
import json
import os
import sys
import time

import paths

# event, script, arguments, seconds
HOOKS = [
    ('PreCompact', 'claude_crystallizer.py', 'checkpoint "Auto-checkpoint before context compaction"', 30),
    ('PreCompact', 'embed_missing.py', '', 120),
    ('UserPromptSubmit', 'memory_nudge_hook.py', '', 10),
]


class Refused(Exception):
    pass


def python_path():
    """The workspace's own Python. A bare `python` may be another one, without the packages, and would fail in silence."""
    folder = ('Scripts', 'python.exe') if os.name == 'nt' else ('bin', 'python')
    return os.path.join(paths.WORKSPACE_DIR, 'venv', *folder)


def command(script, args):
    """Forward slashes and double quotes: read the same way by sh, Git Bash and cmd."""
    quoted = ['"%s"' % p.replace('\\', '/') for p in (python_path(), os.path.join(paths.WORKSPACE_DIR, 'ct_run.py'))]
    return ' '.join(quoted + ['--hook', script] + ([args] if args else []))


def is_ours(event, hook):
    text = str(hook.get('command', '')) if isinstance(hook, dict) else ''
    return next((s for e, s, _, _ in HOOKS if e == event and s in text), None)


def change(settings, remove=False):
    """A changed copy of `settings`."""
    new = copy.deepcopy(settings)
    hooks = new.setdefault('hooks', {})
    if not isinstance(hooks, dict) or any(not isinstance(v, list) for v in hooks.values()):
        raise Refused('"hooks" does not have the shape Claude Code uses')
    wanted = {} if remove else {(e, s): {'type': 'command', 'command': command(s, a), 'timeout': t} for e, s, a, t in HOOKS}
    for event in dict.fromkeys(h[0] for h in HOOKS):
        for group in hooks.get(event, []):
            entries = group.get('hooks') if isinstance(group, dict) else None
            if not isinstance(entries, list):
                continue
            kept = []
            for hook in entries:
                script = is_ours(event, hook)
                if script is None:
                    kept.append(hook)                     # somebody else's: untouched
                elif (event, script) in wanted:
                    kept.append(dict(hook, **wanted.pop((event, script))))
            group['hooks'] = kept
        hooks[event] = [g for g in hooks.get(event, []) if not (isinstance(g, dict) and g.get('hooks') == [])]
        add = [wanted[k] for k in [(e, s) for e, s, _, _ in HOOKS] if k in wanted and k[0] == event]
        if add:
            hooks[event].append({'hooks': add})
        if not hooks[event]:
            del hooks[event]
    if not hooks:
        del new['hooks']
    return new


def main(argv):
    paths.utf8_console()
    if set(argv) - {'--dry-run', '--remove'}:
        print(__doc__)
        return 2
    dry, remove = '--dry-run' in argv, '--remove' in argv
    path = os.path.realpath(os.path.join(paths.CLAUDE_DIR, 'settings.json'))     # it may be a link into a dotfiles folder
    settings = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8-sig') as fh:
            try:
                settings = json.load(fh)
            except ValueError as exc:
                raise Refused('%s is not valid JSON (%s)' % (path, exc))
        if not isinstance(settings, dict):
            raise Refused('%s is not a JSON object' % path)
    if not remove and not os.path.isfile(python_path()):
        raise Refused('there is no Python at %s; run the setup first' % python_path())
    new = change(settings, remove)
    if new == settings:
        print('Nothing to change in %s' % path)
    else:
        for event in sorted({h[0] for h in HOOKS}):
            before, after = (json.dumps(s.get('hooks', {}).get(event, []), indent=2, ensure_ascii=False)
                             for s in (settings, new))
            if before != after:
                print('%s in %s:\n%s' % (event, path, after))
        if not dry:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(path):
                backup = '%s.backup-%s' % (path, time.strftime('%Y%m%d-%H%M%S'))
                with open(path, 'rb') as src, open(backup, 'xb') as dst:
                    dst.write(src.read())
                print('The file as it was: %s' % backup)
            part = path + '.part'
            with open(part, 'w', encoding='utf-8') as fh:
                fh.write(json.dumps(new, indent=2, ensure_ascii=False) + '\n')
            os.replace(part, path)
    if dry:
        print('Dry run: nothing was written.')
        return 0
    mode = os.path.join(paths.EDGE_DIR, 'nudge-mode.txt')
    if not remove and not os.path.exists(mode):
        os.makedirs(paths.EDGE_DIR, exist_ok=True)
        with open(mode, 'w', encoding='utf-8') as fh:
            fh.write('shadow\n')
    print('Hooks %s. Restart Claude Code.' % ('removed' if remove else 'in place; the prompt hook is in: ' + open(
        mode, encoding='utf-8').read().strip()))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, OSError) as exc:
        print('install_hooks: %s. Nothing was changed.' % exc, file=sys.stderr)
        sys.exit(2)
