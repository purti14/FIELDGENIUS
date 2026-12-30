-- FIELDGENIUS SQLite Schema (Offline-First Multilingual Industrial Inspection)
-- Enables foreign keys and FTS5 full-text search for Industrial Knowledge Memory.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER,
    asset_tag TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    location TEXT DEFAULT '',
    manufacturer TEXT DEFAULT '',
    model_number TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_assets_ws_tag
    ON assets (COALESCE(workspace_id, 0), UPPER(asset_tag));

CREATE TABLE IF NOT EXISTS inspections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_uuid TEXT NOT NULL UNIQUE,
    asset_id INTEGER REFERENCES assets(id) ON DELETE SET NULL,
    asset_tag TEXT DEFAULT '',
    inspector_name TEXT NOT NULL DEFAULT 'Field Inspector',
    captured_at TEXT NOT NULL,
    synced_at TEXT,
    sync_status TEXT NOT NULL DEFAULT 'synced',
    created_offline INTEGER NOT NULL DEFAULT 0,

    -- Local media artifacts (stored under instance/uploads/)
    image_path TEXT DEFAULT '',
    annotated_image_path TEXT DEFAULT '',
    comparison_diff_path TEXT DEFAULT '',
    previous_inspection_id INTEGER REFERENCES inspections(id) ON DELETE SET NULL,
    audio_path TEXT DEFAULT '',
    audio_mime_type TEXT DEFAULT '',

    -- Field capture text inputs (original technician data NEVER overwritten)
    ocr_text TEXT DEFAULT '',
    ocr_language TEXT NOT NULL DEFAULT 'eng',
    observation_language TEXT NOT NULL DEFAULT 'en',
    voice_transcript TEXT DEFAULT '',
    manual_notes TEXT DEFAULT '',
    -- Optional translations stored separately; original text stays immutable
    translated_notes_json TEXT,

    -- Strictly separated 3-tier analysis provenance:
    -- 1. OpenCV / on-device baseline visual indicators (measurable metrics, NOT confirmed defect ML)
    local_cv_indicators_json TEXT,
    -- 2. Optional local ML/ONNX model predictions (NULL when no local model is installed)
    local_model_predictions_json TEXT,
    -- 3. Optional online Gemini Vision observations (NULL when offline or API key unconfigured)
    gemini_observations_json TEXT,

    inspector_assessment TEXT NOT NULL DEFAULT 'pending_review',
    corrective_action TEXT DEFAULT '',
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_inspections_asset_tag ON inspections(asset_tag);
CREATE INDEX IF NOT EXISTS idx_inspections_captured_at ON inspections(captured_at DESC);

CREATE TABLE IF NOT EXISTS knowledge_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    asset_category TEXT DEFAULT '',
    asset_tag TEXT DEFAULT '',
    symptom_keywords TEXT NOT NULL,
    probable_cause TEXT NOT NULL,
    recommended_action TEXT NOT NULL,
    safety_precautions TEXT DEFAULT '',
    source TEXT NOT NULL DEFAULT 'field_playbook',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
    title,
    asset_category,
    asset_tag,
    symptom_keywords,
    probable_cause,
    recommended_action,
    content='knowledge_entries',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS knowledge_entries_ai AFTER INSERT ON knowledge_entries BEGIN
    INSERT INTO knowledge_fts(
        rowid, title, asset_category, asset_tag, symptom_keywords, probable_cause, recommended_action
    )
    VALUES (
        new.id, new.title, new.asset_category, new.asset_tag, new.symptom_keywords, new.probable_cause, new.recommended_action
    );
END;

CREATE TRIGGER IF NOT EXISTS knowledge_entries_ad AFTER DELETE ON knowledge_entries BEGIN
    INSERT INTO knowledge_fts(
        knowledge_fts, rowid, title, asset_category, asset_tag, symptom_keywords, probable_cause, recommended_action
    )
    VALUES (
        'delete', old.id, old.title, old.asset_category, old.asset_tag, old.symptom_keywords, old.probable_cause, old.recommended_action
    );
END;

CREATE TRIGGER IF NOT EXISTS knowledge_entries_au AFTER UPDATE ON knowledge_entries BEGIN
    INSERT INTO knowledge_fts(
        knowledge_fts, rowid, title, asset_category, asset_tag, symptom_keywords, probable_cause, recommended_action
    )
    VALUES (
        'delete', old.id, old.title, old.asset_category, old.asset_tag, old.symptom_keywords, old.probable_cause, old.recommended_action
    );
    INSERT INTO knowledge_fts(
        rowid, title, asset_category, asset_tag, symptom_keywords, probable_cause, recommended_action
    )
    VALUES (
        new.id, new.title, new.asset_category, new.asset_tag, new.symptom_keywords, new.probable_cause, new.recommended_action
    );
END;
