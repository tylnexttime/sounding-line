#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""memory_nudge_hook.py -- a memory that speaks up by itself, rarely. A UserPromptSubmit hook (see install_hooks.py).

Remembering to remember is the step that fails. So every message is searched; if the better of the top two memories has
a meaning similarity of at least 0.48, the hook speaks, and otherwise it says nothing.

IT SHIPS SWITCHED OFF, because in our own memory it did not earn its place. At 91 past moments when it would have spoken,
judges who could see what happened next said it would have improved the next step 2 times, and misled 6 times; see
docs/EVIDENCE.md. Yours may be different. To find out, run experiments/reminder.py. It replays your past messages, so
nothing has to be switched on first.

The mode is one word in <memory home>/edge/nudge-mode.txt. No file = off.
  off     does nothing
  shadow  works in the background and only writes down what it would have said: shows nothing, delays nothing
  on      prints at most two one-line memories, dated; never the same one twice in a conversation
It opens the memory read-only, logs a hash of the message and never its text, and any error means silence.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

SPEAK_AT, SHOW, RRF_K = 0.48, 2, 60
NOT_A_MESSAGE = re.compile(r'^\s*(<|/|\[(SYSTEM|Request|Image)|Base directory for this skill|This session is being '
                           r'continued)|\[SYSTEM NOTIFICATION|<task-notification>|^\s*Tool loaded\.?\s*$', re.I)
STOP = frozenset("""
the and for are was were with that this from have has had you your our not but can could would should will just let
lets its it s what when where which who how why into about them they then than there here also please thanks some
any all out over get got been being did does done
""".split())


def own_words(prompt):
    """The person's words, without what the app puts in front of a quoted reply (`<!-- reply 1 -->` and `> quoted`)."""
    if re.match(r'\s*<!-- reply', prompt):
        prompt = re.sub(r'<!-- reply \d+ -->', '', prompt)
        prompt = '\n'.join(x for x in prompt.split('\n') if not x.lstrip().startswith('>'))
    return prompt.strip()


def mode(edge):
    try:
        with open(os.path.join(edge, 'nudge-mode.txt'), encoding='utf-8-sig') as fh:
            word = fh.read().strip().lower()
        return word if word in ('shadow', 'on') else 'off'
    except OSError:
        return 'off'


def offer(prompt, db_path, skip=(), encode=None):
    """(the top two memories for this message, the number the rule reads). Read-only."""
    import numpy as np

    import fast_encoder
    import fts_index
    import memory_schema
    if encode is None:
        encode, note = fast_encoder.load()                # only the fast encoder: nothing slow in front of a message
        if encode is None:
            raise RuntimeError(note)
    conn = memory_schema.connect(db_path, write=False, timeout=2)
    try:
        rows = conn.execute(
            "SELECT s.shard_id, s.canonical_name, COALESCE(s.summary,''), COALESCE(s.source_date, s.created_at, ''), "
            "e.vector FROM shards s JOIN embeddings e ON e.shard_id = s.shard_id WHERE s.status = 'ACTIVE' "
            "AND NOT (s.source_path = 'template' AND s.prev_content_hash IS NULL) "
            "AND (s.shard_type <> 'DREAM' OR (json_valid(s.attributes_json) AND "
            "     json_extract(s.attributes_json, '$.appraisal.verdict') = 'kept')) "
            "AND NOT (json_valid(s.attributes_json) AND json_extract(s.attributes_json, '$.belief.until') IS NOT NULL)"
        ).fetchall()
        rows = [r for r in rows if len(r[4]) == 4 * fast_encoder.DIM and r[0] not in skip]
        if not rows:
            return [], 0.0
        words = sorted({w for w in fts_index.words_of(prompt) if len(w) > 2 and w not in STOP})[:40]
        by_word = {}
        if words:
            hits = conn.execute('SELECT shard_id FROM search_index WHERE search_index MATCH ? ORDER BY rank LIMIT 400',
                                (fts_index.match_any(words),)).fetchall()
            by_word = {sid: n for n, (sid,) in enumerate(hits, 1)}
    finally:
        conn.close()
    m = np.frombuffer(b''.join(r[4] for r in rows), dtype=np.float32).reshape(len(rows), -1)
    similar = (m @ encode(prompt)) / (np.linalg.norm(m, axis=1) + 1e-8)
    place = np.empty(len(rows), dtype=int)
    place[np.argsort(-similar)] = np.arange(1, len(rows) + 1)
    total = [1.0 / (RRF_K + place[i]) + (1.0 / (RRF_K + by_word[r[0]]) if r[0] in by_word else 0.0)
             for i, r in enumerate(rows)]
    top = sorted(range(len(rows)), key=lambda i: -total[i])[:SHOW]
    return ([{'shard_id': rows[i][0], 'name': rows[i][1], 'summary': rows[i][2], 'date': rows[i][3][:10],
              'similarity': round(float(similar[i]), 4)} for i in top], max(float(similar[i]) for i in top))


def said_before(log, session):
    """Ids already offered in this conversation."""
    out = set()
    try:
        with open(log, encoding='utf-8') as fh:
            for row in map(json.loads, fh):
                if row.get('session') == session and row.get('speak'):
                    out.update(x['shard_id'] for x in row['would'])
    except (OSError, ValueError):
        pass
    return out


def work(prompt, session, how, edge, db_path):
    start, log, text = time.perf_counter(), os.path.join(edge, 'nudge-log.jsonl'), ''
    row = {'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'mode': how, 'session': session,
           'prompt_sha16': hashlib.sha256(prompt.encode('utf-8')).hexdigest()[:16]}
    try:
        got, best = offer(prompt, db_path, skip=said_before(log, session))
        row.update(speak=best >= SPEAK_AT, best=round(best, 4),
                   would=[{'shard_id': g['shard_id'], 'similarity': g['similarity']} for g in got])
        if row['speak']:
            text = '\n'.join(['MEMORY (unasked; may be stale or beside the point, check before relying on it):'] + [
                '- %s | %s: %s' % (g['date'], g['name'], ' '.join(g['summary'].split())[:260]) for g in got])
    except Exception as exc:                               # noqa: BLE001
        row.update(speak=False, error='%s: %s' % (type(exc).__name__, str(exc)[:160]))
    row['ms'] = round(1000 * (time.perf_counter() - start))
    os.makedirs(edge, exist_ok=True)
    with open(log, 'ab') as fh:
        fh.write((json.dumps(row) + '\n').encode('utf-8'))
    return text


def main(argv):
    try:
        import paths
        raw = sys.stdin.buffer.read().decode('utf-8', 'replace')
        data = json.loads(raw)
        how, prompt = mode(paths.EDGE_DIR), own_words(str(data.get('prompt') or ''))
        if how == 'off' or len(prompt) < 25 or NOT_A_MESSAGE.search(prompt[:400]):
            return 0
        if how == 'shadow' and '--now' not in argv:
            detached = {'creationflags': 0x00000008 | 0x08000000} if os.name == 'nt' else {'start_new_session': True}
            p = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--now'], stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **detached)
            p.stdin.write(raw.encode('utf-8'))
            p.stdin.close()
            return 0
        text = work(prompt[:4000], str(data.get('session_id') or ''), how, paths.EDGE_DIR, paths.DB_PATH)
        if text and how == 'on':
            sys.stdout.buffer.write((text + '\n').encode('utf-8'))
    except Exception:                                      # noqa: BLE001  a memory must never stand in front of a message
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
