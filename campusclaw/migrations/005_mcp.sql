CREATE TABLE mcp_servers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id TEXT NOT NULL,
    name TEXT NOT NULL,
    base_url TEXT NOT NULL,
    generation INTEGER NOT NULL DEFAULT 0,
    connected INTEGER NOT NULL DEFAULT 0,
    tools TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    UNIQUE(class_id, name)
);

CREATE TABLE mcp_call_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id TEXT NOT NULL,
    run_id INTEGER NOT NULL,
    conversation_id INTEGER NOT NULL,
    actor_id INTEGER NOT NULL,
    attempt INTEGER NOT NULL,
    round INTEGER NOT NULL,
    tool_ref TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('success', 'denied', 'error')),
    created_at TEXT NOT NULL,
    UNIQUE(run_id, attempt)
);

CREATE INDEX mcp_calls_scope ON mcp_call_records(class_id, created_at DESC, id DESC);
ALTER TABLE conversation_runs ADD COLUMN mcp_events TEXT NOT NULL DEFAULT '[]';
