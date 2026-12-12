-- Current clinic-class and immutable revision evidence.
CREATE TABLE clinic_classes (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    skill TEXT NOT NULL CHECK (skill IN ('wheel', 'chain', 'care')),
    level INTEGER NOT NULL CHECK (level BETWEEN 1 AND 3),
    starts INTEGER NOT NULL CHECK (starts BETWEEN 0 AND 1000000),
    cutoff INTEGER NOT NULL CHECK (cutoff BETWEEN 0 AND 1000000),
    capacity INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 1000),
    reserved INTEGER NOT NULL CHECK (reserved BETWEEN 0 AND 1000),
    room TEXT NOT NULL CHECK (length(room) BETWEEN 1 AND 500)
);
CREATE INDEX clinic_classes_lookup
    ON clinic_classes (skill, withdrawn, code);
CREATE TABLE clinic_classes_revisions (
    code TEXT NOT NULL
        REFERENCES clinic_classes(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER clinic_classes_revision_increments
BEFORE UPDATE ON clinic_classes
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER clinic_classes_no_restore_on_update
BEFORE UPDATE ON clinic_classes
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
