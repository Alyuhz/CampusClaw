CREATE TABLE error_notes (
 id INTEGER PRIMARY KEY AUTOINCREMENT, class_id TEXT NOT NULL,
 owner_id INTEGER NOT NULL REFERENCES users(id), subject TEXT NOT NULL,
 question TEXT NOT NULL, own_answer TEXT NOT NULL, cause TEXT NOT NULL,
 tags TEXT NOT NULL CHECK(json_valid(tags)), status TEXT NOT NULL CHECK(status IN ('review','mastered')),
 version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX notes_owner ON error_notes(class_id,owner_id,updated_at DESC,id DESC);
CREATE TABLE learning_generations (
 id INTEGER PRIMARY KEY AUTOINCREMENT, class_id TEXT NOT NULL,
 owner_id INTEGER NOT NULL REFERENCES users(id),
 kind TEXT NOT NULL CHECK(kind IN ('advice','practice','feedback')),
 request_id TEXT NOT NULL, request_hash TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('generating','completed','failed','invalidated')),
 lease_until REAL NOT NULL, snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
 result TEXT CHECK(result IS NULL OR json_valid(result)), metadata TEXT NOT NULL CHECK(json_valid(metadata)),
 model TEXT NOT NULL, prompt_version TEXT NOT NULL,
 note_id INTEGER REFERENCES error_notes(id) ON DELETE CASCADE,
 practice_id INTEGER REFERENCES learning_generations(id) ON DELETE CASCADE,
 conversation_id INTEGER REFERENCES conversations(id),
 created_at TEXT NOT NULL, UNIQUE(owner_id,kind,request_id)
);
CREATE INDEX learning_owner ON learning_generations(class_id,owner_id,kind,id);
