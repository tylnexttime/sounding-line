# -*- coding: utf-8 -*-
"""Python loads this file at the start of every process the tests make (it is on their PYTHONPATH).

A test must never touch a real memory, a real ~/.claude, the registry or the network. Being careful is not enough, so
this makes it impossible: anything of that kind raises, in the code under test as well as in the tests.
"""
import os
import sys

ROOT = os.environ.get('SOUNDING_TEST_ROOT')


class TouchedTheRealWorld(BaseException):
    """Not an Exception, so that no `except Exception` in the code under test can hide it."""


def _inside(path, follow=True):
    """follow=False: the name itself, not what a link points to. Deleting or moving a link never touches its target."""
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    if not isinstance(path, (str, os.PathLike)):
        return True                                       # a file descriptor or a pipe
    text = os.fspath(path)
    if text.lower() in (os.devnull, 'nul', 'con', 'conout$', 'conin$') or text.startswith('\\\\.\\'):
        return True
    if follow or not os.path.basename(text):
        full = os.path.normcase(os.path.realpath(text))
    else:
        full = os.path.normcase(os.path.join(os.path.realpath(os.path.dirname(text) or '.'), os.path.basename(text)))
    root = os.path.normcase(os.path.realpath(ROOT))
    return full == root or full.startswith(root + os.sep)


def _at(path, dir_fd):
    """The full path of a name given relative to an open folder. Linux and macOS delete folders that way."""
    if not isinstance(dir_fd, int) or dir_fd < 0 or not isinstance(path, (str, bytes)):
        return path
    name = os.fsdecode(path)
    if os.path.isabs(name):
        return name
    try:
        if sys.platform == 'darwin':
            import fcntl
            base = fcntl.fcntl(dir_fd, 50, bytes(1024)).split(b'\0', 1)[0].decode()      # 50 = F_GETPATH
        else:
            base = os.readlink('/proc/self/fd/%d' % dir_fd)
    except OSError:
        _stop('a name relative to a folder that cannot be identified: %s' % name)
    return os.path.join(base, name)


def _stop(what):
    line = 'TEST GUARD: %s\n' % what
    try:
        sys.__stderr__.write(line)
        fd = os.open(os.path.join(ROOT, 'guard-violations.txt'), os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        os.write(fd, line.encode('utf-8', 'replace'))
        os.close(fd)
    except Exception:
        pass
    raise TouchedTheRealWorld(what)


def hook(event, args):
    if event == 'open':
        path, mode, flags = args
        writes = any(c in mode for c in 'wax+') if isinstance(mode, str) else \
            bool((flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if writes and not _inside(path):
            _stop('write to %s' % (path,))
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.truncate', 'shutil.rmtree'):
        path = args[0] if event in ('os.truncate', 'shutil.rmtree') else _at(args[0], args[-1])
        if not _inside(path, follow=event not in ('os.remove', 'os.rmdir')):
            _stop('%s %s' % (event, path))
    elif event in ('os.rename', 'os.link', 'os.symlink'):
        if not _inside(_at(args[1], args[-1]), follow=False) or \
                (event == 'os.rename' and not _inside(_at(args[0], args[-2]), follow=False)):
            _stop('%s %s -> %s' % (event, args[0], args[1]))
    elif event == 'sqlite3.connect':
        name = os.fsdecode(args[0]) if isinstance(args[0], bytes) else str(args[0])
        if name.startswith('file:'):
            from urllib.parse import unquote, urlsplit
            path = unquote(urlsplit(name).path)
            name = path.lstrip('/') if os.name == 'nt' else path
        if name not in ('', ':memory:') and not _inside(name) and not name.endswith('claude-memory-template.db'):
            _stop('opened the database %s' % name)
    elif event in ('socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr', 'socket.sendto'):
        _stop('network: %s %s' % (event, args[1:] if event == 'socket.connect' else args))
    elif event == 'urllib.Request' and not str(args[0]).startswith('file:'):
        _stop('network: %s' % args[0])
    elif event in ('winreg.SetValue', 'winreg.CreateKey', 'winreg.DeleteKey', 'winreg.DeleteValue'):
        _stop('registry: %s' % event)


if ROOT:
    sys.addaudithook(hook)
