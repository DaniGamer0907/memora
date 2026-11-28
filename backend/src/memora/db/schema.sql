-- MEMORA — esquema SQLite (docs/06_DATA_MODEL_AND_API.md).
-- Idempotente: se ejecuta completo en cada arranque.
-- Timestamps: texto ISO-8601 en UTC. IDs: texto generado en backend.

CREATE TABLE IF NOT EXISTS agent_profiles (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT,
    policy_json TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memories (
    id               TEXT PRIMARY KEY,
    profile_id       TEXT NOT NULL REFERENCES agent_profiles(id) ON DELETE RESTRICT,
    scope            TEXT NOT NULL CHECK (scope IN ('profile', 'shared')),
    kind             TEXT NOT NULL CHECK (kind IN ('semantic', 'episodic', 'procedural')),
    category         TEXT NOT NULL,
    canonical_key    TEXT,
    subject          TEXT,
    predicate        TEXT,
    value_json       TEXT,
    content          TEXT NOT NULL,
    importance       REAL NOT NULL CHECK (importance BETWEEN 0 AND 1),
    confidence       REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    sensitivity      TEXT NOT NULL,
    consent_status   TEXT NOT NULL,
    source           TEXT NOT NULL,
    status           TEXT NOT NULL CHECK (status IN
                         ('pending', 'active', 'archived', 'expired', 'superseded', 'deleted')),
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    last_accessed_at TEXT,
    expires_at       TEXT,
    access_count     INTEGER NOT NULL DEFAULT 0,
    embedding_json   TEXT
);

CREATE TABLE IF NOT EXISTS memory_versions (
    id                  TEXT PRIMARY KEY,
    memory_id           TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    previous_value_json TEXT,
    new_value_json      TEXT,
    change_reason       TEXT,
    source              TEXT,
    created_at          TEXT NOT NULL,
    -- Si previous_value copia el valor de OTRO recuerdo (sustitución al aprobar), ese recuerdo:
    -- al borrarlo, la copia desaparece con él. Lo crea connection._migrate_version_origin.
    source_memory_id    TEXT REFERENCES memories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memory_relations (
    id                 TEXT PRIMARY KEY,
    source_memory_id   TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    target_memory_id   TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    relation_type      TEXT NOT NULL,
    weight             REAL NOT NULL CHECK (weight BETWEEN 0 AND 1),
    created_at         TEXT NOT NULL,
    last_reinforced_at TEXT,
    CHECK (source_memory_id <> target_memory_id)
);

CREATE TABLE IF NOT EXISTS memory_events (
    id              TEXT PRIMARY KEY,
    profile_id      TEXT REFERENCES agent_profiles(id) ON DELETE SET NULL,
    event_type      TEXT NOT NULL,
    memory_ids_json TEXT,
    details_json    TEXT,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memories_profile_status ON memories(profile_id, status);
CREATE INDEX IF NOT EXISTS idx_memories_canonical_key  ON memories(profile_id, canonical_key);
CREATE INDEX IF NOT EXISTS idx_memories_status         ON memories(status);
CREATE INDEX IF NOT EXISTS idx_memories_expires_at     ON memories(expires_at);
CREATE INDEX IF NOT EXISTS idx_memories_category       ON memories(category);
CREATE INDEX IF NOT EXISTS idx_memories_scope          ON memories(scope);

CREATE INDEX IF NOT EXISTS idx_versions_memory ON memory_versions(memory_id, created_at);

CREATE UNIQUE INDEX IF NOT EXISTS idx_relations_unique
    ON memory_relations(source_memory_id, target_memory_id, relation_type);
CREATE INDEX IF NOT EXISTS idx_relations_target ON memory_relations(target_memory_id);

-- Las relaciones simétricas (related_to, co_used_with) se guardan una sola vez, con el id menor
-- como origen (repositories.relations.canonical_pair). El trigger lo impone también en inserciones
-- directas, para que (A, B) y (B, A) no puedan coexistir.
CREATE TRIGGER IF NOT EXISTS memory_relations_canonical_ai BEFORE INSERT ON memory_relations
WHEN new.relation_type IN ('related_to', 'co_used_with') AND new.source_memory_id > new.target_memory_id
BEGIN
    SELECT RAISE(ABORT, 'relación simétrica con origen no canónico');
END;

CREATE INDEX IF NOT EXISTS idx_events_profile ON memory_events(profile_id, created_at);
CREATE INDEX IF NOT EXISTS idx_events_type    ON memory_events(event_type, created_at);

-- Lo que sigue al marcador solo se aplica si SQLite trae FTS5 (ver init_db).
-- @@FTS5@@

-- Índice léxico sobre memories.content. Sin tildes ni mayúsculas: "medellin"
-- encuentra "Medellín". Los filtros duros (perfil, estado, vigencia) se aplican
-- siempre haciendo JOIN con memories, nunca solo con este índice.
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    memory_id UNINDEXED,
    content,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS memories_fts_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts(memory_id, content) VALUES (new.id, new.content);
END;

CREATE TRIGGER IF NOT EXISTS memories_fts_au AFTER UPDATE OF content ON memories BEGIN
    UPDATE memories_fts SET content = new.content WHERE memory_id = old.id;
END;

CREATE TRIGGER IF NOT EXISTS memories_fts_ad AFTER DELETE ON memories BEGIN
    DELETE FROM memories_fts WHERE memory_id = old.id;
END;

-- Reindexa recuerdos que existieran antes de crear el índice.
INSERT INTO memories_fts(memory_id, content)
SELECT id, content FROM memories
WHERE id NOT IN (SELECT memory_id FROM memories_fts);
