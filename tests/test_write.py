# -*- coding: utf-8 -*-
"""Writing: every memory carries a true hash and is indexed; credentials, damaged input and unknown kinds are refused, and
then nothing at all is written."""
import json
import sqlite3
import sys

import harness as h

a = h.Home('desk').use().put_memory()
import claude_crystallizer as cc                          # noqa: E402
import fts_index                                          # noqa: E402
import memory_schema                                      # noqa: E402
import provenance                                         # noqa: E402
import secret_guard                                       # noqa: E402
import shard_write as sw                                  # noqa: E402

c = memory_schema.connect(a.db)
KEY = 'sk-' + 'aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY'          # invented, and put together here so that no scan finds it


def everything():
    return {t: c.execute('SELECT COUNT(*) FROM [%s]' % t).fetchone()[0] for t in memory_schema.shape(c)}


def true_hashes():
    now = provenance.row_hashes(c, 'shards')
    return all(now[i] == s for i, s in c.execute('SELECT shard_id, content_hash FROM shards'))


# --- the door
sid = sw.insert_shard(c, canonical_name='okapi-gate', shard_type='lesson', summary='The gate opens left.',
                      full_content='Seen twice.', attributes={'seen': 2}, writer='test')
row = c.execute('SELECT shard_type, epistemic_class, prev_content_hash, modified_by FROM shards WHERE shard_id = ?', (sid,)).fetchone()
h.check('a type is stored in capitals, and who made it is known', row[:2] == ('LESSON', 'AUTHORED'), row)
h.check('a new memory has a true hash and no past', true_hashes() and row[2] is None and row[3].startswith('desk-'))
c.execute("INSERT INTO embeddings (embedding_id, shard_id, vector) VALUES ('e', ?, x'00')", (sid,))
first = c.execute('SELECT content_hash FROM shards WHERE shard_id = ?', (sid,)).fetchone()[0]
sw.update_shard_content(c, sid, attributes={'seen': 3}, writer='test')
h.check('changed attributes keep the vector', c.execute('SELECT COUNT(*) FROM embeddings').fetchone()[0] == 1)
second = sw.update_shard_content(c, sid, summary='The gate opens right.', writer='test')
row = c.execute('SELECT content_hash, prev_content_hash FROM shards WHERE shard_id = ?', (sid,)).fetchone()
h.check('a change moves the hash on, and remembers the one before', true_hashes() and row[0] == second and
        row[1] not in (None, first, second))
h.check('a changed summary drops the vector that stood for the old one',
        c.execute('SELECT COUNT(*) FROM embeddings').fetchone()[0] == 0)
h.check('the same text again changes no hash', sw.update_shard_content(c, sid, summary='The gate opens right.', writer='test')
        == second and c.execute('SELECT prev_content_hash FROM shards WHERE shard_id = ?', (sid,)).fetchone()[0] == row[1])
h.check('the index has it once, with the new text', c.execute(
    "SELECT summary FROM search_index WHERE search_index MATCH 'gate'").fetchall() == [('The gate opens right.',)])
stamp = c.execute('SELECT updated_at FROM shards WHERE shard_id = ?', (sid,)).fetchone()
sw.update_shard_meta(c, sid, access_count=9)
h.check('a counter does not move updated_at', c.execute('SELECT updated_at FROM shards WHERE shard_id = ?', (sid,)).fetchone() == stamp)
h.check('text cannot slip in as metadata', 'summary' in h.raises(ValueError, sw.update_shard_meta, c, sid, summary='x'))
sw.retire(c, 'okapi-gate', 'the gate is gone')
h.check('a retired memory leaves the index and stays in the file', not c.execute(
    "SELECT 1 FROM search_index WHERE search_index MATCH 'gate'").fetchone() and c.execute(
    'SELECT status FROM shards WHERE shard_id = ?', (sid,)).fetchone() == ('DEPRECATED',) and true_hashes())
sw.restore(c, 'okapi-gate')
h.check('and comes back', len(set(fts_index.health(c))) == 1 and c.execute(
    'SELECT status FROM shards WHERE shard_id = ?', (sid,)).fetchone() == ('ACTIVE',))
c.commit()

# --- kinds of memory
bad = h.raises(sqlite3.IntegrityError, sw.insert_shard, c, canonical_name='x', shard_type='RECIPE', summary='soup', writer='t')
h.check('an unknown kind is refused, with the way out', 'add-type' in bad, bad)
c.rollback()
p = a.run([sys.executable, h.os.path.join(h.SRC, 'memory_schema.py'), 'add-type', 'recipe', 'things to cook'])
h.check('declaring it lets it in', p.returncode == 0 and sw.insert_shard(
    c, canonical_name='soup', shard_type='recipe', summary='Leek soup', writer='t'), p.stderr)
h.check('a kind in use cannot be taken away', 'memories of this type exist' in h.raises(
    sqlite3.IntegrityError, c.execute, "DELETE FROM bench_vocabulary WHERE value = 'RECIPE'"))
c.commit()

# --- refusals leave nothing behind
k = cc.ClaudeCrystallizer(a.db)
before = everything()
for name, call in (
        ('a key in a lesson', lambda: k.crystallize('fine', lessons=['the first is fine', 'the key is ' + KEY])),
        ('a key deep inside an insight', lambda: k.crystallize('fine', insights=[{'summary': 'x y', 'attributes': {'a': [KEY]}}])),
        ('a key in a checkpoint', lambda: k.checkpoint('set up: ' + KEY)),
        ('a key in a journal entry', lambda: k.journal('Dear diary, ' + KEY)),
        ('a key passed straight to the door', lambda: sw.insert_shard(c, canonical_name='k', shard_type='LESSON', summary=KEY,
                                                                       writer='t'))):
    said = h.raises(secret_guard.SecretInWriteRefused, call)
    h.check('refused: %s' % name, said and KEY not in said, said)
c.rollback()
for name, call in (
        ('a swallowed parameter', lambda: k.crystallize('fine', lessons=['one</lessons> <parameter name="texture">two'])),
        ('a list that came as letters', lambda: k.crystallize('fine', lessons=list('abc'))),
        ('no summary', lambda: k.crystallize('  ')),
        ('an unknown field', lambda: cc.check_keys({'summary': 'x', 'lesson': ['y']}, k.crystallize, 'f'))):
    h.check('refused: %s' % name, h.raises(cc.Refused, call))
h.check('refused: an unknown kind in the middle of a session', h.raises(sqlite3.IntegrityError, lambda: k.crystallize(
    'fine', lessons=['this one would have been fine'], insights=[{'summary': 'an insight', 'type': 'NOSUCHKIND'}])))
h.check('nothing was written by any of these', everything() == before, (before, everything()))
h.check('ordinary words are not keys', not secret_guard.scan('a risk-and-reward-analysis-of-the-okapi-gate-project-in-spring'))
h.check('placeholders are not keys', not secret_guard.scan('export KEY=sk-your-key-goes-here-1234567890abcdef'))

# --- a session
got, _ = h.quiet(k.crystallize, 'A day at the gate', lessons='Oil the hinge | Close the latch',
                 insights=[{'summary': 'Gates like oil', 'detail': 'more words', 'type': 'discovery'}],
                 entity_insights=[{'name': 'Bramble', 'kind': 'nonhuman', 'insight': 'sleeps near the gate'}])
h.check('a string of lessons becomes a list, not letters', c.execute(
    "SELECT COUNT(*) FROM shards WHERE canonical_name IN ('lesson-oil-the-hinge', 'lesson-close-the-latch')").fetchone() == (2,))
h.check('every new memory has a score with a receipt', c.execute(
    'SELECT COUNT(*) FROM shard_scores WHERE centrality IS NOT NULL AND terms_json IS NOT NULL').fetchone()[0] == got['shards_created'])
n = c.execute('SELECT COUNT(*) FROM shards').fetchone()
c.execute("UPDATE shards SET attributes_json = json_set(attributes_json, '$.belief', json('{\"until\":\"2026-01-01\"}')) "
          "WHERE canonical_name = 'insight-gates-like-oil'")
c.commit()
h.quiet(k.crystallize, 'Next day', insights=[{'summary': 'Gates like oil', 'detail': 'other words'}])
row = c.execute("SELECT full_content, attributes_json FROM shards WHERE canonical_name = 'insight-gates-like-oil'").fetchall()
h.check('the same insight again updates it, and keeps what connect.py knows', c.execute('SELECT COUNT(*) FROM shards').fetchone() == n
        and len(row) == 1 and row[0][0] == 'other words' and json.loads(row[0][1])['belief']['until'] == '2026-01-01')
sw.retire(c, 'lesson-oil-the-hinge', 'it was the latch')
c.commit()
h.quiet(k.crystallize, 'Later', lessons=['Oil the hinge'])
h.check('a lesson whose earlier version was retired can be learned again', c.execute(
    "SELECT status, version FROM shards WHERE canonical_name = 'lesson-oil-the-hinge' ORDER BY version").fetchall() ==
        [('DEPRECATED', 1), ('ACTIVE', 2)])
k.close()
h.check('and the index still agrees with the memories', len(set(fts_index.health(c))) == 1, fts_index.health(c))
c.close()

# --- a wrong path
missing = h.os.path.join(a.base, 'nowhere.db')
h.check('a wrong path is an error and not a new, empty memory', h.raises(memory_schema.NoMemory, memory_schema.connect, missing)
        and not h.os.path.exists(missing))
h.done()
