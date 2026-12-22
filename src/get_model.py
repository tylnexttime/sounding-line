#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""get_model.py -- fetch the language model that lets recall search by meaning. Once; about 91 MB.

    ct get_model.py               fetch it, check it, store it
    ct get_model.py --check       is it here and undamaged? (exit code 0 = yes)
    ct get_model.py --from DIR    take the two files from a folder instead (a machine without internet)

From: https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 (Apache 2.0), at one fixed revision.
To:   <memory home>/models/all-MiniLM-L6-v2/
Each file must have the SHA-256 written below, or it is thrown away. After this, nothing is sent or fetched: the model
runs on your own processor. Uses only Python's standard library.
"""
import argparse
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

import paths

REVISION = '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'
BASE_URL = 'https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/%s/' % REVISION
# name here: (path in the repository, bytes, SHA-256)
FILES = {
    'tokenizer.json': ('tokenizer.json', 466247, 'be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037'),
    'model.onnx': ('onnx/model.onnx', 90405214, '6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452'),
}


class BadFile(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def missing(folder):
    """The names of the files that are absent or damaged."""
    return [n for n, (_, size, digest) in FILES.items()
            if not os.path.isfile(os.path.join(folder, n)) or os.path.getsize(os.path.join(folder, n)) != size
            or sha256(os.path.join(folder, n)) != digest]


def fetch(name, base_url, folder, say=print):
    remote, size, digest = FILES[name]
    target = os.path.join(folder, name)
    part = target + '.part'
    os.makedirs(folder, exist_ok=True)
    request = urllib.request.Request(base_url.rstrip('/') + '/' + remote, headers={'User-Agent': 'sounding-line-get-model'})
    try:
        done, shown = 0, 0
        with urllib.request.urlopen(request, timeout=60) as source, open(part, 'wb') as out:
            for block in iter(lambda: source.read(1 << 18), b''):
                done += len(block)
                if done > size:
                    raise BadFile('%s is larger than expected' % name)
                out.write(block)
                if done - shown >= 20 << 20:
                    shown = done
                    say('  %s: %d of %d MB' % (name, done >> 20, size >> 20))
        if done != size or sha256(part) != digest:
            raise BadFile('%s does not have the expected SHA-256; it was thrown away' % name)
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)


def get_model(folder=None, base_url=BASE_URL, say=print):
    folder = folder or paths.MODEL_DIR
    todo = missing(folder)
    for name in todo:
        say('fetching %s (%.1f MB)' % (name, FILES[name][1] / 1e6))
        fetch(name, base_url, folder, say)
    say('the model is ready: %s' % folder if todo else 'the model is already here: %s' % folder)


def main(argv):
    paths.utf8_console()
    p = argparse.ArgumentParser(prog='ct get_model.py', description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--check', action='store_true')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--from', dest='source', metavar='DIR',
                   help='a folder with the files laid out as in the repository: tokenizer.json and onnx/model.onnx')
    g.add_argument('--base-url', default=BASE_URL, help='a mirror; the SHA-256 is checked all the same')
    a = p.parse_args(argv)
    if a.check:
        bad = missing(paths.MODEL_DIR)
        print('missing or damaged: %s' % ', '.join(bad) if bad else 'the model is here and undamaged')
        return 1 if bad else 0
    try:
        get_model(base_url=Path(os.path.abspath(a.source)).as_uri() if a.source else a.base_url)
        return 0
    except (OSError, BadFile, ValueError) as exc:           # urllib's errors are OSErrors
        print('get_model: %s. Nothing was stored. Until the model is here, recall searches by words only.' % exc,
              file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
