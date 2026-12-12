-- Current attendance-record and immutable revision evidence.
CREATE TABLE trial_attendance (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    impression TEXT NOT NULL REFERENCES learner_impressions(code) CHECK (length(impression) BETWEEN 1 AND 500),
    course TEXT NOT NULL REFERENCES clinic_classes(code) CHECK (length(course) BETWEEN 1 AND 500),
    learner TEXT NOT NULL CHECK (length(learner) BETWEEN 1 AND 500),
    walkin_at INTEGER NOT NULL CHECK (walkin_at BETWEEN 0 AND 1000000),
    signed_at INTEGER NOT NULL CHECK (signed_at BETWEEN 0 AND 1000000),
    event_tag TEXT NOT NULL UNIQUE CHECK (length(event_tag) BETWEEN 1 AND 500),
    state TEXT NOT NULL CHECK (state IN ('walkin', 'signed', 'withdrawn'))
);
CREATE INDEX trial_attendance_lookup
    ON trial_attendance (impression, withdrawn, code);
CREATE TABLE trial_attendance_revisions (
    code TEXT NOT NULL
        REFERENCES trial_attendance(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER trial_attendance_revision_increments
BEFORE UPDATE ON trial_attendance
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER trial_attendance_no_restore_on_update
BEFORE UPDATE ON trial_attendance
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
