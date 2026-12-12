-- Current trial-channel and immutable revision evidence.
CREATE TABLE trial_channels (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    course TEXT NOT NULL REFERENCES clinic_classes(code) CHECK (length(course) BETWEEN 1 AND 500),
    surface TEXT NOT NULL CHECK (surface IN ('display', 'newsletter', 'counter')),
    audience TEXT NOT NULL CHECK (audience IN ('adult', 'all')),
    published INTEGER NOT NULL CHECK (published BETWEEN 0 AND 1000000),
    pause_at INTEGER NOT NULL CHECK (pause_at BETWEEN 1 AND 1000000),
    version_note TEXT NOT NULL CHECK (length(version_note) BETWEEN 1 AND 500)
);
CREATE INDEX trial_channels_lookup
    ON trial_channels (course, withdrawn, code);
CREATE TABLE trial_channels_revisions (
    code TEXT NOT NULL
        REFERENCES trial_channels(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER trial_channels_revision_increments
BEFORE UPDATE ON trial_channels
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER trial_channels_no_restore_on_update
BEFORE UPDATE ON trial_channels
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
