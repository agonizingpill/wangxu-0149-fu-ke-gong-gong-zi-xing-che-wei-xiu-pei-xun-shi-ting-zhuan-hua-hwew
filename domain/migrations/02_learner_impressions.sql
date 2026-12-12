-- Current lesson-impression and immutable revision evidence.
CREATE TABLE learner_impressions (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    channel TEXT NOT NULL REFERENCES trial_channels(code) CHECK (length(channel) BETWEEN 1 AND 500),
    learner TEXT NOT NULL CHECK (length(learner) BETWEEN 1 AND 500),
    seen INTEGER NOT NULL CHECK (seen BETWEEN 0 AND 1000000),
    detail_at INTEGER NOT NULL CHECK (detail_at BETWEEN 0 AND 1000000),
    group_key TEXT NOT NULL CHECK (length(group_key) BETWEEN 1 AND 500),
    consent INTEGER NOT NULL CHECK (consent IN (0, 1)),
    source_id TEXT NOT NULL UNIQUE CHECK (length(source_id) BETWEEN 1 AND 500)
);
CREATE INDEX learner_impressions_lookup
    ON learner_impressions (channel, withdrawn, code);
CREATE TABLE learner_impressions_revisions (
    code TEXT NOT NULL
        REFERENCES learner_impressions(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER learner_impressions_revision_increments
BEFORE UPDATE ON learner_impressions
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER learner_impressions_no_restore_on_update
BEFORE UPDATE ON learner_impressions
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
