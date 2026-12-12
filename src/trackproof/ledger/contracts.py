"""Schema for calibration revisions, issued plans and paper receipts."""

VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS programs (
    id TEXT PRIMARY KEY,
    version TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS panels (
    program TEXT NOT NULL REFERENCES programs(id),
    revision INTEGER NOT NULL CHECK(revision > 0),
    stage TEXT NOT NULL CHECK(stage IN ('draft', 'sealed')),
    label TEXT NOT NULL,
    seal TEXT,
    PRIMARY KEY(program, revision),
    CHECK((stage = 'sealed') = (seal IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS readings (
    program TEXT NOT NULL,
    revision INTEGER NOT NULL,
    piece TEXT NOT NULL,
    channel TEXT NOT NULL CHECK(channel IN ('port', 'starboard')),
    body TEXT NOT NULL,
    PRIMARY KEY(program, revision, piece, channel),
    FOREIGN KEY(program, revision) REFERENCES panels(program, revision)
);
CREATE TABLE IF NOT EXISTS shifts (
    id TEXT PRIMARY KEY,
    program TEXT NOT NULL,
    revision INTEGER NOT NULL,
    layout TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('joint', 'single_review')),
    generation INTEGER NOT NULL CHECK(generation > 0),
    evidence TEXT NOT NULL,
    stations TEXT NOT NULL,
    FOREIGN KEY(program, revision) REFERENCES panels(program, revision)
);
CREATE TABLE IF NOT EXISTS jobs (
    shift_id TEXT NOT NULL REFERENCES shifts(id),
    id TEXT NOT NULL,
    station TEXT NOT NULL,
    delivery TEXT NOT NULL,
    PRIMARY KEY(shift_id, id)
);
CREATE TABLE IF NOT EXISTS receipts (
    shift_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    generation INTEGER NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY(shift_id, job_id),
    UNIQUE(shift_id, request_id),
    FOREIGN KEY(shift_id, job_id) REFERENCES jobs(shift_id, id)
);
CREATE TABLE IF NOT EXISTS journal (
    serial INTEGER PRIMARY KEY,
    shift_id TEXT NOT NULL REFERENCES shifts(id),
    kind TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS journal_shift ON journal(shift_id, serial);
"""
