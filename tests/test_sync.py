# -*- coding: utf-8 -*-
"""Two machines, one memory. A folder stands in for Drive; the scenes are played with a stand-in for rclone and, if this
machine has rclone, once more with the real one, whose remote is then that folder. Nothing leaves this computer."""
import json
import os
import shutil
import sqlite3
import sys

import harness as h

SQL = sqlite3.connect
one = lambda m, sql, *a: (m.rows(sql, *a) or [(None,)])[0][0]                                                # noqa: E731


def machine(name, drive, real):
    m = h.Home(name).put_memory()
    m.env['FAKE_DRIVE'] = drive
    if real:
        # rclone itself, with a remote `gdrive` that is an alias for a folder
        m.env.update(RCLONE_CONFIG_GDRIVE_TYPE='alias', RCLONE_CONFIG_GDRIVE_REMOTE=drive.replace('\\', '/'),
                     RCLONE_CONFIG=os.path.join(m.base, 'rclone.conf'))
        open(m.env['RCLONE_CONFIG'], 'w').close()
        m.env['PATH'] = os.path.dirname(h.RCLONE) + os.pathsep + m.env['PATH']
    else:
        m.stand_in('rclone')
    m.do = lambda *x, **e: m.run([sys.executable, os.path.join(h.SRC, x[0])] + list(x[1:]), **e)
    m.sync = lambda *x, **e: m.do('claude_drive_sync.py', *x, **e)
    m.learn = lambda *lessons: m.do('claude_crystallizer.py', 'crystallize', '--file', m.write_json(
        's.json', {'summary': 'a day', 'lessons': list(lessons)}))
    m.status = lambda name: one(m, 'SELECT status FROM shards WHERE canonical_name = ? ORDER BY version DESC', name)
    m.text = lambda name: one(m, 'SELECT summary FROM shards WHERE canonical_name = ?', name)
    return m


def play(real):
    tag = ' (rclone)' if real else ''
    kind = 'real' if real else 'played'
    drive = os.path.join(h.ROOT, 'drive-' + kind)
    os.makedirs(drive)
    a, b = machine('north-' + kind, drive, real), machine('south-' + kind, drive, real)
    ok = lambda name, good, why='': h.check(name + tag, good, why)                                           # noqa: E731

    p = a.sync('setup')
    ok('setup finds the remote', p.returncode == 0 and 'Ready' in p.stdout, p.stdout + p.stderr)
    p = a.sync('pull')
    ok('nothing on Drive yet is no error', p.returncode == 0 and 'Nothing on Drive yet' in p.stdout, p.stdout + p.stderr)
    a.learn('The okapi gate opens left', 'Lamps need oil', 'Soup needs salt')
    a.do('claude_crm.py', 'add', 'Mirabel Quince')
    a.do('connect.py', 'link', 'lesson-soup-needs-salt', 'same_pattern', 'lesson-lamps-need-oil', 'both need a little something')
    a.do('claude_memo.py', 'send', 'Hello south', 'The gate squeaks.', '--priority', 'urgent')
    p = a.sync('push')
    ok('push', p.returncode == 0, p.stdout + p.stderr)
    b.learn('Boats need varnish')
    p = b.sync('pull')
    ok('pull brings it all to the other machine', p.returncode == 0 and b.text('lesson-the-okapi-gate-opens-left') and
       b.text('lesson-boats-need-varnish') and one(b, 'SELECT COUNT(*) FROM shard_relationships') == 1 and
       one(b, 'SELECT name FROM crm_contacts') == 'Mirabel Quince', p.stdout + p.stderr)
    ok('the four first memories are not doubled', one(b, "SELECT COUNT(*) FROM shards WHERE source_path = 'template'") == 4)
    ok('a backup was made first', len(os.listdir(os.path.join(b.memory, 'backups'))) == 1)
    ok('the word index knows the new ones', 'okapi' in b.do('recall.py', '--fast', 'the okapi gate').stdout)
    ok('the memo is unread there, not here', 'Hello south' in b.do('claude_memo.py', 'list').stdout and
       'Hello south' not in a.do('claude_memo.py', 'list').stdout and 'Hello south' in b.do('claude_primer.py', 'generate').stdout)

    # A retirement travels, both ways, and so does the way back
    b.do('shard_write.py', 'retire', 'lesson-lamps-need-oil', 'they are electric now')
    a.do('shard_write.py', 'retire', 'lesson-soup-needs-salt', 'the doctor says no')
    a.learn('Doors need locks')
    codes = [m.sync('sync').returncode for m in (b, a, b)]
    ok('retired on either machine is retired on both', codes == [0, 0, 0] and all(
        m.status(n) == 'DEPRECATED' for m in (a, b) for n in ('lesson-lamps-need-oil', 'lesson-soup-needs-salt')), codes)
    ok('and the rest is active on both', all(m.status(n) == 'ACTIVE' for m in (a, b) for n in (
        'lesson-the-okapi-gate-opens-left', 'lesson-boats-need-varnish', 'lesson-doors-need-locks')))
    a.do('shard_write.py', 'restore', 'lesson-lamps-need-oil')      # the text is the same: only the status and time differ
    codes = [m.sync('sync').returncode for m in (a, b)]
    ok('brought back on one is back on both', codes == [0, 0] and b.status('lesson-lamps-need-oil') == 'ACTIVE' and
       'lamps' in b.do('recall.py', '--fast', 'lamps').stdout)
    b.do('claude_crm.py', 'update', 'Mirabel Quince', '--trust', '0.9')
    codes = [m.sync('sync').returncode for m in (b, a)]
    ok('so is a change of trust, which is no text either', one(a, 'SELECT trust_level FROM crm_contacts') == 0.9, codes)

    # A view changes on one machine
    a.learn('The okapi gate opens right')
    a.do('connect.py', 'change', 'lesson-the-okapi-gate-opens-left', 'wrong', 'lesson-the-okapi-gate-opens-right', 'misread the plan')
    a.sync('sync'), b.sync('sync')
    ok('a changed view arrives with its story', 'NO LONGER HELD' in b.do('recall.py', '--fast', 'the okapi gate').stdout)

    # Both change the same memory
    def reword(m, text):
        code = ("import sys, memory_schema as s, shard_write as w, paths; c = s.connect(paths.DB_PATH); "
                "i = c.execute(\"SELECT shard_id FROM shards WHERE canonical_name = 'lesson-doors-need-locks'\").fetchone()[0]; "
                "w.update_shard_content(c, i, summary=sys.argv[1], writer='t'); c.commit()")
        return m.run([sys.executable, '-c', code, text], PYTHONPATH=m.env['PYTHONPATH'] + os.pathsep + h.SRC)
    b.sync('sync'), a.sync('sync')
    reword(a, 'Doors need locks and hinges')
    reword(b, 'Doors need locks and handles')
    a.sync('sync')
    p = b.sync('sync')
    ok('both changed it: yours stays, theirs is kept beside it', p.returncode == 0 and
       b.text('lesson-doors-need-locks') == 'Doors need locks and handles' and 'decide with' in p.stdout, p.stdout + p.stderr)
    p = b.sync('conflicts')
    cid = p.stdout.split()[0]
    ok('conflicts shows both versions', 'hinges' in p.stdout and 'handles' in p.stdout and cid.startswith('conflict-'), p.stdout)
    before = one(b, 'SELECT COUNT(*) FROM merge_conflicts')
    b.do('claude_drive_sync.py', 'pull'), a.sync('pull')
    ok('the same disagreement is written down once', one(b, 'SELECT COUNT(*) FROM merge_conflicts') == before)
    p = b.sync('resolve', cid, 'keep_remote')
    ok('resolve keep_remote', p.returncode == 0 and b.text('lesson-doors-need-locks') == 'Doors need locks and hinges',
       p.stdout + p.stderr)
    b.sync('sync'), a.sync('sync'), b.sync('sync')
    ok('then both agree, without a new conflict', a.text('lesson-doors-need-locks') == b.text('lesson-doors-need-locks') and
       '0 open' in b.sync('conflicts').stdout, a.sync('conflicts').stdout)

    # Several changes between two syncs are still the change of one side
    for text in ('Doors need locks, hinges', 'Doors need locks, hinges, paint'):
        reword(a, text)
    codes = [m.sync('sync').returncode for m in (a, b)]
    ok('two changes in a row on one machine are no conflict', b.text('lesson-doors-need-locks') == 'Doors need locks, hinges, paint'
       and '0 open' in b.sync('conflicts').stdout, codes)
    # Bookkeeping on both sides: nobody has to decide about that
    a.do('connect.py', 'link', 'lesson-doors-need-locks', 'because_of', 'lesson-boats-need-varnish', 'both live outside')
    b.do('shard_write.py', 'retire', 'lesson-doors-need-locks', 'we have curtains now')
    codes = [m.sync('sync').returncode for m in (a, b, a)]
    marks = [json.loads(one(m, "SELECT attributes_json FROM shards WHERE canonical_name = 'lesson-doors-need-locks'")) for m in (a, b)]
    ok('marks made on both machines are joined', marks[0] == marks[1] and set(marks[0]) == {'asked_reminds_of', 'retired'} and
       a.status('lesson-doors-need-locks') == 'DEPRECATED' and '0 open' in b.sync('conflicts').stdout, (codes, marks))

    # Checkpoints, names, and the wrong moment
    a.do('claude_crystallizer.py', 'checkpoint', 'The ferry is late')
    a.sync('sync'), b.sync('sync')
    a.do('consolidate.py')
    a.sync('sync'), b.sync('sync')
    ok('a checkpoint consolidated here no longer waits there', one(
        b, 'SELECT COUNT(*) FROM session_crystallizations WHERE is_draft = 1') == 0)
    a.learn('Kites need wind'), b.learn('Kites need wind')
    codes = [m.sync('sync').returncode for m in (a, b, a)]
    ok('the same name on both machines: both memories live', codes == [0, 0, 0] and all(one(
        m, "SELECT COUNT(*) FROM shards WHERE canonical_name = 'lesson-kites-need-wind'") == 2 for m in (a, b)), codes)
    a.learn('Ice needs cold')
    a.sync('push')
    b.learn('Fire needs air')
    p = b.sync('push')
    ok('push never throws away what another machine put there', p.returncode == 0 and 'Taking that in first' in p.stdout and
       b.text('lesson-ice-needs-cold') and a.sync('pull').returncode == 0 and a.text('lesson-fire-needs-air'), p.stdout + p.stderr)
    same = "SELECT canonical_name, version, status, summary FROM shards ORDER BY 1, 4"
    ids = "SELECT shard_id, status, summary FROM shards ORDER BY 1"
    ok('in the end both hold the same', a.rows(ids) == b.rows(ids), [x for x in zip(a.rows(same), b.rows(same)) if x[0] != x[1]])
    p = a.sync('pull')
    ok('nothing new is said to be nothing new', 'Nothing new' in p.stdout or 'No differences' in p.stdout, p.stdout)
    ok('copies: weekly, monthly, milestone', all(a.sync(*x).returncode == 0 for x in (['weekly'], ['monthly'], ['milestone', 'spring'])))
    p = a.sync('list')
    ok('list shows them', p.stdout.count('20') >= 3 and 'none' not in p.stdout, p.stdout + p.stderr)
    month = [x for x in p.stdout.split('\n') if x.startswith('archives')][0].split()[1]
    n = one(a, 'SELECT COUNT(*) FROM shards')
    a.learn('A mistake to be undone')
    p = a.sync('restore', month)
    ok('restore puts a copy back', p.returncode == 0 and one(a, 'SELECT COUNT(*) FROM shards') == n, p.stdout + p.stderr)
    return a, b, drive


a, b, drive = play(False)
if h.RCLONE:
    play(True)
else:
    h.skip('the same scenes with the real rclone', 'it is not installed here')

# --- things that go wrong
before = b.rows('SELECT shard_id, status, summary FROM shards ORDER BY 1')
p = b.sync('push', FAKE_RCLONE='offline')
h.check('no connection is not "nothing on Drive": it stops and uploads nothing', p.returncode == 1 and 'no such host' in p.stderr,
        p.stdout + p.stderr)
current = os.path.join(drive, 'ClaudeTyl', 'Memory', 'current')
whole = os.path.join(current, 'claude-memory.db')
shutil.copyfile(whole, whole + '.good')
with open(whole, 'r+b') as fh:
    fh.truncate(os.path.getsize(whole) // 3)
with open(os.path.join(current, 'sync-manifest.json'), 'w', encoding='utf-8') as fh:
    json.dump({'db_checksum': 'other'}, fh)
p = b.sync('pull')
h.check('a damaged copy on Drive is refused', p.returncode == 1 and 'not changed' in p.stderr, p.stdout + p.stderr)
c = SQL(whole + '.good')
c.execute("UPDATE metadata SET value = '99.0' WHERE key = 'schema_version'")
c.commit()
c.close()
shutil.copyfile(whole + '.good', whole)
p = b.sync('pull')
h.check('a copy from a newer release is refused, with advice', p.returncode == 1 and 'Update this machine first' in p.stderr,
        p.stdout + p.stderr)
h.check('none of this touched the memory', b.rows('SELECT shard_id, status, summary FROM shards ORDER BY 1') == before)

# --- a memory of release 3.1 is still on Drive; a new machine joins
os.remove(whole), os.remove(os.path.join(current, 'sync-manifest.json'))
with open(os.path.join(h.TESTS, 'fixtures', 'release-3.1.sql'), encoding='utf-8') as fh:
    c = SQL(whole)
    c.executescript(fh.read())
c.execute("UPDATE shards SET full_content = 'I am the soul of an okapi keeper.', prev_content_hash = 'x', updated_at = "
          "datetime('now') WHERE canonical_name = 'claude-soul'")
c.commit()
c.close()
n = machine('newcomer', drive, False)
p = n.sync('pull')
h.check('an old copy on Drive is brought up to date on the way', p.returncode == 0 and 'older release' in p.stdout, p.stdout + p.stderr)
h.check('the grown soul wins over the blank one', 'okapi keeper' in n.do('claude_memory_init.py', 'soul').stdout and
        'okapi keeper' in n.do('claude_primer.py', 'generate').stdout and one(
            n, "SELECT COUNT(*) FROM shards WHERE canonical_name = 'claude-soul' AND status = 'ACTIVE'") == 1)
h.check('that memory is healthy', n.do('claude_memory_init.py', 'status').returncode == 0, n.do('claude_memory_init.py', 'status').stdout)

# --- a vector belongs to a text: one that was made late for the old text must not come back
for m in (a, b):
    m.sync('sync')
add = ("import sys, memory_schema as s, paths; c = s.connect(paths.DB_PATH); i = c.execute(\"SELECT shard_id FROM shards WHERE "
       "canonical_name = 'lesson-boats-need-varnish'\").fetchone()[0]; c.execute('DELETE FROM embeddings WHERE shard_id = ?', (i,)); "
       "c.execute('INSERT INTO embeddings (embedding_id, shard_id, vector, computed_at) VALUES (?,?,?,?)', ('emb_' + i, i, "
       "sys.argv[1].encode(), s.now())); c.commit()")
code = ("import sys, memory_schema as s, shard_write as w, paths; c = s.connect(paths.DB_PATH); i = c.execute(\"SELECT shard_id "
        "FROM shards WHERE canonical_name = 'lesson-boats-need-varnish'\").fetchone()[0]; w.update_shard_content(c, i, "
        "summary='Boats need varnish and paint', writer='t'); c.commit()")
src = lambda m: m.env['PYTHONPATH'] + os.pathsep + h.SRC  # noqa: E731
vector = lambda m: one(m, "SELECT vector FROM embeddings JOIN shards USING (shard_id) WHERE canonical_name = "              # noqa: E731
                          "'lesson-boats-need-varnish'")
b.run([sys.executable, '-c', code], PYTHONPATH=src(b))
a.run([sys.executable, '-c', add, 'made late for the old text'], PYTHONPATH=src(a))
a.sync('push'), b.sync('pull')
h.check('the late vector of the old text is not taken', b.text('lesson-boats-need-varnish') == 'Boats need varnish and paint' and
        vector(b) is None, vector(b))
b.run([sys.executable, '-c', add, 'made for the new text'], PYTHONPATH=src(b))
b.sync('push'), a.sync('pull')
h.check('the new text brings its own', a.text('lesson-boats-need-varnish') == 'Boats need varnish and paint' and
        vector(a) == b'made for the new text', vector(a))
for m in (a, b):
    m.do('claude_crystallizer.py', 'crystallize', '--file', m.write_json('p.json', {'summary': 'x', 'partner_insights': [
        'likes %s' % ('tea' if m is a else 'soup')]}))
    m.do('claude_preference_engine.py', 'record', 'Rain', 'weather', '0.5')
p = [m.sync('sync') for m in (a, b, a)]
h.check('the same person and the same preference on both machines are no quarrel', all(x.returncode == 0 and 'not taken' not in x.stdout
        for x in p) and one(a, 'SELECT COUNT(*) FROM entities') == 1, [x.stdout for x in p])

# --- the gate and the rules, on small copies
a.use()
import claude_drive_sync as ds                            # noqa: E402
import memory_schema                                      # noqa: E402
import provenance                                         # noqa: E402

OLD, NEW, count = '2026-12-01T00:00:00+00:00', '2026-12-19 00:00:00', 0


def pair(mine, theirs, base=None):
    """Two memories with the given shards (id, text, status, time, prev hash), merged. Returns (rows, stats, conflicts)."""
    global count
    count += 1
    files = [os.path.join(h.ROOT, 'pair-%d-%s.db' % (count, s)) for s in 'mt']
    for path, rows in zip(files, (mine, theirs)):
        c = SQL(path)
        memory_schema.create(c)
        for sid, text, status, at, prev in rows:
            c.execute("INSERT INTO shards (shard_id, canonical_name, shard_type, summary, full_content, attributes_json, status, "
                      "created_at, updated_at, content_hash, prev_content_hash) VALUES (?,?,'LESSON',?,?,'{}',?,?,?,?,?)",
                      (sid, 'n-' + sid, text, text, status, OLD, at, provenance.hash_values((text, text, '{}')), prev))
        c.commit()
        c.close()
    stats = ds.merge_databases(*files, base=base)
    c = SQL(files[0])
    out = {r[0]: r[1:] for r in c.execute('SELECT shard_id, summary, status FROM shards')}
    n = c.execute('SELECT COUNT(*) FROM merge_conflicts').fetchone()[0]
    c.close()
    return out, stats, n, files


A, D, X = 'ACTIVE', 'DEPRECATED', provenance.hash_values
hash_of = lambda t: X((t, t, '{}'))                       # noqa: E731
for name, m, t, want, conflicts in (
        ('retired later, there', ('t', A, OLD, None), ('t', D, NEW, None), ('t', D), 0),
        ('retired later, here', ('t', D, NEW, None), ('t', A, OLD, None), ('t', D), 0),
        ('equal times decide nothing', ('t', A, NEW, None), ('t', D, NEW, None), ('t', A), 0),
        ('they went on from mine', ('t', A, NEW, None), ('u', A, OLD, hash_of('t')), ('u', A), 0),
        ('I went on from theirs', ('u', A, OLD, hash_of('t')), ('t', A, NEW, None), ('u', A), 0),
        ('no history: the later one', ('t', A, OLD, None), ('u', A, NEW, None), ('u', A), 0),
        ('no history, same time: the longer one', ('t', A, NEW, None), ('t and u', A, NEW, None), ('t and u', A), 0),
        ('both changed it', ('t', A, OLD, 'x'), ('u', A, NEW, 'y'), ('t', A), 1),
        ('each claims to come from the other', ('t', A, OLD, hash_of('u')), ('u', A, NEW, hash_of('t')), ('t', A), 1)):
    out, stats, n, _ = pair([('s',) + m], [('s',) + t])
    h.check('rule: %s' % name, out['s'] == want and n == conflicts, (out, n))
for name, m, t, base, want, conflicts in (
        ('they changed it twice, I not at all', ('t', A, OLD, None), ('v', A, NEW, 'u'), 't', 'v', 0),
        ('I changed it twice, they not at all', ('v', A, OLD, 'u'), ('t', A, NEW, None), 't', 'v', 0),
        ('both changed it since the last sync', ('u', A, OLD, 'x'), ('v', A, NEW, 'y'), 't', 'u', 1),
        ('both, and one of them without a stamp', ('u', A, OLD, None), ('v', A, NEW, None), 't', 'u', 1)):
    out, stats, n, _ = pair([('s',) + m], [('s',) + t], {'shards': {'s': hash_of(base)}})
    h.check('rule: %s' % name, out['s'] == (want, A) and n == conflicts, (out, n))
_, stats, _, (merged, remote) = pair([('s', 't', A, OLD, None)], [('q', 'v', A, OLD, None), ('r', 'w', A, OLD, None)])
local = merged + '.before'
c = SQL(local)
memory_schema.create(c)
c.close()
h.check('the gate lets a complete merge pass', h.quiet(ds.check_merge, merged, merged, remote, stats) == (None, ''))
c = SQL(merged)
c.execute("DELETE FROM shards WHERE shard_id = 'r'")
c.commit()
c.close()
h.check('the gate stops a merge that lost a row', 'would be lost' in h.raises(ds.SyncError, ds.check_merge, merged, merged, remote, stats))
h.check('the gate stops rows from nowhere', 'from nowhere' in h.raises(ds.SyncError, ds.check_merge, merged, local, local, stats))
with open(remote, 'r+b') as fh:
    fh.truncate(os.path.getsize(remote) // 3)
h.check('the gate does not certify what it cannot read', h.raises(ds.SyncError, ds.check_merge, merged, merged, remote, stats))
h.check('timestamps in both spellings sort by time', ds.instant('2026-01-02 03:04:05') > ds.instant('2026-01-02T03:04:04+00:00')
        and ds.instant('2026-01-02T03:04:05Z') == ds.instant('2026-01-02 03:04:05'))
h.done()
