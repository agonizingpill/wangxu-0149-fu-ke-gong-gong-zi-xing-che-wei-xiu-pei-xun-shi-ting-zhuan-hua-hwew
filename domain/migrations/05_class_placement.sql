-- Tentative class placement and the per-class fallback resources it holds.
CREATE TABLE placement_fallbacks (
    code TEXT PRIMARY KEY NOT NULL
        REFERENCES clinic_classes(code)
        CHECK (length(code) BETWEEN 1 AND 60),
    subsidies INTEGER NOT NULL
        CHECK (subsidies BETWEEN 0 AND 100),
    neighbor_class TEXT NOT NULL
        REFERENCES clinic_classes(code)
        CHECK (length(neighbor_class) BETWEEN 1 AND 60),
    neighbor_seats INTEGER NOT NULL
        CHECK (neighbor_seats BETWEEN 0 AND 1000)
);
CREATE TABLE class_placements (
    code TEXT PRIMARY KEY NOT NULL
        REFERENCES clinic_classes(code)
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    status TEXT NOT NULL
        CHECK (status IN ('tentative', 'final')),
    headcount INTEGER NOT NULL
        CHECK (headcount BETWEEN 0 AND 1000000),
    location TEXT NOT NULL
        CHECK (location IN ('home', 'neighbor')),
    hold_kind TEXT NOT NULL
        CHECK (hold_kind IN ('none', 'subsidy', 'seats')),
    hold_seats INTEGER NOT NULL DEFAULT 0
        CHECK (hold_seats BETWEEN 0 AND 1000),
    final_headcount INTEGER
        CHECK (final_headcount BETWEEN 0 AND 1000000),
    final_location TEXT
        CHECK (final_location IN ('home', 'neighbor')),
    released INTEGER NOT NULL DEFAULT 0
        CHECK (released IN (0, 1))
);
CREATE TABLE class_placements_revisions (
    code TEXT NOT NULL
        REFERENCES class_placements(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('tentative', 'final')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER class_placements_revision_increments
BEFORE UPDATE ON class_placements
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE INDEX trial_attendance_course_signed
    ON trial_attendance (course, withdrawn, state, signed_at);
