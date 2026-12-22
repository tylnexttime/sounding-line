# -*- coding: utf-8 -*-
"""Dreaming with a stand-in for `claude`, and the review on waking, decoy included. No call to a model."""
import json
import os
import random
import sys

import harness as h

a = h.Home('bedroom').put_memory()
a.stand_in('claude')
a.env['FAKE_CLAUDE_LOG'] = LOG = os.path.join(a.base, 'calls')
a.use()
import claude_dreamer as cd                               # noqa: E402
import dream_review as dr                                 # noqa: E402
import fast_encoder                                       # noqa: E402
import memory_schema                                      # noqa: E402
import paths                                              # noqa: E402
import provenance                                         # noqa: E402
import recall_core as rc                                  # noqa: E402
import shard_write as sw                                  # noqa: E402

cd.WAIT_BEFORE_RETRY_S = (0, 0)
fast_encoder._CACHED = h.fake_encoder() if h.PACKAGES else (None, 'no numpy here')
c = memory_schema.connect(a.db)
KINDS = ('LESSON', 'DECISION', 'KNOWLEDGE', 'EVENT')
for n in range(24):
    sw.insert_shard(c, canonical_name='note-%02d' % n, shard_type=KINDS[n % 4], writer='test',
                    summary='Note %d says that lamp %d burns %s.' % (n, n * 7, 'red blue green'.split()[n % 3]),
                    created_at='2026-0%d-1%d 08:00:00' % (1 + n % 8, n % 10), last_seen='2026-0%d-1%d' % (1 + n % 8, n % 10),
                    centrality_score=(n % 10) / 10)
c.commit()


def calls():
    got = []
    for name in os.listdir(LOG) if os.path.isdir(LOG) else []:
        with open(os.path.join(LOG, name), encoding='utf-8') as fh:
            got.append(json.load(fh))
        os.remove(os.path.join(LOG, name))
    return got


def night(mode='insight', phases=('rem',), **more):
    os.environ['FAKE_CLAUDE'] = mode
    return h.quiet(cd.dream, phases, **more)[0]


dreams = lambda: c.execute("SELECT shard_id, canonical_name, summary, full_content, attributes_json, generation_depth, "     # noqa: E731
                           "epistemic_class FROM shards WHERE shard_type = 'DREAM' ORDER BY rowid").fetchall()

# --- how claude is called
r = night()
seen = calls()
h.check('twelve pairs, twelve dreams', r['rem']['pairs'] == r['rem']['dreams'] == len(dreams()) == 12, r['rem'])
system = seen[0]['argv'][seen[0]['argv'].index('--system-prompt') + 1]
h.check('the whole instruction arrives, its last line included', 'NO_CONNECTION' in system and '2-4 sentences' in system, system)
h.check('a dream is called lean, without tools', '--safe-mode' in seen[0]['argv'] and
        seen[0]['argv'][seen[0]['argv'].index('--tools') + 1] == '', seen[0]['argv'])
h.check('it is marked as made up', all(d[6] == 'GENERATED' and d[5] == 1 for d in dreams()))
h.check('the night is on record', c.execute('SELECT phase2_dreams FROM dream_reports').fetchone() == (12,))

# --- counts are honest
before = len(dreams())
r = night('mixed')
x = r['rem']
h.check('every pair ends in exactly one place', x['dreams'] + x['no_connection'] + x['failed'] == x['pairs'] == 12 and
        x['no_connection'] and len(dreams()) - before == x['dreams'], x)
before = len(dreams())
r = night('error')
h.check('a failed call is never a dream', r['rem']['failed'] == 12 and len(dreams()) == before and '12 failed' in r['summary'], r['rem'])
h.check('it was tried three times', len(calls()) >= 36)
r = night('key')
h.check('a dream with something like a key in it is not written', r['rem']['dreams'] == 0 and len(dreams()) == before, r['rem'])
cd.TIMEOUT_S, keep = 1, cd.TIMEOUT_S
import time                                               # noqa: E402

start = time.time()
llm = cd.DreamLLM()
os.environ['FAKE_CLAUDE'] = 'slow'
cd.WAIT_BEFORE_RETRY_S = ()
text, _ = llm.generate('x', 'y', 'rem')
h.check('a call that hangs is cut off', cd.is_failure(text) and time.time() - start < 20, (text, time.time() - start))
cd.TIMEOUT_S, cd.WAIT_BEFORE_RETRY_S = keep, (0, 0)
state = c.execute('SELECT COUNT(*) FROM shards').fetchone(), c.execute('SELECT COUNT(*) FROM dream_reports').fetchone()
calls()
r = night(dry_run=True, phases=('nrem', 'rem', 'shy', 'tmr'))
h.check('a dry run calls nobody and writes nothing', not calls() and state == (
    c.execute('SELECT COUNT(*) FROM shards').fetchone(), c.execute('SELECT COUNT(*) FROM dream_reports').fetchone()), r)

# --- dream worlds
old = {d[0] for d in dreams()}
os.makedirs(paths.EDGE_DIR, exist_ok=True)
with open(paths.DREAM_WORLD_PATH, 'w', encoding='utf-8') as fh:
    fh.write('  the deck of a  paper ship\n')
night()
new = [d for d in dreams() if d[0] not in old]
world = [d for d in new if 'world' in json.loads(d[4])]
h.check('half of the dreams are set in the world, half are not', len(new) == 12 and len(world) == 6, (len(new), len(world)))
h.check('a setting is said in the name, the text and the attributes', all(
    d[1].startswith('dream-in-the-deck-of-a-paper-ship') and d[2].startswith('[A dream set in: the deck of a paper ship]')
    and json.loads(d[4])['world'] == 'the deck of a paper ship' for d in world), [d[1] for d in world])
h.check('the others carry no trace of it', all('paper ship' not in d[1] + d[2] + d[3].split('Dream insight:')[1] for d in new
                                               if d not in world))
asked = [x['argv'][x['argv'].index('--system-prompt') + 1] for x in calls()]
h.check('and only those were asked for it', sum('paper ship' in s for s in asked) == 6)
h.check('the file counts for one night', not os.path.exists(paths.DREAM_WORLD_PATH))
depth = {d[0]: d[5] for d in dreams()}
want = lambda d: 1 + max([depth[x] for x in json.loads(d[4])['source_shards'] if x in depth] or [0])         # noqa: E731
h.check('a dream about a dream is one deeper', all(d[5] == want(d) for d in new), [d[5] for d in new])

# --- links and cues
if h.PACKAGES:
    for n, text in enumerate(('The okapi gate squeaks when it opens.', 'When it opens the okapi gate squeaks.',
                              'Soup tastes better on the second day.')):
        sw.insert_shard(c, canonical_name='pair-%d' % n, shard_type='LESSON', summary=text, writer='test')
    c.commit()
    r = night(phases=('nrem',))
    links = c.execute("SELECT a.canonical_name, b.canonical_name FROM shard_relationships r JOIN shards a ON a.shard_id = "
                      "source_shard_id JOIN shards b ON b.shard_id = target_shard_id WHERE a.canonical_name LIKE 'pair%' "
                      "OR b.canonical_name LIKE 'pair%'").fetchall()
    h.check('the librarian links what is alike, once', {frozenset(x) for x in links} == {frozenset(('pair-0', 'pair-1'))}
            and len(links) == 1, links)
    with open(paths.DREAM_CUES_PATH, 'w', encoding='utf-8') as fh:
        fh.write('# what matters now\nthe okapi gate squeaks\n')
    r = night(phases=('tmr',))
    h.check('a cue lifts what belongs to it', r['tmr']['cues'] == 1 and r['tmr']['boosted'] >= 2 and r['tmr']['insights'], r['tmr'])
else:
    h.skip('links and cues', 'numpy is not on this machine')
good, fast_encoder._CACHED = fast_encoder._CACHED, (None, 'the model is not here')
n = c.execute('SELECT COUNT(*) FROM shard_relationships').fetchone()
r = night(phases=('nrem', 'tmr'))
h.check('without the model nothing is linked, rather than linked at random', r['nrem']['links'] == 0 and
        c.execute('SELECT COUNT(*) FROM shard_relationships').fetchone() == n and 'could not work' in r['summary'], r['summary'])
fast_encoder._CACHED = good

# --- the gardener
for n in range(30):
    sw.insert_shard(c, canonical_name='old-%02d' % n, shard_type='WEATHER', summary='Rain on day %d.' % n, writer='test',
                    created_at='2025-01-01T00:00:00+00:00', updated_at='2025-01-01T00:00:00+00:00', last_seen='2025-01-02')
sw.insert_shard(c, canonical_name='old-friend', shard_type='PERSON', summary='x', writer='test', last_seen='2025-01-02',
                created_at='2025-01-01T00:00:00+00:00', updated_at='2025-01-01T00:00:00+00:00')
c.commit()
status = lambda: dict(c.execute('SELECT canonical_name, status FROM shards').fetchall())                     # noqa: E731
was = status()
os.environ.pop('CLAUDETYL_GARDENER', None)
r = night(phases=('shy',))
h.check('the gardener is paused, and hides nothing', r['shy'].get('refused') == 'paused' and status() == was)
os.environ['CLAUDETYL_GARDENER'] = '1'
calls()
r = night('error', phases=('shy',))
h.check('switched on, it fades nothing without a gist', r['shy']['faded'] == 0 and status() == was, r['shy'])
calls()
r = night(phases=('shy',))
faded = {n for n, s in status().items() if s != was[n]}
h.check('switched on, it fades only old, unimportant, unprotected ones', faded and all(n.startswith('old-') for n in faded)
        and 'old-friend' not in faded and len(faded) == r['shy']['faded'], faded)
h.check('it read the memory and not only its name', all('Rain on day' in x['prompt'] for x in calls()))
h.check('one sentence of each stays', c.execute('SELECT COUNT(*) FROM dream_journal').fetchone() == (len(faded),))
os.environ.pop('CLAUDETYL_GARDENER')

# --- waking up
os.environ['CLAUDE_VOICE'] = 'tester'
snap = lambda: {r[0]: r[1:] for r in c.execute('SELECT shard_id, status, summary, full_content, canonical_name, shard_type, '     # noqa: E731
                                               'attributes_json, content_hash FROM shards')}


def show():
    sitting, text = h.quiet(dr.show, c, rng=random.Random(5))
    with open(os.path.join(dr.desk(), sitting + '.key.json'), encoding='utf-8') as fh:
        return sitting, json.load(fh), text


base = snap()
sitting, key, text = show()
h.check('a showing changes nothing', snap() == base)
h.check('one decoy, and the showing does not say which', sum(v is None for v in key.values()) == 1 and
        'one of them a decoy' in text and not any(v in text for v in key.values() if v))
decoy = next(d for d, v in key.items() if v is None)
good = [d for d in key if d != decoy]
verdicts = {d: {'a': 0, 'b': 1, 'speaks': 1, 'why': 'only one side'} for d in key}
verdicts[good[0]] = {'a': 1, 'b': 2, 'speaks': 1, 'why': 'true, and it matters this week'}
verdicts[good[1]] = {'a': 2, 'b': 2, 'speaks': 0, 'why': 'true, but it says nothing to me'}
line, _ = h.quiet(dr.record, c, {'sitting': sitting, 'verdicts': dict(verdicts, **{decoy: {'a': 1, 'b': 1, 'speaks': 0}})})
h.check('fooled by the decoy: nothing is written', line['fooled'] == 1 and snap() == base)
sitting, key2, _ = show()
h.check('those dreams come back', key2 == key)
for name, broken in (('a missing verdict', {d: v for d, v in verdicts.items() if d != good[2]}),
                     ('a number out of range', dict(verdicts, **{good[0]: {'a': 3, 'b': 1, 'speaks': 1}}))):
    h.check('%s is refused' % name, h.raises(dr.Refused, dr.record, c, {'sitting': sitting, 'verdicts': broken}) and snap() == base)
line, _ = h.quiet(dr.record, c, {'sitting': sitting, 'verdicts': verdicts})
after = snap()
changed = {i for i in after if after[i] != base[i]}
h.check('an honest sitting: one kept, the others faded', line['kept'] == 1 and line['faded'] == len(key) - 2, line)
h.check('only the reviewed dreams changed, and only their attributes', changed == {v for v in key.values() if v} and
        all(after[i][:5] == base[i][:5] for i in changed))
now = provenance.row_hashes(c, 'shards')
h.check('their hashes are true', all(now[i] == after[i][6] for i in changed))
corpus = rc.Corpus(a.db)
h.check('the kept dream may take a place in recall, a faded one may not', not corpus.is_unkept_dream(corpus.ids.index(key[good[0]]))
        and corpus.is_unkept_dream(corpus.ids.index(key[good[1]])))
c.close()

# --- a first night, on a young memory
b = h.Home('new-bed').put_memory()
b.stand_in('claude')
run = lambda *x, **e: b.run([sys.executable, os.path.join(h.SRC, x[0])] + list(x[1:]), **e)                 # noqa: E731
p = run('claude_dreamer.py', 'rem')
h.check('too few memories: it says so and is no error', p.returncode == 0 and 'too few' in p.stdout, p.stdout + p.stderr)
run('claude_crystallizer.py', 'crystallize', '--file', b.write_json('s.json', {'summary': 's', 'lessons': [
    'Lamp %d stands in room %d.' % (n, n * 3) for n in range(8)], 'decisions': [{'summary': 'Room %d gets a door' % n}
                                                                                for n in range(4)]}))
p = run('claude_dreamer.py', 'rem', '--world', 'a tall lighthouse')
h.check('claude_dreamer.py rem --world', p.returncode == 0 and 'dream-in-a-tall-lighthouse' in p.stdout, p.stdout + p.stderr)
p = run('dream_review.py', 'show')
h.check('the very first review already has a decoy', 'one of them a decoy' in p.stdout, p.stdout[:300] + p.stderr)
os.remove(os.path.join(b.bin, 'claude.cmd' if os.name == 'nt' else 'claude'))
only = {'PATH': b.bin}
p = b.run([sys.executable, os.path.join(h.SRC, 'claude_dreamer.py'), 'dream'], **only)
h.check('without the claude command it says so and ends cleanly', p.returncode == 0 and 'not found' in p.stdout, p.stdout + p.stderr)
h.done()
