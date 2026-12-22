# -*- coding: utf-8 -*-
"""Contacts, preferences, memos, journal, checkpoints and the primer, through their commands."""
import json
import os
import sys

import harness as h

a, b = h.Home('here').put_memory(), h.Home('there')
do = lambda m, *x, **e: m.run([sys.executable, os.path.join(h.SRC, x[0])] + list(x[1:]), **e)                # noqa: E731
ok = lambda name, p, *words: h.check(name, p.returncode == 0 and all(w in p.stdout for w in words), p.stdout + p.stderr)     # noqa: E731
crm = lambda *x: do(a, 'claude_crm.py', *x)               # noqa: E731

ok('a contact', crm('add', 'Mirabel Quince', '--type', 'human', '--summary', 'keeps the okapi gate'), 'added')
ok('an organisation', crm('add', 'Gatekeepers Guild', '--type=ORGANIZATION'), 'ORGANIZATION')
ok('an animal', crm('add', 'Bramble', '--type', 'PET'))
h.check('twice the same is refused', 'already a contact' in crm('add', 'mirabel quince').stderr)
ok('update', crm('update', 'Mirabel Quince', '--trust', '0.8', '--frequency', 'daily'))
h.check('a value out of range is refused, whole', crm('update', 'Mirabel Quince', '--trust', '7', '--summary', 'gone').returncode == 1
        and 'gone' not in crm('view', 'Mirabel Quince').stdout)
ok('prefer', crm('prefer', 'Mirabel Quince', 'tea', 'green, no sugar'))
ok('log', crm('log', 'Mirabel', 'We oiled the hinge together', '--kind', 'collaboration', '--sentiment', '0.6'))
ok('note', crm('note', 'Mirabel Quince', 'Has the brass key'))
ok('note again', crm('note', 'Mirabel Quince', 'Lost the brass key'))
ok('view shows it all', crm('view', 'Mirabel Quince'), 'keeps the okapi gate', 'trust 0.80, daily', 'tea: green', 'oiled the hinge',
   'Has the brass key', 'Lost the brass key')
ok('search', crm('search', 'brass'), 'Mirabel Quince', '1 contact')
ok('list and stats', crm('list', '--type', 'pet'), 'Bramble', '1 contact')
ok('history', crm('history', 'Mirabel Quince'), 'oiled')
h.check('a part of a name that fits two is refused', 'could be' in crm('view', 'e').stderr)
ok('primary', crm('primary', 'Mirabel Quince'), 'Mirabel Quince')
ok('recall finds a contact by a note', do(a, 'recall.py', '--fast', 'who has the brass key?'), 'crm-mirabel-quince')
p = crm('log', 'Bramble', 'token is ghp_' + 'aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xY')
h.check('a credential is refused here too', p.returncode == 1 and 'REFUSED' in p.stderr, p.stdout + p.stderr)
a.use()
import claude_crm                                         # noqa: E402

k = claude_crm.ClaudeCRM(a.db)
k.set_auth('Mirabel Quince', 'the okapi sleeps')
h.check('a passphrase: right, wrong, and not readable in the file', k.verify_auth('Mirabel Quince', 'the okapi sleeps') and
        not k.verify_auth('Mirabel Quince', 'the okapi wakes') and not k.verify_auth('Bramble', '') and
        'okapi' not in k.find('Mirabel Quince')['auth_hash'])
import hashlib                                            # noqa: E402

k.conn.execute("UPDATE crm_contacts SET auth_hash = ? WHERE name = 'Bramble'", ('ab:' + hashlib.sha256(b'abwoof').hexdigest(),))
h.check('one set by release 3.1 still works', k.verify_auth('Bramble', 'woof') and not k.verify_auth('Bramble', 'meow'))
k.conn.commit()
k.close()

pref = lambda *x: do(a, 'claude_preference_engine.py', *x)                                                   # noqa: E731
ok('a preference', pref('record', 'Green paint', 'colour', '0.6', 'calm'), '0.60')
ok('changed on the same day', pref('record', 'Green paint', 'colour', '0.9', 'very calm'))
ok('another', pref('record', '寿司', 'food', '0.95'))
ok('list, best first', pref('list'), '0.95', 'very calm', '2 preference(s)')
ok('history', pref('history', 'green paint'), '0.90')
h.check('a score above 1 is refused', pref('record', 'x', 'y', '9').returncode == 2)

memo = lambda m, *x: do(m, 'claude_memo.py', *x)          # noqa: E731
ok('a memo', memo(a, 'send', 'The gate', 'It squeaks again.', '--priority', 'urgent', '--type', 'alert', '--tags', 'gate,oil'))
ok('one for somebody else', memo(a, 'send', 'Not for there', 'x', '--target', 'elsewhere'))
os.makedirs(b.memory)
b.env['CLAUDETYL_DB'] = a.db                              # another machine, looking at the same memory
p = memo(b, 'list')
ok('is unread on the other machine only', p, 'The gate', 'URGENT')
h.check('and only if it is meant for it', 'Not for there' not in p.stdout and 'The gate' not in memo(a, 'list').stdout)
mid = p.stdout.split()[0]
ok('the primer there shows it', do(b, 'claude_primer.py', 'generate'), 'Messages From Other Machines (1 unread)', mid)
ok('read', memo(b, 'read', mid), 'It squeaks again.')
h.check('then it is read', memo(b, 'status').returncode == 1)
ok('promote makes it a memory', memo(b, 'promote', mid), 'now a memory')
h.check('only once', memo(b, 'promote', mid).returncode == 2)
ok('cleanup only shows', memo(a, 'cleanup', '--days', '0'), 'would be archived')
ok('cleanup --execute', memo(a, 'cleanup', '--days', '0', '--execute'), '1 memo(s) archived')
ok('archived ones can be seen', memo(a, 'list', '--archived'), 'Not for there')

cc = lambda *x: do(a, 'claude_crystallizer.py', *x)       # noqa: E731
ok('journal from a file', cc('journal', '--file', a.write_json('j.json', {
    'body': 'The gate taught me patience.\nSecond line.', 'agency': 0.7, 'salience': 0.9, 'tags': ['gate'],
    'held_open': 'Why green?', 'entry_date': '2026-03-01'})), '2026-03-01')
ok('journal-list, -read, -stats', cc('journal-list'), 'patience', '#gate')
ok('read by date', cc('journal-read', '2026-03-01'), 'Second line.', 'agency 0.70', 'Why green?')
ok('stats', cc('journal-stats'), '1 entries')
h.check('a wrong date is refused', cc('journal', '--entry', 'x y z', '--date', '1st of May').returncode == 2)
h.check('a journal without text needs --entry or --file, it does not wait for typing', cc('journal').returncode == 2)
ok('a session with a pin', cc('crystallize', '--summary', 'The day of the hinge', '--mood', '0.5', '--pinned', '--texture', 'light'))
ok('sessions', cc('sessions'), 'The day of the hinge', 'PINNED')
sid = a.rows('SELECT session_id FROM session_crystallizations')[0][0][:8]
ok('unpin', cc('pin', sid, '--unpin'), '1 session(s) unpinned')
ok('pin', cc('pin', sid), '1 session(s) pinned')
for n in range(3):
    cc('checkpoint', 'Checkpoint number %d' % n, '--texture', 'calm %d' % n, '--facts', 'fact %d' % n)
ok('consolidate --dry-run', do(a, 'consolidate.py', '--dry-run'), '3 checkpoint(s)', 'nothing written')
ok('recall can look into waiting checkpoints', do(a, 'recall.py', '--fast', '--include-checkpoints', 'checkpoint number 2'), 'checkpoint-')
ok('consolidate', do(a, 'consolidate.py', '--note', 'about hinges'), 'Done')
row = a.rows("SELECT full_content FROM shards WHERE shard_type = 'CONSOLIDATION'")
h.check('word for word, textures and facts included', len(row) == 1 and all(x in row[0][0] for x in (
    'about hinges', 'Checkpoint number 1', 'calm 2', 'fact 0')), row)
h.check('and no checkpoint was deleted', a.rows("SELECT COUNT(*) FROM session_crystallizations WHERE session_type = 'checkpoint'") == [(3,)])
soul = os.path.join(a.base, 'soul.txt')
with open(soul, 'w', encoding='utf-8') as fh:
    fh.write('I keep gates, and I wait well. 🦓')
init = lambda *x: do(a, 'claude_memory_init.py', *x)      # noqa: E731
ok('the soul can grow', init('soul', '--file', soul), 'changed')
ok('and is read back', init('soul'), 'I wait well. 🦓')
ok('so can the identity', init('identity', 'vibe', 'patient'), 'changed')
ok('one line of it', init('identity'), 'vibe: patient', 'name: Claude')
ok('from then on recall knows it', do(a, 'recall.py', '--fast', '--k', '1', 'who waits well and keeps gates'), 'claude-soul')
ok('the hashes stay true', do(a, 'memory_schema.py', 'check'), 'complete')
ok('time zone', do(a, 'claude_memory_init.py', 'timezone', 'Europe/Paris')) if h.PACKAGES else None
h.check('an unknown zone is refused', do(a, 'claude_memory_init.py', 'timezone', 'Okapi/Gate').returncode == 1)
ok('the primer', do(a, 'claude_primer.py', 'generate', '--working-dir', os.path.join(a.base, 'hinge')), 'Mirabel Quince',
   'Pinned Moments', 'The day of the hinge', '寿司', 'Why green?', 'About This Project (hinge)')
ok('scores', do(a, 'memory_scoring.py', '--candidates'), 'memories scored', 'may fade: 0 qualify')
ok('what do you hold', do(a, 'recall.py', '--what-do-you-hold'), 'by type')
ok('the index is in step', do(a, 'fts_index.py'), 'ok:')
ok('no key anywhere in this memory', do(a, 'secret_guard.py'), '0 credential')
out = os.path.join(a.base, 'primer.md')
ok('primer to a file', do(a, 'claude_primer.py', 'generate', '--output', out), 'written')
h.check('in UTF-8', '寿司' in open(out, encoding='utf-8').read())
p = do(a, 'claude_memory_init.py', 'create')
h.check('create never replaces a memory', p.returncode == 2 and 'never overwritten' in p.stderr, p.stderr)
h.check('no command works on a memory that is not there', all(do(b, *x, CLAUDETYL_DB=os.path.join(b.base, 'no.db')).returncode in (1, 2)
        for x in (['recall.py', 'x y'], ['claude_primer.py', 'generate'], ['connect.py', 'pending'], ['claude_crm.py', 'list'],
                  ['claude_dreamer.py', 'status'], ['embed_missing.py'], ['dream_review.py', 'stats'], ['consolidate.py']))
        and not os.path.exists(os.path.join(b.base, 'no.db')))
h.done()
