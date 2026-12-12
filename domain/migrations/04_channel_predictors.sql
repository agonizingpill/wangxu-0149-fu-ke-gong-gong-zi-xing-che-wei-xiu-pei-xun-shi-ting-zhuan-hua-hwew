-- Current channel-policy and immutable revision evidence.
CREATE TABLE channel_predictors (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    skill TEXT NOT NULL CHECK (skill IN ('wheel', 'chain', 'care')),
    minimum_n INTEGER NOT NULL CHECK (minimum_n BETWEEN 1 AND 1000),
    click_alpha INTEGER NOT NULL CHECK (click_alpha BETWEEN 1 AND 100),
    click_beta INTEGER NOT NULL CHECK (click_beta BETWEEN 1 AND 100),
    enroll_alpha INTEGER NOT NULL CHECK (enroll_alpha BETWEEN 1 AND 100),
    enroll_beta INTEGER NOT NULL CHECK (enroll_beta BETWEEN 1 AND 100),
    window INTEGER NOT NULL CHECK (window BETWEEN 1 AND 10000),
    owner TEXT NOT NULL CHECK (length(owner) BETWEEN 1 AND 500)
);
CREATE INDEX channel_predictors_lookup
    ON channel_predictors (skill, withdrawn, code);
CREATE TABLE channel_predictors_revisions (
    code TEXT NOT NULL
        REFERENCES channel_predictors(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER channel_predictors_revision_increments
BEFORE UPDATE ON channel_predictors
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER channel_predictors_no_restore_on_update
BEFORE UPDATE ON channel_predictors
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
