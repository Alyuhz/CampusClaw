-- Rollback in an isolated copy only: drop conversation_messages, conversation_runs,
-- conversations, skill_versions, guidance_skills, prompt_versions, class_prompts in that order.
CREATE TABLE class_prompts (
    class_id TEXT PRIMARY KEY NOT NULL,
    version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE prompt_versions (
    class_id TEXT NOT NULL REFERENCES class_prompts(class_id),
    version INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (class_id, version)
);
CREATE TABLE guidance_skills (
    id INTEGER PRIMARY KEY,
    class_id TEXT NOT NULL,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL CHECK (enabled IN (0,1)),
    version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id),
    UNIQUE (class_id, name)
);
CREATE TABLE skill_versions (
    skill_id INTEGER NOT NULL REFERENCES guidance_skills(id),
    class_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    config TEXT NOT NULL CHECK (json_valid(config)),
    created_at TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (skill_id, version)
);
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY,
    class_id TEXT NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    skill_id INTEGER NOT NULL REFERENCES guidance_skills(id),
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX conversations_owner ON conversations(class_id, owner_id, updated_at DESC, id DESC);
CREATE TABLE conversation_runs (
    id INTEGER PRIMARY KEY,
    class_id TEXT NOT NULL,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    client_message_id TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    event_id TEXT NOT NULL UNIQUE,
    session_id TEXT NOT NULL REFERENCES auth_sessions(jti),
    status TEXT NOT NULL CHECK (status IN ('streaming','completed','failed','interrupted')),
    lease_until REAL NOT NULL,
    started_at REAL NOT NULL,
    created_at TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    skill_id INTEGER NOT NULL REFERENCES guidance_skills(id),
    skill_version INTEGER NOT NULL,
    citations TEXT NOT NULL CHECK (json_valid(citations)),
    degraded INTEGER NOT NULL CHECK (degraded IN (0,1)),
    usage TEXT CHECK (json_valid(usage)),
    duration_ms REAL,
    UNIQUE (conversation_id, client_message_id),
    FOREIGN KEY (skill_id, skill_version) REFERENCES skill_versions(skill_id, version),
    FOREIGN KEY (class_id, prompt_version) REFERENCES prompt_versions(class_id, version)
);
CREATE UNIQUE INDEX conversation_one_active ON conversation_runs(conversation_id)
    WHERE status='streaming';
CREATE TABLE conversation_messages (
    id INTEGER PRIMARY KEY,
    class_id TEXT NOT NULL,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    run_id INTEGER NOT NULL REFERENCES conversation_runs(id),
    role TEXT NOT NULL CHECK (role IN ('user','assistant')),
    content TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('streaming','completed','failed','interrupted')),
    created_at TEXT NOT NULL,
    UNIQUE (run_id, role)
);
CREATE INDEX conversation_message_order ON conversation_messages(class_id, conversation_id, id);
