#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_dreamer.py -- sleep for a memory.

    ct claude_dreamer.py dream [--model NAME] [--world "a place"] [--dry-run]     all four phases
    ct claude_dreamer.py nrem | rem | shy | tmr                                   one phase
    ct claude_dreamer.py status

NREM  the librarian  links the memories of the last two days to the ones that mean nearly the same
REM   the artist     asks Claude what two unrelated memories have in common; an answer becomes a DREAM memory
SHY   the gardener   lets unimportant memories fade into one sentence. PAUSED unless CLAUDETYL_GARDENER=1: nothing has
                     shown that hiding memories improves recall
TMR   the cue        gives extra weight to what you ask for: lines in <memory home>/dream-cues.txt, and urgent memos

A dream is a guess. It takes no place in recall until you kept it on waking: ct dream_review.py show

REM and TMR call the `claude` command, about 12 calls plus one for each cue, on your own account. --dry-run makes no
call and writes nothing.

DREAM WORLDS. --world, or CLAUDETYL_DREAM_WORLD, or one line in <memory home>/edge/dream-world.txt (used up after one
night) sets every second dream in that place. Such a dream says so in its name, its text and its attributes: a setting
is never something that happened.
"""
import argparse
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import embed_missing
import fast_encoder
import memory_schema
import memory_scoring
import paths
import shard_write
from memory_schema import now

NREM_LOOKBACK_HOURS, NREM_SIMILARITY = 48, 0.6
REM_PAIRS, REM_MIN_HOUR_GAP, REM_LEAST_MEMORIES = 12, 24, 10
TMR_SIMILARITY, TMR_BOOST = 0.4, 0.15
SHY_SHARE, SHY_LEAST_MEMORIES = 0.05, 50
PARALLEL_CALLS = 4
# On 12 fixed pairs, with one judge, opus gave the best connections and haiku was worse and slower: a hint, no proof.
MODEL = {'rem': 'opus', 'tmr': 'opus', 'shy': 'sonnet'}
TIMEOUT_S = 90                                            # per attempt; a normal call takes 5 to 15 s
WAIT_BEFORE_RETRY_S = (5, 20)
# A failed call is not an insight and not a gist. Every phase asks is_failure() before it uses an answer.
FAILURE = ('[CLI ERROR', '[CLI TIMEOUT', '[CLI EXCEPTION', '[NO LLM', '[SDK ERROR', '[ERROR')
# Without them a dream would load your CLAUDE.md, hooks, tools and MCP servers. Used if your `claude` knows them.
LEAN_FLAGS = (['--safe-mode'], ['--tools', ''], ['--strict-mcp-config'], ['--no-session-persistence'])

REM_SYSTEM = """You are a dreaming mind: an AI memory system in its sleep cycle.
Your task: find unexpected connections between two memory fragments.
Think like a dreaming brain: associative, creative, unconstrained by logic.
Find the thread that connects these seemingly unrelated memories.
Be specific and insightful, not vague. If there is genuinely no interesting connection, say NO_CONNECTION and nothing else.
Keep your response to 2-4 sentences."""
WORLD_SYSTEM = """Tonight this dream takes place in: %s. Let what happened in the memories happen there, with its light, its sounds and its rules. The setting is scenery: do not claim it is where the memories really took place, and still say plainly what the two memories have in common, or NO_CONNECTION."""
TMR_SYSTEM = """You are a dreaming mind focused on a specific theme.
Connect these memories to the given cue. What insight emerges?
Be specific and actionable. 2-3 sentences."""
SHY_SYSTEM = """Compress this memory into a single sentence that preserves the core insight or fact.
Return ONLY that sentence."""


def is_failure(text):
    return not (text or '').strip() or text.lstrip().startswith(FAILURE)


class DreamLLM:
    """One question to Claude at a time, through the `claude` command, with retries and an honest count."""

    def __init__(self, dry_run=False, model=None):
        self.dry_run, self.model = dry_run, model
        self.calls = self.ok = self.failed = self.retries = 0
        self.models, self.failures, self.lock = {}, [], threading.Lock()
        self.binary, self.lean = None, []
        if not dry_run:
            self._find_claude()

    def _find_claude(self):
        """The installed `claude`. A scheduled task often has a short PATH, so its usual place is tried as well."""
        self.binary = shutil.which('claude') or shutil.which(
            'claude', path=os.path.join(os.path.expanduser('~'), '.local', 'bin'))
        if not self.binary:
            print('  The `claude` command was not found: no dreams that need it tonight.')
            return
        try:
            _, text, _ = run([self.binary, '--help'], '', 30)
            self.lean = [f for f in LEAN_FLAGS if f[0] in text]
        except (OSError, subprocess.TimeoutExpired) as exc:
            print('  `claude --help` failed: %s' % exc)

    def available(self):
        return self.dry_run or bool(self.binary)

    def generate(self, prompt, system, phase):
        """(answer, model). After three failed attempts the answer is a failure marker: ask is_failure()."""
        model = self.model or MODEL[phase]
        with self.lock:
            self.calls += 1
            self.models[model] = self.models.get(model, 0) + 1
        if self.dry_run:
            return '[DRY RUN]', model
        text = '[NO LLM]'
        for attempt in range(1 + len(WAIT_BEFORE_RETRY_S)):
            if attempt:
                time.sleep(WAIT_BEFORE_RETRY_S[attempt - 1])
                with self.lock:
                    self.retries += 1
            text = self._ask(prompt, system, model)
            if not is_failure(text):
                with self.lock:
                    self.ok += 1
                return text, model
        with self.lock:
            self.failed += 1
            self.failures.append({'phase': phase, 'model': model, 'error': text[:160]})
        return text, model

    def _ask(self, prompt, system, model):
        if self.binary.lower().endswith(('.cmd', '.bat')):
            # A batch file is run by cmd.exe, which ends the command line at the first line break and gives " % & and
            # others a meaning. The rest of the instructions would be lost without any error.
            system = ' '.join(''.join(' ' if c in '\r\n"%^&|<>!' else c for c in system).split())
        cmd = [self.binary, '--print', '--model', model, '--system-prompt', system, '--max-turns', '1']
        try:
            code, out, err = run(cmd + [x for f in self.lean for x in f], prompt, TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return '[CLI TIMEOUT after %d s]' % TIMEOUT_S
        except OSError as exc:
            return '[CLI EXCEPTION: %s]' % exc
        out = out.strip()
        if code == 0 and out and not out.startswith('API Error'):
            return out
        return '[CLI ERROR: %s]' % (err.strip()[:200] or out[:200] or 'exit code %s' % code)

    def summary(self):
        return '%d calls (%s): %d ok, %d failed, %d retries' % (
            self.calls, ', '.join('%s %d' % kv for kv in sorted(self.models.items())) or 'none', self.ok, self.failed,
            self.retries)


def run(cmd, text, timeout):
    """(exit code, stdout, stderr). On a timeout the whole process tree is ended: on Windows, killing only the child
    leaves its children holding the pipes, and the wait never ends."""
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}           # allow a call from inside Claude Code
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                         encoding='utf-8', errors='replace', **({} if os.name == 'nt' else {'start_new_session': True}))
    try:
        out, err = p.communicate(text, timeout=timeout)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True)
        else:
            import signal
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                p.kill()
        try:
            p.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            pass
        raise


class Meaning:
    """Which memories are close in meaning to a text? Exact, over the stored vectors.

    Without the model there is no answer, and no substitute: a word search cannot tell 0.6 from 0.2, and links made that
    way are close to random. So the phases that need this do nothing then, and say so."""

    def __init__(self, conn):
        self.conn, self.ids, self.matrix = conn, [], None
        self.encode, self.note = fast_encoder.get_encoder()

    def _load(self):
        import numpy as np
        rows = self.conn.execute("SELECT e.shard_id, e.vector FROM embeddings e JOIN shards s ON s.shard_id = e.shard_id "
                                 "WHERE s.status = 'ACTIVE' AND NOT " + memory_schema.UNTOUCHED).fetchall()
        rows = [r for r in rows if len(r[1]) == 4 * fast_encoder.DIM]
        self.ids = [r[0] for r in rows]
        m = np.frombuffer(b''.join(r[1] for r in rows), dtype=np.float32).reshape(len(rows), fast_encoder.DIM)
        self.matrix = m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-8)

    def similar(self, text, k, threshold):
        """[(shard_id, cosine)], closest first, none below the threshold."""
        if self.matrix is None:
            self._load()
        if not self.ids:
            return []
        scores = self.matrix @ self.encode(text)
        return [(self.ids[i], float(scores[i])) for i in (-scores).argsort()[:k] if scores[i] >= threshold]


def raise_weight(conn, shard_id, by):
    conn.execute('UPDATE shards SET centrality_score = MIN(1.0, COALESCE(centrality_score, 0.0) + ?) WHERE shard_id = ?',
                 (by, shard_id))


# ---------------------------------------------------------------------- the four phases

def phase_nrem(conn, meaning, dry_run=False):
    since = (datetime.now(timezone.utc) - timedelta(hours=NREM_LOOKBACK_HOURS)).isoformat()
    recent = conn.execute("SELECT shard_id, canonical_name, summary FROM shards WHERE status = 'ACTIVE' AND NOT " +
                          memory_schema.UNTOUCHED + " AND "
                          "MAX(replace(updated_at,' ','T'), replace(created_at,' ','T')) >= ?", (since,)).fetchall()
    stats = {'reviewed': len(recent), 'links': 0}
    if meaning.encode is None:
        print('  NREM does nothing: %s' % meaning.note)
        return dict(stats, skipped=meaning.note)
    for sid, name, summary in recent:
        known = {r[0] for r in conn.execute(
            'SELECT target_shard_id FROM shard_relationships WHERE source_shard_id = ? UNION '
            'SELECT source_shard_id FROM shard_relationships WHERE target_shard_id = ?', (sid, sid))} | {sid}
        made = 0
        for other, value in meaning.similar('%s %s' % (name, summary or ''), 15, NREM_SIMILARITY):
            if other in known:
                continue
            made += 1
            if not dry_run:
                conn.execute('INSERT INTO shard_relationships (relationship_id, source_shard_id, target_shard_id, '
                             "relation_type, forward_description, forward_intensity, source_path) VALUES (?,?,?,"
                             "'DREAM_LINK',?,?,'claude-dreamer')",
                             (str(uuid.uuid4()), sid, other, 'dream-linked (similarity=%.3f)' % value,
                              min(100, int(value * 100))))
        if made and not dry_run:
            raise_weight(conn, sid, min(0.05 * made, 0.15))
        stats['links'] += made
    conn.commit()
    print('  %d links between %d recent memories and older ones.' % (stats['links'], len(recent)))
    return stats


def choose_pairs(shards, count):
    """Pairs of different kinds, from different days, one important and one not: mostly, not always."""
    def date(s):
        return memory_scoring.parse(s['last_seen']) or memory_scoring.parse(s['created_at'])
    pairs = []
    for _ in range(count * 10):
        if len(pairs) == count:
            break
        a, b = random.choice(shards), random.choice(shards)
        if a['shard_id'] == b['shard_id'] or (a['shard_type'] == b['shard_type'] and random.random() > 0.2):
            continue
        if date(a) and date(b) and abs((date(a) - date(b)).total_seconds()) < REM_MIN_HOUR_GAP * 3600 \
                and random.random() > 0.3:
            continue
        weight = [0.5 if s['centrality_score'] is None else s['centrality_score'] for s in (a, b)]
        if abs(weight[0] - weight[1]) < 0.2 and random.random() > 0.5:
            continue
        pairs.append((a, b))
    return pairs


def phase_rem(conn, meaning, llm, world='', dry_run=False):
    cur = conn.execute("SELECT shard_id, canonical_name, shard_type, summary, centrality_score, created_at, last_seen "
                       "FROM shards WHERE status = 'ACTIVE' AND NOT " + memory_schema.UNTOUCHED)
    cols = [d[0] for d in cur.description]
    shards = [s for s in (dict(zip(cols, r)) for r in cur) if not (s['shard_type'] == 'DREAM' and is_failure(s['summary']))]
    if len(shards) < REM_LEAST_MEMORIES:
        print('  REM does nothing: %d memories are too few to dream about, it needs %d.' % (len(shards), REM_LEAST_MEMORIES))
        return {'pairs': 0, 'dreams': 0}
    if not llm.available():
        return {'pairs': 0, 'dreams': 0, 'skipped': 'no claude command'}
    pairs = choose_pairs(shards, REM_PAIRS)
    text_of = lambda s: '[%s] %s: %s' % (s['shard_type'], s['canonical_name'], s['summary'] or '')            # noqa: E731

    def ask(n):
        a, b = pairs[n]
        place = world if n % 2 else ''
        answer, model = llm.generate(
            'Memory Fragment A:\n%s\n\nMemory Fragment B:\n%s\n\nWhat unexpected connection or insight emerges from '
            'juxtaposing these two memories?' % (text_of(a), text_of(b)),
            REM_SYSTEM + ('\n' + WORLD_SYSTEM % place if place else ''), 'rem')
        return n, place, answer, model

    answers, crashed = [], 0
    with ThreadPoolExecutor(PARALLEL_CALLS) as pool:      # the calls run side by side; the writing below does not
        for job in as_completed([pool.submit(ask, n) for n in range(len(pairs))]):
            try:
                answers.append(job.result())
            except Exception as exc:                       # noqa: BLE001  one lost dream must not cost the others
                crashed += 1
                print('  a dream was lost: %s: %s' % (type(exc).__name__, exc))
    stats = {'pairs': len(pairs), 'dreams': 0, 'no_connection': 0, 'failed': crashed, 'dry_run': 0, 'names': []}
    for n, place, answer, model in sorted(answers):
        a, b = pairs[n]
        if answer == '[DRY RUN]':
            stats['dry_run'] += 1
        elif is_failure(answer):                          # asked before NO_CONNECTION: a failure is not a considered no
            stats['failed'] += 1
            print('  failed (%s): %s' % (model, answer[:100]))
        elif 'NO_CONNECTION' in answer:
            stats['no_connection'] += 1
        elif not dry_run:
            try:
                name, sid = write_dream(conn, a, b, text_of(a), text_of(b), answer, model, place)
            except shard_write.SecretInWriteRefused as exc:
                stats['failed'] += 1
                print('  not written: %s' % exc)
                continue
            if meaning.encode is not None:
                embed_missing.store(conn, sid, meaning.encode(answer))
            conn.commit()
            stats['dreams'] += 1
            stats['names'].append(name)
            print('  %s: %s' % (name, ' '.join(answer.split())[:120]))
    print('  %d pairs: %d dreams, %d without a connection, %d failed%s.' % (
        stats['pairs'], stats['dreams'], stats['no_connection'], stats['failed'],
        ', %d only rehearsed' % stats['dry_run'] if stats['dry_run'] else ''))
    return stats


def write_dream(conn, a, b, a_text, b_text, answer, model, place):
    label = lambda t: ''.join(c if c.isalnum() else '-' for c in t.lower()).strip('-')                       # noqa: E731
    name = 'dream-%s%s-x-%s' % ('in-%s-' % label(place)[:24].strip('-') if place else '',
                                label(a['canonical_name'])[:20], label(b['canonical_name'])[:20])
    if place:
        answer = '[A dream set in: %s] %s' % (place, answer)
    ids = [a['shard_id'], b['shard_id']]
    # 1 = about waking memories; one deeper than its deepest dream otherwise.
    deepest = conn.execute("SELECT MAX(COALESCE(generation_depth, 1)) FROM shards WHERE shard_type = 'DREAM' AND "
                           'shard_id IN (?,?)', ids).fetchone()[0] or 0
    if conn.execute('SELECT 1 FROM shards WHERE canonical_name = ?', (name,)).fetchone():
        name += '-' + uuid.uuid4().hex[:6]                # the same two memories were dreamt about before
    attrs = {'source_shards': ids, 'model_used': model, 'dream_type': 'recombination', 'generated_at': now()}
    if place:
        attrs['world'] = place
    sid = shard_write.insert_shard(
        conn, canonical_name=name, shard_type='DREAM', subtype='recombination', summary=answer[:500],
        full_content='Source A: %s\nSource B: %s\n\nDream insight: %s' % (a_text, b_text, answer), attributes=attrs,
        writer='claude_dreamer.py', source_path='claude-dreamer', source_date=now()[:10], first_seen=now()[:10],
        last_seen=now(), generation_depth=1 + deepest, federation='fed-claude-journal')
    return name, sid


def phase_shy(conn, llm, dry_run=False):
    total = conn.execute("SELECT COUNT(*) FROM shards WHERE status = 'ACTIVE'").fetchone()[0]
    stats = {'faded': 0, 'total': total}
    if os.environ.get('CLAUDETYL_GARDENER', '').strip().lower() not in ('1', 'true', 'yes'):
        print('  SHY is paused (CLAUDETYL_GARDENER is not set): nothing fades.')
        return dict(stats, refused='paused')
    if total < SHY_LEAST_MEMORIES or not llm.available():
        print('  SHY does nothing: %s.' % ('%d memories are too few' % total if total < SHY_LEAST_MEMORIES else
                                           'it cannot write gists without the `claude` command'))
        return dict(stats, refused='too few memories or no claude command')
    if not dry_run:
        memory_scoring.score(conn, paths.bench_id())      # measure right before acting on it, not on some schedule
    found, why = memory_scoring.fade_candidates(conn, paths.bench_id(), budget=max(1, int(total * SHY_SHARE)))
    print('  May fade: %s.' % why)
    for c in found:
        row = conn.execute('SELECT summary, full_content FROM shards WHERE shard_id = ?', (c['shard_id'],)).fetchone()
        text = '\n'.join(t.strip() for t in row if (t or '').strip())[:4000]
        if dry_run or not text:
            print('  %s: %s' % (c['name'], 'would fade' if text else 'kept, there is no text to compress'))
            continue
        # The memory itself, not only its name: from a name alone a model invents the rest.
        gist, _ = llm.generate('Memory to compress:\n[%s] %s\n%s' % (c['type'], c['name'], text), SHY_SYSTEM, 'shy')
        if is_failure(gist):                              # a memory is only ever traded for a real sentence
            print('  %s: kept, no gist (%s)' % (c['name'], gist[:80]))
            continue
        conn.execute('INSERT INTO dream_journal (entry_id, source_shard_id, gist, faded_at, original_importance, '
                     'original_name, original_type) VALUES (?,?,?,?,?,?,?)',
                     (str(uuid.uuid4()), c['shard_id'], gist, now(), c['centrality'], c['name'], c['type']))
        shard_write.update_shard_meta(conn, c['shard_id'], status='DEPRECATED', deprecated_at=now(), updated_at=now())
        conn.commit()
        stats['faded'] += 1
    print('  %d faded. Bring one back: ct shard_write.py restore NAME' % stats['faded'])
    return stats


def load_cues(conn):
    cues = []
    if os.path.exists(paths.DREAM_CUES_PATH):
        with open(paths.DREAM_CUES_PATH, encoding='utf-8-sig') as fh:
            cues = [x.strip() for x in fh if x.strip() and not x.lstrip().startswith('#')]
    since = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    return cues + ['%s: %s' % (s, b[:200]) for s, b in conn.execute(
        "SELECT subject, body FROM instance_memos WHERE priority = 'urgent' AND status = 'active' AND created_at >= ? "
        "ORDER BY created_at DESC LIMIT 5", (since,))]


def phase_tmr(conn, meaning, llm, dry_run=False):
    cues, jobs, stats = load_cues(conn), [], {'cues': 0, 'boosted': 0, 'insights': [], 'failed': 0}
    stats['cues'] = len(cues)
    if not cues:
        print('  No cues (write one per line to %s).' % paths.DREAM_CUES_PATH)
        return stats
    if meaning.encode is None:
        print('  TMR does nothing: %s' % meaning.note)
        return dict(stats, skipped=meaning.note)
    for cue in cues:
        hits = meaning.similar(cue, 10, TMR_SIMILARITY)
        print('  "%s": %d memories' % (cue[:60], len(hits)))
        for sid, value in hits:
            if not dry_run:
                raise_weight(conn, sid, TMR_BOOST * value)
            stats['boosted'] += 1
        if len(hits) >= 2 and llm.available():
            texts = ['%s: %s' % tuple(conn.execute('SELECT canonical_name, summary FROM shards WHERE shard_id = ?',
                                                   (sid,)).fetchone()) for sid, _ in random.sample(hits[:6], 2)]
            jobs.append((cue, 'Cue: %s\n\nMemory A: %s\nMemory B: %s\n\nCued insight:' % (cue, texts[0], texts[1])))
    conn.commit()
    with ThreadPoolExecutor(PARALLEL_CALLS) as pool:
        for (cue, _), (answer, model) in zip(jobs, pool.map(lambda j: llm.generate(j[1], TMR_SYSTEM, 'tmr'), jobs)):
            if answer == '[DRY RUN]':
                continue
            if is_failure(answer):
                stats['failed'] += 1
                continue
            stats['insights'].append({'cue': cue, 'insight': answer, 'model': model})
            print('  "%s": %s' % (cue[:60], ' '.join(answer.split())[:160]))
    return stats


# ---------------------------------------------------------------------- a night

def tonight_world(asked):
    """(place, where it came from). The file counts for one night, so that every night is a new choice."""
    if asked is None:
        asked = os.environ.get('CLAUDETYL_DREAM_WORLD', '')
        if not asked.strip() and os.path.exists(paths.DREAM_WORLD_PATH):
            with open(paths.DREAM_WORLD_PATH, encoding='utf-8-sig') as fh:
                line = ' '.join(fh.readline().split())[:120]
            return line, 'file' if line else ''
    return ' '.join(asked.split())[:120], ''


def dream(phases=('nrem', 'rem', 'shy', 'tmr'), dry_run=False, model=None, world=None, db_path=None, llm=None):
    """One night. Returns the report, which is also stored in dream_reports."""
    start, report = time.time(), {'started_at': now(), 'phases': list(phases), 'dry_run': dry_run}
    conn = memory_schema.connect(db_path or paths.DB_PATH)
    try:
        llm = llm or DreamLLM(dry_run, model)
        if not dry_run:
            done, left, note = embed_missing.embed_missing(conn)
            if done:
                print('  %d memories got their vector first.' % done)
        meaning = Meaning(conn)
        place, source = tonight_world(world)
        if place:
            print('  Tonight, every second dream takes place in: %s' % place)
        steps = {'nrem': lambda: phase_nrem(conn, meaning, dry_run),
                 'rem': lambda: phase_rem(conn, meaning, llm, place, dry_run),
                 'shy': lambda: phase_shy(conn, llm, dry_run), 'tmr': lambda: phase_tmr(conn, meaning, llm, dry_run)}
        for phase in phases:
            print(phase.upper())
            try:
                report[phase] = steps[phase]()
            except Exception as exc:                       # noqa: BLE001  one broken phase must not cost the others
                conn.rollback()
                traceback.print_exc()
                report.setdefault('errors', []).append('%s: %s: %s' % (phase, type(exc).__name__, exc))
        report.update(world=place, llm=llm.summary(), llm_failures=llm.failures[:20],
                      seconds=round(time.time() - start, 1))
        report['summary'] = narrative(report)
        if not dry_run:
            conn.execute(
                'INSERT INTO dream_reports (report_id, dreamed_at, model_summary, phase1_links, phase2_dreams, '
                'phase3_faded, phase4_cues, total_seconds, summary, full_report) VALUES (?,?,?,?,?,?,?,?,?,?)',
                (str(uuid.uuid4()), now(), report['llm'], report.get('nrem', {}).get('links', 0),
                 report.get('rem', {}).get('dreams', 0), report.get('shy', {}).get('faded', 0),
                 report.get('tmr', {}).get('cues', 0), report['seconds'], report['summary'], json.dumps(report)))
            conn.commit()
            if source == 'file' and report.get('rem', {}).get('dreams'):
                os.replace(paths.DREAM_WORLD_PATH, paths.DREAM_WORLD_PATH + '.last')
    finally:
        conn.close()
    print('\n%s\n(%s, %.0f s)' % (report['summary'], report['llm'], report['seconds']))
    return report


def narrative(report):
    """What happened, in sentences. Every pair is counted once, failures included."""
    out, plural = [], lambda n, word: '%d %s%s' % (n, word, '' if n == 1 else 's')                           # noqa: E731
    if 'nrem' in report:
        r = report['nrem']
        out.append('The librarian could not work: %s.' % r['skipped'] if r.get('skipped') else
                   'The librarian went through %d recent memories and made %s.' % (r['reviewed'], plural(r['links'], 'link')))
    if report.get('rem', {}).get('pairs'):
        r = report['rem']
        out.append('The artist looked at %s: %s, %d without a connection, %d failed%s.' % (
            plural(r['pairs'], 'pair'), plural(r['dreams'], 'dream'), r['no_connection'], r['failed'],
            ', %d only rehearsed' % r['dry_run'] if r['dry_run'] else ''))
    if 'shy' in report:
        out.append('The gardener is paused.' if report['shy'].get('refused') == 'paused' else
                   'The gardener let %d of %d memories fade.' % (report['shy']['faded'], report['shy']['total']))
    if report.get('tmr', {}).get('cues'):
        r = report['tmr']
        out.append('%s called up %d memories (%s, %d failed).' % (
            plural(r['cues'], 'cue').capitalize(), r['boosted'], plural(len(r['insights']), 'insight'), r['failed']))
    if report.get('errors'):
        out.append('Errors: %s.' % '; '.join(report['errors']))
    return ' '.join(out) or 'A quiet night.'


def status(conn):
    n, last = conn.execute('SELECT COUNT(*), MAX(dreamed_at) FROM dream_reports').fetchone()
    print('nights          %d, the last one %s' % (n, (last or 'never')[:16]))
    row = conn.execute('SELECT summary FROM dream_reports ORDER BY dreamed_at DESC LIMIT 1').fetchone()
    if row:
        print('                %s' % row[0])
    print('dreams          %d' % conn.execute("SELECT COUNT(*) FROM shards WHERE shard_type = 'DREAM' AND "
                                              "status = 'ACTIVE'").fetchone()[0])
    print('links           %d' % conn.execute("SELECT COUNT(*) FROM shard_relationships WHERE relation_type = "
                                              "'DREAM_LINK'").fetchone()[0])
    print('faded           %d' % conn.execute('SELECT COUNT(*) FROM dream_journal').fetchone()[0])


def main(argv):
    paths.utf8_console()
    p = argparse.ArgumentParser(prog='ct claude_dreamer.py', add_help=False, allow_abbrev=False)
    p.add_argument('-h', '--help', action='store_true')
    p.add_argument('phase', nargs='?', choices=('dream', 'nrem', 'rem', 'shy', 'tmr', 'status'))
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--model')
    p.add_argument('--world')
    a = p.parse_args(argv)
    if a.help or not a.phase:
        print(__doc__)
        return 0 if a.help else 2
    if a.phase == 'status':
        conn = memory_schema.connect(paths.DB_PATH, write=False)
        try:
            status(conn)
        finally:
            conn.close()
        return 0
    phases = ('nrem', 'rem', 'shy', 'tmr') if a.phase == 'dream' else (a.phase,)
    return 1 if dream(phases, a.dry_run, a.model, a.world).get('errors') else 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (memory_schema.NoMemory, sqlite3.Error) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
