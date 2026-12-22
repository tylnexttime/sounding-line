#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude_crm.py -- who Claude knows: people, other AIs, organisations, pets.

    ct claude_crm.py add "Name" [--type HUMAN|AI|ORGANIZATION|PET|CONCEPT|OTHER] [--summary "..."] [--notes "..."]
    ct claude_crm.py primary "Name"                       this is my human partner
    ct claude_crm.py update "Name" [--summary "..."] [--trust 0..1] [--entanglement 0..1]
                                   [--frequency DAILY|FREQUENT|OCCASIONAL|RARE|HISTORIC] [--type ...] [--notes "..."]
    ct claude_crm.py prefer "Name" KEY "VALUE"            something they prefer
    ct claude_crm.py log "Name" "what happened" [--kind CONVERSATION|COLLABORATION|MENTION|OBSERVATION|QUOTE|FEEDBACK|OTHER]
                                                [--sentiment -1..1] [--date YYYY-MM-DD]
    ct claude_crm.py note "Name" "a note to remember"
    ct claude_crm.py view "Name"  |  list [--type T]  |  search "text"  |  history "Name" [N]  |  stats
    ct claude_crm.py set-auth "Name"  |  verify "Name"    a passphrase only they know; it is asked for, never an argument

Each contact is also a memory (crm-name), so recall finds it. entanglement: 0 stranger, 1 deeply connected.
"""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import uuid

import memory_schema
import paths
import shard_write
from claude_crystallizer import slug
from memory_schema import now
from provenance import restamp

TYPES = ('HUMAN', 'AI', 'ORGANIZATION', 'PET', 'CONCEPT', 'OTHER')
FREQUENCIES = ('DAILY', 'FREQUENT', 'OCCASIONAL', 'RARE', 'HISTORIC')
KINDS = ('CONVERSATION', 'COLLABORATION', 'MENTION', 'OBSERVATION', 'QUOTE', 'FEEDBACK', 'OTHER')


class CrmError(Exception):
    pass


class ClaudeCRM:
    def __init__(self, db_path=None):
        self.conn = memory_schema.connect(db_path or paths.DB_PATH)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    def find(self, name):
        """By exact name (any case), otherwise by a part of it if only one contact has it."""
        rows = self.conn.execute('SELECT * FROM crm_contacts WHERE LOWER(name) = LOWER(?)', (name,)).fetchall() or \
            self.conn.execute("SELECT * FROM crm_contacts WHERE name LIKE '%' || ? || '%'", (name,)).fetchall()
        if len(rows) != 1:
            raise CrmError('no contact is called %r' % name if not rows else
                           '%r could be %s' % (name, ', '.join(r['name'] for r in rows)))
        return rows[0]

    def add_contact(self, name, entity_type='HUMAN', entanglement=0.1, trust_level=0.5,
                    interaction_frequency='OCCASIONAL', relationship_summary='', preferences=None, notes=''):
        if self.conn.execute('SELECT 1 FROM crm_contacts WHERE LOWER(name) = LOWER(?)', (name,)).fetchone():
            raise CrmError('%s is already a contact; use update, note or log' % name)
        contact_id, stamp = 'contact-' + uuid.uuid4().hex[:12], now()
        shard_id = shard_write.insert_shard(
            self.conn, canonical_name=self._free_name('crm-' + slug(name)), writer='claude_crm.py',
            shard_type={'ORGANIZATION': 'ORGANIZATION', 'CONCEPT': 'CONCEPT'}.get(entity_type, 'PERSON'),
            subtype=entity_type.lower(), summary=self._summary(name, relationship_summary),
            full_content=notes or relationship_summary, attributes=self._attributes(
                entity_type, entanglement, trust_level, interaction_frequency, preferences or {}),
            source_path='claude-crm', source_date=stamp[:10], first_seen=stamp[:10], last_seen=stamp,
            federation='fed-claude-crm')
        self.conn.execute(
            'INSERT INTO crm_contacts (contact_id, shard_id, name, entity_type, entanglement, trust_level, '
            'interaction_frequency, relationship_summary, preferences_json, notes, first_interaction, last_interaction, '
            'created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (contact_id, shard_id, name, entity_type, entanglement, trust_level, interaction_frequency,
             relationship_summary, json.dumps(preferences or {}), notes, stamp[:10], stamp[:10], stamp, stamp))
        self._done(contact_id)
        return contact_id

    def _free_name(self, name):
        taken = {r[0] for r in self.conn.execute("SELECT canonical_name FROM shards WHERE canonical_name LIKE ? || '%'",
                                                 (name,))}
        return name if name not in taken else '%s-%s' % (name, uuid.uuid4().hex[:6])

    @staticmethod
    def _summary(name, relationship):
        return '%s: %s' % (name, relationship) if relationship else name

    @staticmethod
    def _attributes(entity_type, entanglement, trust, frequency, preferences):
        return {'entity_type': entity_type, 'entanglement': entanglement, 'trust_level': trust,
                'interaction_frequency': frequency, 'preferences': preferences}

    def _done(self, contact_id):
        restamp(self.conn, 'crm_contacts', contact_id)
        self.conn.commit()

    def update_contact(self, name, **changes):
        """Any of entity_type, entanglement, trust_level, interaction_frequency, relationship_summary, notes, preferences."""
        c = self.find(name)
        changes = {k: v for k, v in changes.items() if v is not None}
        if not changes:
            raise CrmError('nothing to change')
        if 'preferences' in changes:
            merged = json.loads(c['preferences_json'] or '{}')
            merged.update(changes.pop('preferences'))
            changes['preferences_json'] = json.dumps(merged)
        new = dict(c, **changes)
        # The memory first: it is the one that refuses a credential or a value that is not allowed.
        if c['shard_id']:
            old = self.conn.execute('SELECT attributes_json FROM shards WHERE shard_id = ?', (c['shard_id'],)).fetchone()
            attrs = json.loads(old[0] or '{}') if old else {}
            attrs.update(self._attributes(new['entity_type'], new['entanglement'], new['trust_level'],
                                          new['interaction_frequency'], json.loads(new['preferences_json'] or '{}')))
            if old:
                shard_write.update_shard_content(
                    self.conn, c['shard_id'], summary=self._summary(c['name'], new['relationship_summary']),
                    full_content=new['notes'] or new['relationship_summary'] or '', attributes=attrs,
                    writer='claude_crm.py')
        changes['updated_at'] = now()
        self.conn.execute('UPDATE crm_contacts SET %s WHERE contact_id = ?' % ', '.join('%s = ?' % k for k in changes),
                          list(changes.values()) + [c['contact_id']])
        self._done(c['contact_id'])
        return c['name']

    def add_note(self, name, text):
        old = self.find(name)['notes']
        return self.update_contact(name, notes='%s[%s] %s' % (old + '\n\n' if old else '', now()[:10], text))

    def log_interaction(self, name, summary, kind='CONVERSATION', detail=None, sentiment=None, context=None, date=None):
        c, stamp = self.find(name), now()
        for text in (summary, detail, context):
            shard_write.secret_guard.assert_clean(text, 'claude_crm.py: log')
        day = date or stamp[:10]
        self.conn.execute('INSERT INTO crm_interactions (interaction_id, contact_id, interaction_date, interaction_type, '
                          'summary, detail, sentiment, context) VALUES (?,?,?,?,?,?,?,?)',
                          ('ix-' + uuid.uuid4().hex[:12], c['contact_id'], day, kind, summary, detail, sentiment, context))
        self.conn.execute('UPDATE crm_contacts SET last_interaction = MAX(COALESCE(last_interaction, ?), ?), updated_at = ? '
                          'WHERE contact_id = ?', (day, day, stamp, c['contact_id']))
        if c['shard_id']:
            self.conn.execute('UPDATE shards SET last_seen = ?, access_count = COALESCE(access_count, 0) + 1 '
                              'WHERE shard_id = ?', (stamp, c['shard_id']))
        self.conn.commit()
        return c['name']

    def set_primary(self, name):
        c = self.find(name)
        self.conn.execute('UPDATE crm_contacts SET is_primary_human = (contact_id = ?)', (c['contact_id'],))
        memory_schema.set_meta(self.conn, 'primary_human', c['name'])
        self.conn.commit()
        return c['name']

    def history(self, name, limit=20):
        c = self.find(name)
        return self.conn.execute('SELECT * FROM crm_interactions WHERE contact_id = ? ORDER BY interaction_date DESC, '
                                 'created_at DESC LIMIT ?', (c['contact_id'], limit)).fetchall()

    def contacts(self, entity_type=None, text=None):
        where, args = [], []
        if entity_type:
            where, args = ['entity_type = ?'], [entity_type]
        if text:
            where.append("(COALESCE(name,'') || ' ' || COALESCE(relationship_summary,'') || ' ' || COALESCE(notes,'') "
                         "|| ' ' || COALESCE(preferences_json,'')) LIKE '%' || ? || '%'")
            args.append(text)
        return self.conn.execute('SELECT * FROM crm_contacts %s ORDER BY entanglement DESC, name' % (
            'WHERE ' + ' AND '.join(where) if where else ''), args).fetchall()

    def set_auth(self, name, passphrase):
        c, salt = self.find(name), os.urandom(16)
        self.conn.execute('UPDATE crm_contacts SET auth_hash = ?, updated_at = ? WHERE contact_id = ?',
                          ('pbkdf2:%s:%s' % (salt.hex(), _pbkdf2(passphrase, salt)), now(), c['contact_id']))
        self.conn.commit()

    def verify_auth(self, name, passphrase):
        stored = self.find(name)['auth_hash'] or ''
        if stored.startswith('pbkdf2:'):
            _, salt, want = stored.split(':')
            return hmac.compare_digest(_pbkdf2(passphrase, bytes.fromhex(salt)), want)
        salt, _, want = stored.partition(':')              # release 3: one round of SHA-256
        return bool(want) and hmac.compare_digest(hashlib.sha256((salt + passphrase).encode()).hexdigest(), want)


def _pbkdf2(passphrase, salt):
    return hashlib.pbkdf2_hmac('sha256', passphrase.encode('utf-8'), salt, 300000).hex()


def show(crm, name):
    c = crm.find(name)
    print('%s  (%s)%s' % (c['name'], c['entity_type'], '  my human partner' if c['is_primary_human'] else ''))
    print('  entanglement %.2f, trust %.2f, %s' % (c['entanglement'], c['trust_level'],
                                                   (c['interaction_frequency'] or '').lower()))
    print('  first met %s, last seen %s' % (c['first_interaction'], c['last_interaction']))
    if c['relationship_summary']:
        print('  %s' % c['relationship_summary'])
    for k, v in json.loads(c['preferences_json'] or '{}').items():
        print('  prefers %s: %s' % (k, v))
    for line in (c['notes'] or '').splitlines():
        print('    %s' % line)
    for i in crm.history(name, 5):
        print('  %s  %s  %s' % (i['interaction_date'], i['interaction_type'].lower(), i['summary'][:100]))


def main(argv):
    paths.utf8_console()
    p = argparse.ArgumentParser(prog='ct claude_crm.py', add_help=False)
    p.add_argument('-h', '--help', action='store_true')
    sub = p.add_subparsers(dest='cmd')
    number = lambda s: float(s)                            # noqa: E731
    for cmd in ('add', 'update'):
        s = sub.add_parser(cmd)
        s.add_argument('name')
        s.add_argument('--type', type=str.upper, choices=TYPES, default='HUMAN' if cmd == 'add' else None)
        s.add_argument('--summary')
        s.add_argument('--notes')
        s.add_argument('--trust', type=number)
        s.add_argument('--entanglement', type=number)
        s.add_argument('--frequency', type=str.upper, choices=FREQUENCIES)
    s = sub.add_parser('log')
    s.add_argument('name')
    s.add_argument('summary')
    s.add_argument('--kind', type=str.upper, choices=KINDS, default='CONVERSATION')
    s.add_argument('--sentiment', type=number)
    s.add_argument('--date')
    s = sub.add_parser('prefer')
    for arg in ('name', 'key', 'value'):
        s.add_argument(arg)
    s = sub.add_parser('note')
    s.add_argument('name')
    s.add_argument('text')
    for cmd in ('primary', 'view', 'set-auth', 'verify'):
        sub.add_parser(cmd).add_argument('name')
    s = sub.add_parser('history')
    s.add_argument('name')
    s.add_argument('limit', nargs='?', type=int, default=20)
    sub.add_parser('list').add_argument('--type', type=str.upper, choices=TYPES)
    sub.add_parser('search').add_argument('text')
    sub.add_parser('stats')
    a = p.parse_args(argv)
    if a.help or not a.cmd:
        print(__doc__)
        return 0 if a.help else 2
    crm = ClaudeCRM()
    try:
        if a.cmd == 'add':
            crm.add_contact(a.name, entity_type=a.type, relationship_summary=a.summary or '', notes=a.notes or '',
                            entanglement=0.1 if a.entanglement is None else a.entanglement,
                            trust_level=0.5 if a.trust is None else a.trust,
                            interaction_frequency=a.frequency or 'OCCASIONAL')
            print('added: %s (%s)' % (a.name, a.type))
        elif a.cmd == 'update':
            print('updated: %s' % crm.update_contact(
                a.name, entity_type=a.type, relationship_summary=a.summary, notes=a.notes, trust_level=a.trust,
                entanglement=a.entanglement, interaction_frequency=a.frequency))
        elif a.cmd == 'prefer':
            print('updated: %s' % crm.update_contact(a.name, preferences={a.key: a.value}))
        elif a.cmd == 'log':
            print('logged with %s' % crm.log_interaction(a.name, a.summary, a.kind, sentiment=a.sentiment, date=a.date))
        elif a.cmd == 'note':
            print('noted: %s' % crm.add_note(a.name, a.text))
        elif a.cmd == 'primary':
            print('my human partner: %s' % crm.set_primary(a.name))
        elif a.cmd == 'view':
            show(crm, a.name)
        elif a.cmd in ('list', 'search'):
            rows = crm.contacts(getattr(a, 'type', None), getattr(a, 'text', None))
            for c in rows:
                print('  %-24s %-12s entanglement %.1f, trust %.1f  %s' % (
                    c['name'], c['entity_type'], c['entanglement'], c['trust_level'],
                    (c['relationship_summary'] or '')[:60]))
            print('%d contact(s)' % len(rows))
        elif a.cmd == 'history':
            for i in crm.history(a.name, a.limit):
                print('  %s  %-13s %s' % (i['interaction_date'], i['interaction_type'].lower(), i['summary']))
        elif a.cmd == 'stats':
            for kind, n in crm.conn.execute('SELECT entity_type, COUNT(*) FROM crm_contacts GROUP BY 1 ORDER BY 2 DESC'):
                print('  %-12s %d' % (kind, n))
            print('  interactions %d' % crm.conn.execute('SELECT COUNT(*) FROM crm_interactions').fetchone()[0])
        elif a.cmd == 'set-auth':
            crm.find(a.name)
            crm.set_auth(a.name, getpass.getpass('Passphrase: '))
            print('passphrase set for %s' % a.name)
        elif a.cmd == 'verify':
            ok = crm.verify_auth(a.name, getpass.getpass('Passphrase: '))
            print('verified' if ok else 'NOT verified')
            return 0 if ok else 1
        return 0
    finally:
        crm.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (memory_schema.NoMemory, CrmError, shard_write.SecretInWriteRefused, sqlite3.Error) as exc:
        print('claude_crm: %s' % exc, file=sys.stderr)
        sys.exit(1)
