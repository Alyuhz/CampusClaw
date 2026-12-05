CREATE TABLE student_grade_profiles (
    class_id TEXT NOT NULL,
    student_id INTEGER NOT NULL REFERENCES users(id),
    student_number TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (class_id, student_id),
    UNIQUE (class_id, student_number)
);
CREATE TABLE grade_exams (
    id INTEGER PRIMARY KEY,
    class_id TEXT NOT NULL,
    title TEXT NOT NULL,
    year INTEGER NOT NULL CHECK (year BETWEEN 1900 AND 9999),
    semester INTEGER NOT NULL CHECK (semester IN (1, 2)),
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (class_id, year, semester, title),
    UNIQUE (class_id, id)
);
CREATE TABLE grade_results (
    class_id TEXT NOT NULL,
    exam_id INTEGER NOT NULL,
    student_id INTEGER NOT NULL,
    subject TEXT NOT NULL,
    score INTEGER NOT NULL,
    maximum INTEGER NOT NULL,
    PRIMARY KEY (exam_id, student_id, subject),
    FOREIGN KEY (class_id, exam_id) REFERENCES grade_exams(class_id, id),
    FOREIGN KEY (class_id, student_id) REFERENCES student_grade_profiles(class_id, student_id),
    CHECK (
        (subject IN ('语文', '数学', '英语') AND maximum = 15000)
        OR (subject IN ('物理', '化学', '生物', '历史', '政治', '地理') AND maximum = 10000)
    ),
    CHECK (score BETWEEN 0 AND maximum)
);
CREATE INDEX grades_by_student ON grade_results(class_id, student_id, exam_id, subject);
CREATE INDEX exams_by_term ON grade_exams(class_id, year, semester, id);
