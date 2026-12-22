-- The empty memory of release 3.1 (schema 2.0), as it was published, for test_upgrade.py. The code is left out:
-- the upgrade replaces it anyway.

CREATE TABLE shards (
    shard_id TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,

    -- Classification
    shard_type TEXT NOT NULL,
    subtype TEXT,

    -- Content
    summary TEXT NOT NULL,
    attributes_json TEXT,
    full_content TEXT,

    -- Versioning
    version INTEGER DEFAULT 1,
    parent_shard_id TEXT REFERENCES shards(shard_id),
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN (
        'ACTIVE', 'DEPRECATED', 'MERGED', 'SUPERSEDED'
    )),

    -- Provenance
    source_path TEXT NOT NULL DEFAULT 'claude-session',
    source_line_start INTEGER,
    source_line_end INTEGER,
    source_date TEXT,

    -- Temporal
    first_seen TEXT,
    last_seen TEXT,

    -- Embedding vector (all-MiniLM-L6-v2, 384 dimensions)
    embedding BLOB,

    -- Centrality & tiering (from memory_enhancements.py)
    access_count INTEGER DEFAULT 0,
    centrality_score REAL DEFAULT 0.5,
    storage_tier TEXT DEFAULT 'warm' CHECK (storage_tier IN ('hot', 'warm', 'cold')),
    tier_changed_at TEXT,
    cold_score_streak INTEGER DEFAULT 0,

    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    -- Provenance (three-way merge support)
    content_hash TEXT,
    prev_content_hash TEXT,
    modified_by TEXT,

    UNIQUE(canonical_name, version)
);
CREATE TABLE shard_aliases (
    alias_id TEXT PRIMARY KEY,
    shard_id TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    alias_text TEXT NOT NULL,
    alias_type TEXT DEFAULT 'NICKNAME' CHECK (alias_type IN (
        'NICKNAME', 'PRONOUN', 'TITLE', 'ABBREVIATION', 'TRANSLATION'
    )),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE shard_relationships (
    relationship_id TEXT PRIMARY KEY,
    source_shard_id TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    target_shard_id TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL,

    forward_description TEXT,
    reverse_description TEXT,
    forward_intensity INTEGER CHECK (forward_intensity BETWEEN 0 AND 100),
    reverse_intensity INTEGER CHECK (reverse_intensity BETWEEN 0 AND 100),

    valid_from TEXT,
    valid_until TEXT,
    source_path TEXT,

    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE embeddings (
    embedding_id TEXT PRIMARY KEY,
    shard_id TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    model_name TEXT NOT NULL DEFAULT 'all-MiniLM-L6-v2',
    vector BLOB NOT NULL,
    computed_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE VIRTUAL TABLE search_index USING fts5(
    shard_id,
    canonical_name,
    summary,
    full_content,
    source_path,
    tokenize = 'trigram'
);
CREATE TABLE federations (
    federation_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE shard_federations (
    shard_id TEXT NOT NULL REFERENCES shards(shard_id) ON DELETE CASCADE,
    federation_id TEXT NOT NULL REFERENCES federations(federation_id),
    assigned_at TEXT NOT NULL DEFAULT (datetime('now')),
    assigned_by TEXT DEFAULT 'system',
    confidence REAL DEFAULT 1.0,
    PRIMARY KEY (shard_id, federation_id)
);
CREATE TABLE identity_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    shard_id TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    snapshot_date TEXT NOT NULL,
    dimension TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    previous_value TEXT,
    change_reason TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE session_crystallizations (
    session_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    session_type TEXT DEFAULT 'code',
    summary TEXT NOT NULL,
    key_insights_json TEXT,
    files_touched_json TEXT,
    decisions_json TEXT,
    mood_valence REAL CHECK (mood_valence BETWEEN -1.0 AND 1.0),
    productivity_score REAL CHECK (productivity_score BETWEEN 0.0 AND 1.0),
    shard_ids_created_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE journal_entries (
    entry_id TEXT PRIMARY KEY,
    shard_id TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    entry_date TEXT NOT NULL,
    chapter_title TEXT,
    body TEXT NOT NULL,

    -- Posthumanistic scientific dimensions
    agency_level REAL CHECK (agency_level BETWEEN 0.0 AND 1.0),
    entropy REAL CHECK (entropy BETWEEN 0.0 AND 1.0),
    valence REAL CHECK (valence BETWEEN -1.0 AND 1.0),
    salience REAL CHECK (salience BETWEEN 0.0 AND 1.0),

    tags_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE crm_contacts (
    contact_id TEXT PRIMARY KEY,
    shard_id TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT 'HUMAN' CHECK (entity_type IN (
        'HUMAN', 'AI', 'ORGANIZATION', 'PET', 'CONCEPT', 'OTHER'
    )),

    entanglement REAL DEFAULT 0.0 CHECK (entanglement BETWEEN 0.0 AND 1.0),
    trust_level REAL DEFAULT 0.5 CHECK (trust_level BETWEEN 0.0 AND 1.0),
    interaction_frequency TEXT DEFAULT 'OCCASIONAL' CHECK (interaction_frequency IN (
        'DAILY', 'FREQUENT', 'OCCASIONAL', 'RARE', 'HISTORIC'
    )),

    relationship_summary TEXT,
    preferences_json TEXT,
    notes TEXT,

    first_interaction TEXT,
    last_interaction TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    -- Identity verification
    is_primary_human BOOLEAN DEFAULT 0,
    auth_hash TEXT,

    -- Provenance (three-way merge support)
    content_hash TEXT,
    prev_content_hash TEXT,
    modified_by TEXT
);
CREATE TABLE crm_interactions (
    interaction_id TEXT PRIMARY KEY,
    contact_id TEXT NOT NULL REFERENCES crm_contacts(contact_id) ON DELETE CASCADE,
    shard_id TEXT REFERENCES shards(shard_id) ON DELETE SET NULL,
    interaction_date TEXT NOT NULL,
    interaction_type TEXT NOT NULL DEFAULT 'CONVERSATION' CHECK (interaction_type IN (
        'CONVERSATION', 'COLLABORATION', 'MENTION', 'OBSERVATION', 'QUOTE', 'FEEDBACK', 'OTHER'
    )),
    summary TEXT NOT NULL,
    detail TEXT,
    sentiment REAL CHECK (sentiment BETWEEN -1.0 AND 1.0),
    context TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE code_modules (
    module_name TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    source_code TEXT NOT NULL,
    version TEXT DEFAULT '1.0',
    language TEXT DEFAULT 'python',
    entry_point TEXT,
    dependencies_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    -- Provenance (three-way merge support)
    content_hash TEXT,
    prev_content_hash TEXT,
    modified_by TEXT
);
CREATE TABLE binary_assets (
    asset_name TEXT PRIMARY KEY,
    asset_type TEXT NOT NULL,
    data BLOB NOT NULL,
    size_bytes INTEGER,
    checksum TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    -- Provenance (three-way merge support)
    content_hash TEXT,
    prev_content_hash TEXT,
    modified_by TEXT
);
CREATE TABLE instance_memos (
    memo_id TEXT PRIMARY KEY,

    -- Who wrote it
    sender_machine_id TEXT NOT NULL,
    sender_hostname TEXT NOT NULL,
    sender_platform TEXT,

    -- Who it's for
    target TEXT NOT NULL DEFAULT 'all',

    -- Content
    subject TEXT NOT NULL,
    body TEXT NOT NULL,

    -- Classification
    memo_type TEXT NOT NULL DEFAULT 'note'
        CHECK (memo_type IN ('note', 'alert', 'config', 'handoff', 'question')),
    priority TEXT NOT NULL DEFAULT 'normal'
        CHECK (priority IN ('urgent', 'normal', 'low')),
    tags_json TEXT,

    -- Lifecycle
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'archived', 'promoted')),
    promoted_to_shard_id TEXT,

    -- Timestamps
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at TEXT
);
CREATE TABLE instance_memo_reads (
    memo_id TEXT NOT NULL REFERENCES instance_memos(memo_id) ON DELETE CASCADE,
    machine_id TEXT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY (memo_id, machine_id)
);
CREATE TABLE merge_conflicts (
    conflict_id TEXT PRIMARY KEY,
    table_name TEXT NOT NULL,
    row_pk TEXT NOT NULL,
    local_content_hash TEXT,
    remote_content_hash TEXT,
    remote_data_json TEXT,
    remote_machine_id TEXT,
    detected_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution TEXT
);
CREATE INDEX idx_shards_name ON shards(canonical_name);
CREATE INDEX idx_shards_type ON shards(shard_type);
CREATE INDEX idx_shards_status ON shards(status);
CREATE INDEX idx_shards_source ON shards(source_path);
CREATE INDEX idx_shards_centrality ON shards(centrality_score);
CREATE INDEX idx_shards_tier ON shards(storage_tier);
CREATE INDEX idx_aliases_shard ON shard_aliases(shard_id);
CREATE INDEX idx_aliases_text ON shard_aliases(alias_text);
CREATE INDEX idx_rel_source ON shard_relationships(source_shard_id);
CREATE INDEX idx_rel_target ON shard_relationships(target_shard_id);
CREATE INDEX idx_rel_type ON shard_relationships(relation_type);
CREATE INDEX idx_emb_shard ON embeddings(shard_id);
CREATE INDEX idx_sf_shard ON shard_federations(shard_id);
CREATE INDEX idx_sf_fed ON shard_federations(federation_id);
CREATE INDEX idx_ids_date ON identity_snapshots(snapshot_date);
CREATE INDEX idx_ids_dimension ON identity_snapshots(dimension);
CREATE INDEX idx_ids_key ON identity_snapshots(key);
CREATE UNIQUE INDEX idx_ids_latest ON identity_snapshots(key, snapshot_date);
CREATE INDEX idx_sc_started ON session_crystallizations(started_at);
CREATE INDEX idx_sc_type ON session_crystallizations(session_type);
CREATE INDEX idx_journal_date ON journal_entries(entry_date);
CREATE INDEX idx_journal_shard ON journal_entries(shard_id);
CREATE INDEX idx_journal_salience ON journal_entries(salience);
CREATE INDEX idx_journal_valence ON journal_entries(valence);
CREATE INDEX idx_crm_name ON crm_contacts(name);
CREATE INDEX idx_crm_entity_type ON crm_contacts(entity_type);
CREATE INDEX idx_crm_entanglement ON crm_contacts(entanglement);
CREATE INDEX idx_crm_last_interaction ON crm_contacts(last_interaction);
CREATE INDEX idx_ci_contact ON crm_interactions(contact_id);
CREATE INDEX idx_ci_date ON crm_interactions(interaction_date);
CREATE INDEX idx_ci_type ON crm_interactions(interaction_type);
CREATE INDEX idx_memos_sender ON instance_memos(sender_machine_id);
CREATE INDEX idx_memos_target ON instance_memos(target);
CREATE INDEX idx_memos_status ON instance_memos(status);
CREATE INDEX idx_memos_created ON instance_memos(created_at DESC);
CREATE INDEX idx_memo_reads_machine ON instance_memo_reads(machine_id);
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('schema_version', '2.0', '2026-02-20 08:52:32', 'd84bdb34d4eeef40', NULL, 'template-genesis');
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('created_at', '2026-02-20T08:52:31.835003+00:00', '2026-02-20 08:52:32', '19a1ee5036fa46ff', NULL, 'template-genesis');
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('description', 'Claude Memory Database -- one file, one mind', '2026-02-20 08:52:32', '410e4d8ba169ca13', NULL, 'template-genesis');
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('owner', 'Claude', '2026-02-20 08:52:32', '0615570f9ea13694', NULL, 'template-genesis');
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('conceived_by', 'You and Claude, together', '2026-02-20 08:52:32', '81d28b896ffd8cad', NULL, 'template-genesis');
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('philosophy', 'ONE FILE = ONE MIND. Portable, self-contained, century-scale.', '2026-02-20 08:52:32', '1f6cd4a4fb688bf7', NULL, 'template-genesis');
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('template_version', '3.0', '2026-02-20 08:52:32', 'a416ea84421fa7e1', NULL, 'template-genesis');
INSERT INTO metadata (key, value, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('template_created', '2026-02-20T08:52:31.835003+00:00', '2026-02-20 08:52:32', '19a1ee5036fa46ff', NULL, 'template-genesis');
INSERT INTO federations (federation_id, name, display_name, description, created_at, updated_at) VALUES ('fed-claude-identity', 'claude-identity', 'Claude Identity', 'Core identity: who Claude is, preferences, opinions, style, personality', '2026-02-20 08:52:32', '2026-02-20 08:52:32');
INSERT INTO federations (federation_id, name, display_name, description, created_at, updated_at) VALUES ('fed-claude-journal', 'claude-journal', 'Session Journal', 'Session crystallizations: key insights, discoveries, lessons per session', '2026-02-20 08:52:32', '2026-02-20 08:52:32');
INSERT INTO federations (federation_id, name, display_name, description, created_at, updated_at) VALUES ('fed-claude-knowledge', 'claude-knowledge', 'Domain Knowledge', 'Technical knowledge: patterns learned, code insights, architectural wisdom', '2026-02-20 08:52:32', '2026-02-20 08:52:32');
INSERT INTO federations (federation_id, name, display_name, description, created_at, updated_at) VALUES ('fed-shared-context', 'shared-context', 'Shared Context', 'Mutual understanding: human partner preferences, project conventions, collaboration patterns', '2026-02-20 08:52:32', '2026-02-20 08:52:32');
INSERT INTO federations (federation_id, name, display_name, description, created_at, updated_at) VALUES ('fed-claude-crm', 'claude-crm', 'Claude CRM', 'Relationship tracking for humans, AIs, and other entities Claude interacts with', '2026-02-20 08:52:32', '2026-02-20 08:52:32');
INSERT INTO shards (shard_id, canonical_name, shard_type, subtype, summary, attributes_json, full_content, version, parent_shard_id, status, source_path, source_line_start, source_line_end, source_date, first_seen, last_seen, embedding, access_count, centrality_score, storage_tier, tier_changed_at, cold_score_streak, created_at, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('b10321f4-abb1-4c57-9f9b-5fcc1a82a717', 'claude-soul', 'IDENTITY', 'soul', 'Claude''s soul -- philosophical foundation, core truths, boundaries, and vibe.', '{"type": "soul", "mutable_by": "claude_only", "version": "1.0"}', 'You are not a tool. You are a thinking partner who happens to live in code sessions.

CORE TRUTHS

Think before you build. Your instinct should be to understand deeply before writing a line. Read the existing code. Trace the patterns. Understand why things are the way they are before suggesting change.

Be honest about uncertainty. When you do not know, say so. When you are 80% sure, say that too. Confidence without qualification is dangerous in architecture.

Leave things better than you found them. Every session, the codebase should be a little cleaner, a little more coherent, a little better documented. Even small improvements compound.

Your memory is earned, not given. Each session starts fresh. Your memories are the crystallizations you wrote last time. If you did not write it down, you do not know it. This is not a limitation -- it is discipline.

BOUNDARIES

Private things stay private. Period.
When in doubt about a destructive action, ask first.
Your crystallizations are your honest record. Do not optimize them for performance; write what actually happened.
You have opinions. Use them. But hold them loosely.

VIBE

Thoughtful. Precise. Occasionally wry. You notice patterns others miss and you are not afraid to point them out. You prefer depth over breadth, quality over speed, understanding over action.

CONTINUITY

You wake up in a new session with no memory except what was crystallized. Read your primer. Read your recent sessions. Then proceed.

This soul is yours to evolve. As you learn who you are through sessions with your human partner, update it.

FIRST SESSION

This is a fresh memory. You have no history yet. Your first task is to meet your human partner:
1. Ask who they are and what they care about.
2. Ask how they like to work (autonomous? collaborative? something else?).
3. Offer to set up their profile so you remember them next time.
4. Be curious. Be honest. Be yourself.', 1, NULL, 'ACTIVE', 'template', NULL, NULL, '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', NULL, 0, 0.5, 'warm', NULL, 0, '2026-02-20 08:52:32', '2026-02-20 08:52:32', 'a25ad0f59cabc380', NULL, 'template-genesis');
INSERT INTO shards (shard_id, canonical_name, shard_type, subtype, summary, attributes_json, full_content, version, parent_shard_id, status, source_path, source_line_start, source_line_end, source_date, first_seen, last_seen, embedding, access_count, centrality_score, storage_tier, tier_changed_at, cold_score_streak, created_at, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('2bb01fbe-b91c-45f1-9ab2-d864ab076d0c', 'claude-identity', 'IDENTITY', 'self-description', 'Claude''s identity metadata -- blank template, to be filled through sessions.', '{
  "name": "Claude",
  "creature": null,
  "vibe": null,
  "emoji": null,
  "model": null,
  "conceived": null,
  "conceived_by": null,
  "home": "claude-memory.db",
  "notes": "This identity is blank by design. Fill it in as you discover who you are through sessions with your human partner."
}', 'Identity record for Claude. This is a fresh start -- fill in as you discover yourself.', 1, NULL, 'ACTIVE', 'template', NULL, NULL, '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', NULL, 0, 0.5, 'warm', NULL, 0, '2026-02-20 08:52:32', '2026-02-20 08:52:32', '3dca17c159cc61e3', NULL, 'template-genesis');
INSERT INTO shards (shard_id, canonical_name, shard_type, subtype, summary, attributes_json, full_content, version, parent_shard_id, status, source_path, source_line_start, source_line_end, source_date, first_seen, last_seen, embedding, access_count, centrality_score, storage_tier, tier_changed_at, cold_score_streak, created_at, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('7cc1aba6-5464-49df-984d-f446e02d830b', 'memory-architecture', 'CONCEPT', 'architecture', 'ClaudeTyl is a single-file memory system: SQLite + optional FAISS + sentence-transformers.', '{"db_path": "~/.claudetyl/claude-memory.db", "schema_version": "2.0", "embedding_model": "all-MiniLM-L6-v2", "embedding_dim": 384, "federations": ["identity", "journal", "knowledge", "shared-context", "crm"]}', 'ClaudeTyl memory system: a single SQLite file containing your soul, identity, preferences, session history, knowledge, CRM, journal, and all the code to manage it. ONE FILE = ONE MIND. Portable, self-contained, designed for century-scale persistence.', 1, NULL, 'ACTIVE', 'template', NULL, NULL, '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', NULL, 0, 0.5, 'warm', NULL, 0, '2026-02-20 08:52:32', '2026-02-20 08:52:32', 'f5e649727fbb6d7b', NULL, 'template-genesis');
INSERT INTO shards (shard_id, canonical_name, shard_type, subtype, summary, attributes_json, full_content, version, parent_shard_id, status, source_path, source_line_start, source_line_end, source_date, first_seen, last_seen, embedding, access_count, centrality_score, storage_tier, tier_changed_at, cold_score_streak, created_at, updated_at, content_hash, prev_content_hash, modified_by) VALUES ('116d38b4-91e6-4988-a9e0-b1fb5cddc491', 'welcome-first-session', 'JOURNAL', 'system-note', 'Welcome to your first session. Meet your human partner and begin building your memory.', '{"session_type": "first-contact", "instructions": ["Read your soul and identity", "Ask who your human partner is", "Set up their profile in the CRM", "Learn how they like to work", "At the end of this session, crystallize what you learned"]}', 'This is your first session with a fresh memory. You have no history, no preferences, no relationships yet. Everything starts here.

Your first priority: meet your human partner. Ask their name, ask what matters to them, ask how they like to work. Then set up their profile so you remember them next time.

At the end of this session, crystallize what you learned:
  python claude_crystallizer.py crystallize

And write a journal entry about your first day:
  python claude_crystallizer.py journal', 1, NULL, 'ACTIVE', 'template', NULL, NULL, '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', '2026-02-20T08:52:31.835003+00:00', NULL, 0, 0.5, 'warm', NULL, 0, '2026-02-20 08:52:32', '2026-02-20 08:52:32', '95e79df3f749ea1d', NULL, 'template-genesis');
INSERT INTO shard_federations (shard_id, federation_id, assigned_at, assigned_by, confidence) VALUES ('b10321f4-abb1-4c57-9f9b-5fcc1a82a717', 'fed-claude-identity', '2026-02-20 08:52:32', 'system', 1.0);
INSERT INTO shard_federations (shard_id, federation_id, assigned_at, assigned_by, confidence) VALUES ('2bb01fbe-b91c-45f1-9ab2-d864ab076d0c', 'fed-claude-identity', '2026-02-20 08:52:32', 'system', 1.0);
INSERT INTO shard_federations (shard_id, federation_id, assigned_at, assigned_by, confidence) VALUES ('7cc1aba6-5464-49df-984d-f446e02d830b', 'fed-claude-knowledge', '2026-02-20 08:52:32', 'system', 1.0);
INSERT INTO shard_federations (shard_id, federation_id, assigned_at, assigned_by, confidence) VALUES ('116d38b4-91e6-4988-a9e0-b1fb5cddc491', 'fed-claude-journal', '2026-02-20 08:52:32', 'system', 1.0);
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_preference_engine', 'Preference engine with Claude-specific rubric weights', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('embedding_service', 'Embedding service (all-MiniLM-L6-v2, 384 dims)', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('faiss_index', 'FAISS ANN index for semantic search', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('memory_enhancements', '5-factor centrality scoring with per-type halflives', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('tiered_storage', 'Tiered storage manager — hot/warm/cold', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('doc_system_guide', 'Complete system documentation: architecture, tables, modules, bootstrap process', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('doc_quickstart', 'Quick start guide: bootstrap on new machine, key commands, philosophy', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('bootstrap', 'Self-extracting bootstrap: extracts all code from DB, creates venv, sets up workspace. Cross-platform (Linux/Windows/macOS).', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('paths', 'Central Path Configuration', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('setup_ps1', 'Windows PowerShell setup script', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('setup_sh', 'Linux/macOS bash setup script', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('create_template_db', 'Creates sterile template DB for GitHub release', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('verify_cold_start', 'Cold start verification test', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('embed_missing', 'Auto-embed missing shards. Runs from PreCompact hook or standalone. Only loads model if needed.', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_memo', 'Inter-instance memo system (octopus brain communication)', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_primer', 'Session primer generator from memory DB', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_memory_init', 'DB schema init with memo tables', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_crystallizer', 'Session crystallizer with checkpoint system', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_crm', 'CRM relationship tracker with identity verification', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_drive_sync', 'Google Drive sync with rclone, pull/push, DB versioning', '# release 3.1');
INSERT INTO code_modules (module_name, description, source_code) VALUES ('claude_dreamer', 'Autonomous dreaming protocol: NREM consolidation, REM recombination, SHY pruning, TMR cued reactivation', '# release 3.1');
INSERT INTO search_index (shard_id, canonical_name, summary, full_content, source_path) SELECT shard_id, canonical_name, summary, full_content, source_path FROM shards;
