# -*- coding: utf-8 -*-
"""Recall and changed views: what I no longer hold is found, and shown with its end and with what replaced it."""
import datetime
import sys

import harness as h

a = h.Home('library').use().put_memory()
import connect as cn                                      # noqa: E402
import fast_encoder                                       # noqa: E402
import memory_schema                                      # noqa: E402
import provenance                                         # noqa: E402
import recall_core as rc                                  # noqa: E402
import shard_write as sw                                  # noqa: E402

c = memory_schema.connect(a.db)
if h.PACKAGES:
    fast_encoder._CACHED = h.fake_encoder()


def add(name, text, day, kind='LESSON', **more):
    sid = sw.insert_shard(c, canonical_name=name, shard_type=kind, summary=text, full_content=text, writer='test',
                          created_at=day + 'T00:00:00+00:00', updated_at=day + 'T00:00:00+00:00', **more)
    if h.PACKAGES:
        import embed_missing
        embed_missing.store(c, sid, fast_encoder._CACHED[0]('%s: %s' % (name, text)))
    c.commit()
    return sid


add('okapi-first', 'The okapi gate opens to the left, so lean left when the okapi arrives.', '2026-05-01')
add('okapi-second', 'The okapi gate opens to the right; leaning left was a misread drawing.', '2026-07-01')
add('okapi-third', 'The okapi gate was rebuilt and now opens upwards.', '2026-10-01')
add('archive-shelf', 'The archive keeps its maps on the lower shelf.', '2026-06-01')
add('bread', 'Dough needs a warm corner of the kitchen.', '2026-06-02')
dream = add('dream-okapi', 'The okapi gate opens to the left in every dream of the okapi gate.', '2026-06-03', 'DREAM')


def ask(text, **more):
    return rc.recall(text, db_path=a.db, use_meaning=bool(h.PACKAGES), **more)


names = lambda out: [e['name'] for e in out['selected']]  # noqa: E731
out = ask('which way does the okapi gate open?')
h.check('it finds them, best first', set(names(out)[:3]) == {'okapi-first', 'okapi-second', 'okapi-third'}, names(out))
h.check('a dream nobody kept takes no place, and is named', 'dream-okapi' not in names(out) and
        out['dreams_left_out'] == ['dream-okapi'], out['dreams_left_out'])
h.check('unless it is asked for', 'dream-okapi' in names(ask('the okapi gate', include_dreams=True)))
sw.update_shard_content(c, dream, attributes={'appraisal': {'verdict': 'kept'}}, writer='test')
c.commit()
h.check('or was kept on waking', 'dream-okapi' in names(ask('the okapi gate')))
sw.update_shard_content(c, dream, attributes={}, writer='test')
c.commit()
h.check('whole words only: "hive" does not find "archive"', 'archive-shelf' not in names(
    rc.recall('hive', db_path=a.db, use_meaning=False)))
h.check('k limits, 0 does not', len(names(ask('the okapi gate opens', k=1))) == 1 and
        len(names(ask('the okapi gate opens in the kitchen', k=0))) >= 4)
h.check('no situation is an error that explains itself', '--situation' in h.raises(rc.RecallError, rc.recall, '  '))
h.check('a memory by name, by id, by the start of its id', all(rc.fetch(x, a.db)['canonical_name'] == 'bread' for x in (
    'bread', rc.fetch('bread', a.db)['shard_id'], rc.fetch('bread', a.db)['shard_id'][:8])))
h.check('an unknown name is an error with a hint', 'okapi-first' in h.raises(rc.RecallError, rc.fetch, 'okapi-fir', a.db))

h.check('the blank first memories of the template are not something to recall', not [n for n in names(ask(
    'soul identity welcome memory first session', k=0)) if n in ('claude-soul', 'claude-identity', 'welcome-first-session')])

if h.PACKAGES:
    fresh = add('kettle', 'The kettle sings at noon.', '2026-11-01')
    for n in range(9):
        add('which-%d' % n, 'Which one of the %d is it?' % n, '2026-11-0%d' % (n + 1))
    c.execute('DELETE FROM embeddings WHERE shard_id = ?', (fresh,))
    c.commit()
    h.check('a memory written just now, without a vector, does not lose to weak matches',
            names(ask('which kettle sings?'))[0] == 'kettle', names(ask('which kettle sings?')))
    for name in ['kettle'] + ['which-%d' % n for n in range(9)]:
        sw.retire(c, name, 'end of the scene')
    c.commit()

# --- a view changes, twice
count = c.execute("SELECT COUNT(*), SUM(status = 'ACTIVE') FROM shards").fetchone()
h.quiet(cn.change, c, 'okapi-first', 'wrong', 'okapi-second', 'I read the drawing from behind', '2026-07-01')
h.quiet(cn.change, c, 'okapi-second', 'outdated', 'okapi-third', 'The gate was rebuilt in October', '2026-10-01')
h.check('changing my mind deletes and hides nothing',
        c.execute("SELECT COUNT(*), SUM(status = 'ACTIVE') FROM shards").fetchone() == count)
told, text = h.quiet(cn.story, c, 'okapi-second')
h.check('the story goes from the first view to the last, with the reasons',
        [x.split()[1] for x in told if x.startswith('2026')] == ['okapi-first', 'okapi-second', 'okapi-third'] and
        'I was mistaken' in text and 'the world moved on' in text, text)
out = ask('which way does the okapi gate open?')
text, first = rc.render(out), next(e for e in out['selected'] if e['name'] == 'okapi-first')
h.check('recall says that a view is no longer held, since when, and what replaced it',
        'NO LONGER HELD since 2026-07-01 (I was mistaken): I read the drawing from behind' in text and
        'NOW: okapi-second | The okapi gate opens to the right' in text, text)
h.check('the same in the data', first['no_longer_held']['now'] == 'okapi-second')
h.check('a view I still hold has no such mark', 'no_longer_held' not in next(e for e in out['selected'] if e['name'] == 'okapi-third'))
h.check('and `--shard` shows it too', 'NO LONGER HELD' in rc.render_shard(rc.fetch('okapi-first', a.db)))


def refused(*args):
    text = h.raises((cn.Refused, ValueError), *args)
    c.rollback()
    return text


h.check('a circle is refused', 'circle' in refused(cn.change, c, 'okapi-third', 'changed', 'okapi-first', 'back to the start'))
h.check('ending a view twice is refused', 'already ended' in refused(cn.change, c, 'okapi-first', 'wrong', 'okapi-third', 'a second ending'))
h.check('no reason, no link', 'why' in refused(cn.link, c, 'okapi-third', 'extends', 'okapi-second', ''))
h.check('an unknown name is refused', 'no memory called' in refused(cn.link, c, 'okapi-third', 'extends', 'nobody', 'because it fails'))
h.check('a date that is none is refused', refused(cn.change, c, 'okapi-third', 'wrong', 'bread', 'long enough reason', 'yesterday'))

# --- something has ended: which memories still name it?
add('lamp-rule', 'Fill the tin lamp every evening.', '2026-03-01')
add('lamp-day', 'On the first of March the tin lamp went out twice.', '2026-03-02')
add('clamp', 'A clamp holds the shelf while the glue dries.', '2026-03-03')
before = c.execute('SELECT group_concat(content_hash) FROM (SELECT content_hash FROM shards ORDER BY shard_id)').fetchone()
got, text = h.quiet(cn.ended, a.db, 'lamp', 'the tin lamp that needed filling')
h.check('ended lists every memory that names it, whole words only', sorted(got) == ['lamp-day', 'lamp-rule'], got)
h.check('and says how to end one', 'connect.py change NAME outdated' in text and text.startswith('2 memories still held name it'), text)
h.check('it changes nothing', before == c.execute('SELECT group_concat(content_hash) FROM (SELECT content_hash FROM shards '
                                                 'ORDER BY shard_id)').fetchone())
h.quiet(cn.change, c, 'lamp-rule', 'outdated', 'kettle', 'The lamp was replaced by an electric one', '2026-04-01') if h.PACKAGES else \
    h.quiet(cn.change, c, 'lamp-rule', 'outdated', 'bread', 'The lamp was replaced by an electric one', '2026-04-01')
h.check('a view already ended is not listed again', h.quiet(cn.ended, a.db, 'lamp', 'the tin lamp')[0] == ['lamp-day'])
h.check('no name is refused', 'at least one name' in refused(cn.ended, a.db, ' , ', 'the tin lamp'))

# --- what does this remind me of
today = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
add('okapi-paint', 'The okapi gate opens badly when the paint is fresh.', today)
got, text = h.quiet(cn.pending, c, a.db, 2)
h.check('pending asks about what is new, and shows older relatives', got == ['okapi-paint'] and 'okapi-' in text.split('NEW')[1]
        .split('\n', 2)[2], text)
h.quiet(cn.link, c, 'okapi-paint', 'extends', 'okapi-third', 'the same gate, later')
h.check('a link answers the question', h.quiet(cn.pending, c, a.db, 2)[0] == [])
h.check('the same link twice is refused', 'already exists' in refused(cn.link, c, 'okapi-paint', 'extends', 'okapi-third', 'the same gate, later'))
add('spoon', 'Wooden spoons do not scratch.', today)
h.quiet(cn.nothing, c, 'spoon')
h.check('"nothing" is an answer too', h.quiet(cn.pending, c, a.db, 2)[0] == [])
now = provenance.row_hashes(c, 'shards')
h.check('all hashes are still true', all(now[i] == s for i, s in c.execute('SELECT shard_id, content_hash FROM shards')))
c.close()

# --- the same through the command line
run = lambda *x: a.run([sys.executable, h.os.path.join(h.SRC, x[0])] + list(x[1:]))                          # noqa: E731
p = run('connect.py', 'story', 'okapi-first')
h.check('connect.py story', p.returncode == 0 and 'held until 2026-10-01' in p.stdout, p.stdout + p.stderr)
p = run('connect.py', 'ended', 'lamp,okapi', 'the lamp', '1')
h.check('connect.py ended takes several names and a limit', p.returncode == 0 and p.stdout.count('\n20') == 1, p.stdout + p.stderr)
p = run('connect.py', 'change', 'okapi-third', 'sideways', 'bread', 'no such kind')
h.check('connect.py refuses with exit code 1', p.returncode == 1 and 'Nothing written' in p.stderr, p.stdout + p.stderr)
p = run('recall.py', '--fast', '--json', 'which', 'way', 'does', 'the', 'okapi', 'gate', 'open')
h.check('recall.py also takes plain words', p.returncode == 0 and '"okapi-first"' in p.stdout, p.stderr)
if not h.PACKAGES:
    h.skip('ranks by meaning', 'numpy is not on this machine')
h.done()
