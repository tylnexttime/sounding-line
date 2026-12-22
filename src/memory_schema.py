#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""memory_schema.py -- the shape of the memory: every table, in one place.

    ct memory_schema.py check                  is this database complete?
    ct memory_schema.py types                  the declared kinds of memory
    ct memory_schema.py add-type NAME "why"    declare a new kind

A new memory is created at the current schema. An older one is brought here by memory_upgrade.py, which copies it
row by row into a fresh database; there is no chain of historical migrations to run or to get stuck in.
"""
import json
import os
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = '8.0'

# Every declared kind of memory, with its weight in the importance score (memory_scoring.py): 1.0 is who you both are,
# 0.2 is weather. Types you add yourself have no weight here; they are stored and recalled like any other, but they
# are not scored, and what is not scored is never faded.
SHARD_TYPES = {
    'PERSON': 1.0, 'IDENTITY': 1.0,
    'HELD_OPEN': 0.9, 'OPEN_QUESTION': 0.9, 'QUESTION': 0.9, 'PREFERENCE': 0.9, 'PRINCIPLE': 0.9,
    'DECISION': 0.85, 'JOURNAL': 0.85, 'REFLECTION': 0.85, 'SECURITY': 0.85,
    'PROJECT': 0.8, 'GOAL': 0.8, 'MILESTONE': 0.8,
    'LESSON': 0.75, 'INSIGHT': 0.75, 'DISCOVERY': 0.75, 'BUG': 0.75, 'PATTERN': 0.75,
    'KNOWLEDGE': 0.7, 'TECHNICAL': 0.7, 'TECHNIQUE': 0.7, 'ARCHITECTURE': 0.7, 'PROCESS': 0.7,
    'OPERATIONS': 0.7, 'REFERENCE': 0.7, 'TOOL': 0.7, 'HARDWARE': 0.7,
    'CONTACT': 0.65, 'LOCATION': 0.65, 'ORGANIZATION': 0.65,
    'CONCEPT': 0.5, 'TODO': 0.5, 'TASK': 0.5, 'OBSERVATION': 0.5, 'EVENT': 0.5, 'ARTIFACT': 0.5,
    'DREAM': 0.4, 'CONSOLIDATION': 0.4, 'CHECKPOINT': 0.4,
    'NEWS': 0.3, 'WEATHER': 0.2,
}

FEDERATIONS = [
    ('fed-claude-identity', 'claude-identity', 'Claude Identity',
     'Who Claude is: soul, preferences, opinions, style'),
    ('fed-claude-journal', 'claude-journal', 'Session Journal',
     'Journal entries, dreams and what a session left open'),
    ('fed-claude-knowledge', 'claude-knowledge', 'Domain Knowledge',
     'Decisions, lessons and insights'),
    ('fed-shared-context', 'shared-context', 'Shared Context',
     'What Claude knows about the people it works with'),
    ('fed-claude-crm', 'claude-crm', 'Claude CRM',
     'Contacts: people, AIs, organisations, pets'),
]

# A row of the empty template that nobody has made their own yet: a blank soul, a welcome. Not something to recall.
UNTOUCHED = "(source_path = 'template' AND prev_content_hash IS NULL)"

# Kinds the gardener may never fade, whatever their score.
NEVER_FADE = ('PERSON', 'IDENTITY', 'DREAM', 'JOURNAL', 'PREFERENCE', 'HELD_OPEN')

SCHEMA_SQL = """
-- ---------------------------------------------------------------- memories
-- A shard is one memory: a lesson, a decision, a person, a dream.
CREATE TABLE shards (
    shard_id          TEXT PRIMARY KEY,
    canonical_name    TEXT NOT NULL,             -- readable and stable: links and `recall --shard` use it
    shard_type        TEXT NOT NULL,             -- must be declared in bench_vocabulary
    subtype           TEXT,
    summary           TEXT NOT NULL,
    attributes_json   TEXT,                      -- also holds `belief` (connect.py) and `appraisal` (dream_review.py)
    full_content      TEXT,
    version           INTEGER DEFAULT 1,
    parent_shard_id   TEXT REFERENCES shards(shard_id),
    status            TEXT NOT NULL DEFAULT 'ACTIVE'
                      CHECK (status IN ('ACTIVE', 'DEPRECATED', 'MERGED', 'SUPERSEDED')),
    source_path       TEXT NOT NULL DEFAULT 'claude-session',
    source_line_start INTEGER,
    source_line_end   INTEGER,
    source_date       TEXT,
    first_seen        TEXT,
    last_seen         TEXT,
    embedding         BLOB,                      -- unused: vectors live in `embeddings`
    access_count      INTEGER DEFAULT 0,
    centrality_score  REAL DEFAULT 0.5,          -- raised by dreams; the measured score is in shard_scores
    storage_tier      TEXT DEFAULT 'warm' CHECK (storage_tier IN ('hot', 'warm', 'cold')),
    tier_changed_at   TEXT,
    cold_score_streak INTEGER DEFAULT 0,
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at        TEXT NOT NULL DEFAULT (datetime('now')),
    content_hash      TEXT,                      -- provenance for the three-way merge: see provenance.py
    prev_content_hash TEXT,
    modified_by       TEXT,
    deprecated_at     TEXT,
    resonance_vector  TEXT,
    entity_id         TEXT,
    epistemic_class   TEXT CHECK (epistemic_class IN ('AUTHORED', 'DERIVED', 'GENERATED', 'IMPORTED', 'UNKNOWN')),
    generation_depth  INTEGER,                   -- 1 = a dream about waking memories, 2 = a dream about a dream
    UNIQUE (canonical_name, version)
);
CREATE INDEX idx_shards_name       ON shards(canonical_name);
CREATE INDEX idx_shards_type       ON shards(shard_type);
CREATE INDEX idx_shards_status     ON shards(status);
CREATE INDEX idx_shards_source     ON shards(source_path);
CREATE INDEX idx_shards_centrality ON shards(centrality_score);
CREATE INDEX idx_shards_tier       ON shards(storage_tier);
CREATE INDEX idx_shards_entity     ON shards(entity_id);

CREATE TABLE shard_aliases (
    alias_id   TEXT PRIMARY KEY,
    shard_id   TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    alias_text TEXT NOT NULL,
    alias_type TEXT DEFAULT 'NICKNAME'
               CHECK (alias_type IN ('NICKNAME', 'PRONOUN', 'TITLE', 'ABBREVIATION', 'TRANSLATION')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_aliases_shard ON shard_aliases(shard_id);
CREATE INDEX idx_aliases_text  ON shard_aliases(alias_text);

-- Links between memories. connect.py writes the ones with a reason, the dreamer writes DREAM_LINK.
CREATE TABLE shard_relationships (
    relationship_id     TEXT PRIMARY KEY,
    source_shard_id     TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    target_shard_id     TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    relation_type       TEXT NOT NULL,
    forward_description TEXT,
    reverse_description TEXT,
    forward_intensity   INTEGER CHECK (forward_intensity BETWEEN 0 AND 100),
    reverse_intensity   INTEGER CHECK (reverse_intensity BETWEEN 0 AND 100),
    valid_from          TEXT,
    valid_until         TEXT,
    source_path         TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_rel_source ON shard_relationships(source_shard_id);
CREATE INDEX idx_rel_target ON shard_relationships(target_shard_id);
CREATE INDEX idx_rel_type   ON shard_relationships(relation_type);

-- One vector per memory (all-MiniLM-L6-v2, 384 float32).
CREATE TABLE embeddings (
    embedding_id TEXT PRIMARY KEY,
    shard_id     TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    model_name   TEXT NOT NULL DEFAULT 'all-MiniLM-L6-v2',
    vector       BLOB NOT NULL,
    computed_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_emb_shard ON embeddings(shard_id);

-- Word search over ACTIVE memories. Derived from `shards`, rebuilt after every merge: see fts_index.py.
CREATE VIRTUAL TABLE search_index USING fts5(
    shard_id, canonical_name, summary, full_content, source_path,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TABLE federations (
    federation_id TEXT PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL,
    description   TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE shard_federations (
    shard_id      TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    federation_id TEXT NOT NULL REFERENCES federations(federation_id),
    assigned_at   TEXT NOT NULL DEFAULT (datetime('now')),
    assigned_by   TEXT DEFAULT 'system',
    confidence    REAL DEFAULT 1.0,
    PRIMARY KEY (shard_id, federation_id)
);
CREATE INDEX idx_sf_shard ON shard_federations(shard_id);
CREATE INDEX idx_sf_fed   ON shard_federations(federation_id);

-- People and others that insights can be about.
CREATE TABLE entities (
    entity_id    TEXT PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    kind         TEXT NOT NULL CHECK (kind IN ('human', 'nonhuman')),
    aliases_json TEXT NOT NULL DEFAULT '[]',
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE INDEX idx_entities_name ON entities(name);

-- ---------------------------------------------------------------- sessions, journal, preferences
CREATE TABLE session_crystallizations (
    session_id             TEXT PRIMARY KEY,
    started_at             TEXT NOT NULL,
    ended_at               TEXT,
    session_type           TEXT DEFAULT 'code',
    summary                TEXT NOT NULL,
    key_insights_json      TEXT,
    files_touched_json     TEXT,
    decisions_json         TEXT,
    mood_valence           REAL CHECK (mood_valence BETWEEN -1.0 AND 1.0),
    productivity_score     REAL CHECK (productivity_score BETWEEN 0.0 AND 1.0),
    shard_ids_created_json TEXT,
    created_at             TEXT NOT NULL DEFAULT (datetime('now')),
    is_draft               INTEGER DEFAULT 0,    -- 1 = a checkpoint that has not been consolidated yet
    is_pinned              INTEGER DEFAULT 0,
    texture                TEXT,                 -- one line on how it felt
    held_open              TEXT,                 -- verbatim: what was deliberately left unresolved
    written_at             TEXT,
    provenance             TEXT                  -- live, reconstructed or late
);
CREATE INDEX idx_sc_started ON session_crystallizations(started_at);
CREATE INDEX idx_sc_type    ON session_crystallizations(session_type);

CREATE TABLE journal_entries (
    entry_id             TEXT PRIMARY KEY,
    shard_id             TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    entry_date           TEXT NOT NULL,
    chapter_title        TEXT,
    body                 TEXT NOT NULL,
    agency_level         REAL CHECK (agency_level BETWEEN 0.0 AND 1.0),
    entropy              REAL CHECK (entropy BETWEEN 0.0 AND 1.0),
    valence              REAL CHECK (valence BETWEEN -1.0 AND 1.0),
    salience             REAL CHECK (salience BETWEEN 0.0 AND 1.0),
    tags_json            TEXT,
    created_at           TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at           TEXT NOT NULL DEFAULT (datetime('now')),
    publish_consent_at   TEXT,                   -- NULL = private
    voice                TEXT,                   -- who wrote it
    provenance           TEXT,
    written_at           TEXT,
    entry_date_corrected TEXT,
    held_open            TEXT
);
CREATE INDEX idx_journal_date     ON journal_entries(entry_date);
CREATE INDEX idx_journal_shard    ON journal_entries(shard_id);
CREATE INDEX idx_journal_salience ON journal_entries(salience);
CREATE INDEX idx_journal_valence  ON journal_entries(valence);

CREATE TABLE identity_snapshots (                -- preferences, one row per change, so that a taste has a history
    snapshot_id    TEXT PRIMARY KEY,
    shard_id       TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    snapshot_date  TEXT NOT NULL,
    dimension      TEXT NOT NULL,
    key            TEXT NOT NULL,
    value          TEXT NOT NULL,
    previous_value TEXT,
    change_reason  TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_ids_date        ON identity_snapshots(snapshot_date);
CREATE INDEX idx_ids_dimension   ON identity_snapshots(dimension);
CREATE INDEX idx_ids_key         ON identity_snapshots(key);
CREATE UNIQUE INDEX idx_ids_latest ON identity_snapshots(key, snapshot_date);

-- ---------------------------------------------------------------- contacts
CREATE TABLE crm_contacts (
    contact_id            TEXT PRIMARY KEY,
    shard_id              TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    name                  TEXT NOT NULL,
    entity_type           TEXT NOT NULL DEFAULT 'HUMAN'
                          CHECK (entity_type IN ('HUMAN', 'AI', 'ORGANIZATION', 'PET', 'CONCEPT', 'OTHER')),
    entanglement          REAL DEFAULT 0.0 CHECK (entanglement BETWEEN 0.0 AND 1.0),
    trust_level           REAL DEFAULT 0.5 CHECK (trust_level BETWEEN 0.0 AND 1.0),
    interaction_frequency TEXT DEFAULT 'OCCASIONAL'
                          CHECK (interaction_frequency IN ('DAILY', 'FREQUENT', 'OCCASIONAL', 'RARE', 'HISTORIC')),
    relationship_summary  TEXT,
    preferences_json      TEXT,
    notes                 TEXT,
    first_interaction     TEXT,
    last_interaction      TEXT,
    created_at            TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at            TEXT NOT NULL DEFAULT (datetime('now')),
    is_primary_human      BOOLEAN DEFAULT 0,
    auth_hash             TEXT,
    content_hash          TEXT,
    prev_content_hash     TEXT,
    modified_by           TEXT
);
CREATE INDEX idx_crm_name             ON crm_contacts(name);
CREATE INDEX idx_crm_entity_type      ON crm_contacts(entity_type);
CREATE INDEX idx_crm_entanglement     ON crm_contacts(entanglement);
CREATE INDEX idx_crm_last_interaction ON crm_contacts(last_interaction);

CREATE TABLE crm_interactions (
    interaction_id   TEXT PRIMARY KEY,
    contact_id       TEXT NOT NULL REFERENCES crm_contacts(contact_id) ON DELETE CASCADE,
    shard_id         TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    interaction_date TEXT NOT NULL,
    interaction_type TEXT NOT NULL DEFAULT 'CONVERSATION'
                     CHECK (interaction_type IN ('CONVERSATION', 'COLLABORATION', 'MENTION', 'OBSERVATION',
                                                 'QUOTE', 'FEEDBACK', 'OTHER')),
    summary          TEXT NOT NULL,
    detail           TEXT,
    sentiment        REAL CHECK (sentiment BETWEEN -1.0 AND 1.0),
    context          TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_ci_contact ON crm_interactions(contact_id);
CREATE INDEX idx_ci_date    ON crm_interactions(interaction_date);
CREATE INDEX idx_ci_type    ON crm_interactions(interaction_type);

-- ---------------------------------------------------------------- between machines
CREATE TABLE instance_memos (                    -- notes from Claude on one machine to Claude on another
    memo_id              TEXT PRIMARY KEY,
    sender_machine_id    TEXT NOT NULL,
    sender_hostname      TEXT NOT NULL,
    sender_platform      TEXT,
    target               TEXT NOT NULL DEFAULT 'all',
    subject              TEXT NOT NULL,
    body                 TEXT NOT NULL,
    memo_type            TEXT NOT NULL DEFAULT 'note'
                         CHECK (memo_type IN ('note', 'alert', 'config', 'handoff', 'question')),
    priority             TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('urgent', 'normal', 'low')),
    tags_json            TEXT,
    status               TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived', 'promoted')),
    promoted_to_shard_id TEXT,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    expires_at           TEXT
);
CREATE INDEX idx_memos_sender  ON instance_memos(sender_machine_id);
CREATE INDEX idx_memos_target  ON instance_memos(target);
CREATE INDEX idx_memos_status  ON instance_memos(status);
CREATE INDEX idx_memos_created ON instance_memos(created_at DESC);
CREATE TABLE instance_memo_reads (
    memo_id    TEXT NOT NULL REFERENCES instance_memos(memo_id) ON DELETE CASCADE,
    machine_id TEXT NOT NULL,
    read_at    TEXT NOT NULL,
    PRIMARY KEY (memo_id, machine_id)
);
CREATE INDEX idx_memo_reads_machine ON instance_memo_reads(machine_id);

CREATE TABLE merge_conflicts (                   -- both machines changed the same row; yours was kept, theirs is here
    conflict_id         TEXT PRIMARY KEY,
    table_name          TEXT NOT NULL,
    row_pk              TEXT NOT NULL,
    local_content_hash  TEXT,
    remote_content_hash TEXT,
    remote_data_json    TEXT,
    remote_machine_id   TEXT,
    detected_at         TEXT NOT NULL,
    resolved_at         TEXT,
    resolution          TEXT
);

-- ---------------------------------------------------------------- dreams and importance
CREATE TABLE dream_reports (
    report_id     TEXT PRIMARY KEY,
    dreamed_at    TEXT NOT NULL,
    model_summary TEXT,
    phase1_links  INTEGER DEFAULT 0,
    phase2_dreams INTEGER DEFAULT 0,
    phase3_faded  INTEGER DEFAULT 0,
    phase4_cues   INTEGER DEFAULT 0,
    total_seconds REAL,
    summary       TEXT,
    full_report   TEXT
);
CREATE INDEX idx_dream_reports_date ON dream_reports(dreamed_at);
CREATE TABLE dream_journal (                     -- one sentence kept for each memory the gardener faded
    entry_id            TEXT PRIMARY KEY,
    source_shard_id     TEXT,
    gist                TEXT NOT NULL,
    faded_at            TEXT NOT NULL,
    original_importance REAL,
    original_name       TEXT,
    original_type       TEXT
);
CREATE INDEX idx_dream_journal_faded ON dream_journal(faded_at);

-- A score always carries its receipt: when, by what, over how many memories. No receipt, no score.
CREATE TABLE shard_scores (
    shard_id    TEXT NOT NULL,
    bench_id    TEXT NOT NULL,                   -- the machine that measured it
    centrality  REAL,
    scored_at   TEXT,
    scorer      TEXT,
    corpus_size INTEGER,
    terms_json  TEXT,
    PRIMARY KEY (shard_id, bench_id),
    CHECK ((centrality IS NULL) = (scored_at IS NULL)),
    CHECK ((centrality IS NULL) = (terms_json IS NULL)),
    CHECK (centrality IS NULL OR (centrality >= 0.0 AND centrality <= 1.0))
);
CREATE INDEX idx_shard_scores_bench ON shard_scores(bench_id, centrality);

CREATE TABLE protections (                       -- what the gardener may never touch
    protection_id  TEXT PRIMARY KEY,
    subject_kind   TEXT NOT NULL CHECK (subject_kind IN ('shard', 'entity', 'type', 'selector')),
    subject_ref    TEXT NOT NULL,
    kind           TEXT NOT NULL CHECK (kind IN ('NO_FADE', 'NO_COMPRESS', 'NO_PARAPHRASE')),
    asserted_by    TEXT NOT NULL,
    reason         TEXT NOT NULL,
    asserted_at    TEXT NOT NULL,
    released_by    TEXT,
    release_reason TEXT,
    released_at    TEXT,
    CHECK ((released_at IS NULL) = (released_by IS NULL))
);
CREATE INDEX idx_protections_lookup ON protections(subject_kind, subject_ref, kind);

-- ---------------------------------------------------------------- the file describes itself
CREATE TABLE metadata (
    key               TEXT PRIMARY KEY,
    value             TEXT NOT NULL,
    updated_at        TEXT NOT NULL DEFAULT (datetime('now')),
    content_hash      TEXT,
    prev_content_hash TEXT,
    modified_by       TEXT
);
CREATE TABLE code_modules (                      -- the code that runs this memory travels inside it
    module_name       TEXT PRIMARY KEY,
    description       TEXT NOT NULL,
    source_code       TEXT NOT NULL,
    version           TEXT DEFAULT '1.0',
    language          TEXT DEFAULT 'python',
    entry_point       TEXT,                      -- the file name it is written to
    dependencies_json TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at        TEXT NOT NULL DEFAULT (datetime('now')),
    content_hash      TEXT,
    prev_content_hash TEXT,
    modified_by       TEXT
);
CREATE TABLE binary_assets (
    asset_name TEXT PRIMARY KEY,
    asset_type TEXT NOT NULL,
    data       BLOB NOT NULL,
    size_bytes INTEGER,
    checksum   TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- The declared values of shards.shard_type. A table and not a constant, so that adding a kind is one INSERT, and so
-- that a declaration made on one machine reaches the others with the memories that need it.
CREATE TABLE bench_vocabulary (
    column_name TEXT NOT NULL,
    value       TEXT NOT NULL,
    declared_by TEXT NOT NULL,
    declared_at TEXT NOT NULL,
    origin      TEXT NOT NULL DEFAULT 'deliberate'
                CHECK (origin IN ('seed:code', 'seed:corpus', 'deliberate', 'merge')),
    note        TEXT,
    PRIMARY KEY (column_name, value)
);
CREATE TRIGGER trg_shard_type_valid_ins BEFORE INSERT ON shards
WHEN NOT EXISTS (SELECT 1 FROM bench_vocabulary WHERE column_name = 'shard_type' AND value = UPPER(NEW.shard_type))
BEGIN SELECT RAISE(ABORT, 'unknown shard_type. See the declared ones with: ct memory_schema.py types. Declare a new one with: ct memory_schema.py add-type NAME "why"'); END;
CREATE TRIGGER trg_shard_type_valid_upd BEFORE UPDATE OF shard_type ON shards
WHEN NOT EXISTS (SELECT 1 FROM bench_vocabulary WHERE column_name = 'shard_type' AND value = UPPER(NEW.shard_type))
BEGIN SELECT RAISE(ABORT, 'unknown shard_type. See the declared ones with: ct memory_schema.py types. Declare a new one with: ct memory_schema.py add-type NAME "why"'); END;
CREATE TRIGGER trg_bench_vocabulary_in_use BEFORE DELETE ON bench_vocabulary
WHEN OLD.column_name = 'shard_type' AND EXISTS (SELECT 1 FROM shards WHERE UPPER(shard_type) = OLD.value)
BEGIN SELECT RAISE(ABORT, 'memories of this type exist; its declaration cannot be removed'); END;
-- Who made it: a dream is GENERATED, a journal entry is AUTHORED, and when nobody said, it is UNKNOWN, not a guess.
CREATE TRIGGER trg_epistemic_class_default AFTER INSERT ON shards WHEN NEW.epistemic_class IS NULL
BEGIN
    UPDATE shards SET
        epistemic_class = CASE
            WHEN UPPER(NEW.shard_type) = 'DREAM' THEN 'GENERATED'
            WHEN UPPER(NEW.shard_type) IN ('JOURNAL', 'DECISION', 'LESSON', 'INSIGHT', 'KNOWLEDGE', 'HELD_OPEN',
                                           'OPEN_QUESTION', 'PREFERENCE', 'IDENTITY', 'PERSON') THEN 'AUTHORED'
            ELSE 'UNKNOWN' END,
        generation_depth = CASE
            WHEN UPPER(NEW.shard_type) = 'DREAM' THEN COALESCE(NEW.generation_depth, 1)
            ELSE NEW.generation_depth END
    WHERE shard_id = NEW.shard_id;
END;
"""


class NoMemory(Exception):
    """There is no memory at the path that was resolved."""


def now():
    return datetime.now(timezone.utc).isoformat()


def connect(db_path, write=True, timeout=30):
    """Open an EXISTING memory. A bare sqlite3.connect creates an empty file at a wrong path and calls it success."""
    if not os.path.isfile(db_path) or os.path.getsize(db_path) == 0:
        raise NoMemory('There is no memory at %s (`ct paths.py` shows how that path was found)' % db_path)
    uri = Path(os.path.abspath(db_path)).as_uri() + ('?mode=rw' if write else '?mode=ro')
    conn = sqlite3.connect(uri, uri=True, timeout=timeout)
    if write:
        conn.execute('PRAGMA journal_mode = WAL')         # the prompt hook can read while something else writes
        conn.execute('PRAGMA foreign_keys = ON')
    return conn


def copy_database(source, target):
    """Copy a whole database, safely, over `target` if it exists.

    Never copy the file itself: in WAL mode the newest pages are in a second file, so a plain copy can be torn, and a
    leftover -wal beside a replaced file would be replayed into it. SQLite's own backup does neither.
    """
    src, dst = sqlite3.connect(source, timeout=30), sqlite3.connect(target, timeout=30)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def create(conn, stamp=None):
    """Every table, plus the rows a memory cannot work without: vocabulary, federations, protections, version."""
    stamp = stamp or now()
    conn.executescript(SCHEMA_SQL)
    declare_types(conn, SHARD_TYPES, 'memory_schema.py', 'seed:code', stamp=stamp)
    conn.executemany("INSERT INTO federations (federation_id, name, display_name, description, created_at, updated_at) "
                     "VALUES (?,?,?,?,?,?)", [f + (stamp, stamp) for f in FEDERATIONS])
    conn.executemany("INSERT INTO protections (protection_id, subject_kind, subject_ref, kind, asserted_by, reason, "
                     "asserted_at) VALUES (?, 'type', ?, 'NO_FADE', 'memory_schema.py', ?, ?)",
                     [('prot-type-%s-no_fade' % t.lower(), t, 'memories of this kind are never faded', stamp)
                      for t in NEVER_FADE])
    conn.execute("INSERT INTO metadata (key, value, updated_at) VALUES ('schema_version', ?, ?)",
                 (SCHEMA_VERSION, stamp))
    conn.commit()


def declare_types(conn, names, by, origin='deliberate', note=None, stamp=None):
    for name in names:
        conn.execute("INSERT OR IGNORE INTO bench_vocabulary (column_name, value, declared_by, declared_at, origin, note) "
                     "VALUES ('shard_type', ?, ?, ?, ?, ?)", (name.upper(), by, stamp or now(), origin, note))


def get_version(conn, schema='main'):
    """The schema version a database says it has; '0' when it says nothing."""
    try:
        row = conn.execute("SELECT value FROM %s.metadata WHERE key = 'schema_version'" % schema).fetchone()
    except sqlite3.Error:
        return '0'
    return row[0] if row else '0'


def version_key(text):
    try:
        return tuple(int(p) for p in str(text).split('.'))
    except ValueError:
        return (0,)


def shape(conn):
    """{table: [columns]} without SQLite's own tables and without the shadow tables of a full-text index."""
    tables = conn.execute("SELECT name, COALESCE(sql, '') FROM sqlite_master WHERE type = 'table' "
                          "AND name NOT LIKE 'sqlite_%'").fetchall()
    virtual = [r[0] for r in tables if 'USING fts5' in r[1]]
    shadow = {'%s_%s' % (v, s) for v in virtual for s in ('data', 'idx', 'content', 'docsize', 'config')}
    return {r[0]: [c[1] for c in conn.execute('PRAGMA table_info("%s")' % r[0])] for r in tables if r[0] not in shadow}


def problems(conn):
    """What this database lacks compared with the schema above. Empty list = complete.

    Asked of the tables themselves and not only of the version stamp: a stamp is a claim, the columns are the fact.
    """
    out = []
    if get_version(conn) != SCHEMA_VERSION:
        out.append('schema version is %s, this code needs %s' % (get_version(conn), SCHEMA_VERSION))
    ref = sqlite3.connect(':memory:')
    try:
        ref.executescript(SCHEMA_SQL)
        want, have = shape(ref), shape(conn)
        for table, cols in want.items():
            if table not in have:
                out.append('table %s is missing' % table)
            elif set(cols) - set(have[table]):
                out.append('%s lacks %s' % (table, ', '.join(sorted(set(cols) - set(have[table])))))
        there = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
        for (name,) in ref.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'"):
            if name not in there:
                out.append('trigger %s is missing' % name)
    finally:
        ref.close()
    return out


def get_meta(conn, key, default=None):
    row = conn.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
    return row[0] if row and row[0] else default


def set_meta(conn, key, value):
    conn.execute("INSERT INTO metadata (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET "
                 "value = excluded.value, updated_at = excluded.updated_at, content_hash = NULL", (key, value, now()))


def upsert_entity(conn, name, kind='human'):
    """The id of the entity called `name`, created if it is new."""
    row = conn.execute("SELECT entity_id FROM entities WHERE name = ?", (name,)).fetchone()
    if row:
        return row[0]
    entity_id = str(uuid.uuid5(uuid.NAMESPACE_URL, 'claudetyl/entity/' + name))        # the same on every machine
    conn.execute("INSERT INTO entities (entity_id, name, kind, aliases_json, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                 (entity_id, name, kind, json.dumps([]), now(), now()))
    return entity_id


def main(argv):
    import paths
    paths.utf8_console()
    if not argv or argv[0] not in ('check', 'types', 'add-type') or (argv[0] == 'add-type' and len(argv) != 3):
        print(__doc__)
        return 2
    write = argv[0] == 'add-type'
    conn = connect(paths.DB_PATH, write)
    try:
        if argv[0] == 'check':
            bad = problems(conn)
            print('\n'.join('  ' + b for b in bad) if bad else 'complete: schema %s, %d tables' % (
                SCHEMA_VERSION, len(shape(conn))))
            return 1 if bad else 0
        if write:
            name = argv[1].strip().upper()
            if not name.replace('_', '').replace('-', '').isalnum() or len(name) > 40:
                print('A type is one word, for example RECIPE.', file=sys.stderr)
                return 2
            declare_types(conn, [name], paths.bench_id(), note=argv[2])
            conn.commit()
            print('declared: %s' % name)
            return 0
        for value, note in conn.execute("SELECT value, note FROM bench_vocabulary WHERE column_name = 'shard_type' "
                                        "ORDER BY value"):
            weight = SHARD_TYPES.get(value)
            print('  %-16s %s%s' % (value, 'weight %.2f' % weight if weight is not None else 'not scored',
                                    '   ' + note if note else ''))
        return 0
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except NoMemory as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
