CREATE TABLE grade_import_batches (
    batch_id TEXT PRIMARY KEY,
    class_id TEXT NOT NULL,
    actor_id INTEGER NOT NULL REFERENCES users(id),
    exam_id INTEGER NOT NULL,
    choices_digest TEXT NOT NULL,
    receipt TEXT NOT NULL CHECK (json_valid(receipt)),
    FOREIGN KEY (class_id, exam_id) REFERENCES grade_exams(class_id, id)
);
