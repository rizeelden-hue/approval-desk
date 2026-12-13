"""Database connection and table definitions.

The whole database is one SQLite file: approval_desk.db in the project folder.
"""
import sqlite3
from pathlib import Path

# The project folder is one level above this file's folder (app/).
DB_PATH = Path(__file__).resolve().parent.parent / "approval_desk.db"


SCHEMA = """
-- People who use the system.
CREATE TABLE IF NOT EXISTS users (
    id   INTEGER PRIMARY KEY,
    name TEXT    NOT NULL
);

-- A user can hold more than one role, so roles get their own table:
-- one row per (user, role) pair.
CREATE TABLE IF NOT EXISTS user_roles (
    user_id INTEGER NOT NULL REFERENCES users(id),
    role    TEXT    NOT NULL,
    PRIMARY KEY (user_id, role)
);

CREATE TABLE IF NOT EXISTS clients (
    id   INTEGER PRIMARY KEY,
    name TEXT    NOT NULL UNIQUE
);

-- Each client's CURRENT approval path: one row per stage.
-- An admin can replace these rows at any time.
CREATE TABLE IF NOT EXISTS path_stages (
    client_id           INTEGER NOT NULL REFERENCES clients(id),
    position            INTEGER NOT NULL CHECK (position >= 1),
    name                TEXT    NOT NULL,
    approver_id         INTEGER NOT NULL REFERENCES users(id),
    allows_early_return INTEGER NOT NULL DEFAULT 0 CHECK (allows_early_return IN (0, 1)),
    PRIMARY KEY (client_id, position)
);

CREATE TABLE IF NOT EXISTS reports (
    id        INTEGER PRIMARY KEY,
    code      TEXT    NOT NULL UNIQUE,
    title     TEXT    NOT NULL,
    client_id INTEGER NOT NULL REFERENCES clients(id)
);

-- Every version of every report. "Draft", "approved" etc. are statuses
-- of a version, not separate tables.
CREATE TABLE IF NOT EXISTS versions (
    id           INTEGER PRIMARY KEY,
    report_id    INTEGER NOT NULL REFERENCES reports(id),
    number       INTEGER NOT NULL,
    author_id    INTEGER NOT NULL REFERENCES users(id),
    content      TEXT    NOT NULL,
    status       TEXT    NOT NULL CHECK (status IN
                     ('draft', 'in_approval', 'approved', 'returned', 'superseded')),
    created_at   TEXT    NOT NULL,
    submitted_at TEXT,
    closed_at    TEXT,
    UNIQUE (report_id, number)
);

-- Safety nets enforced by the database itself:
-- at most one draft, and at most one version in approval, per report.
CREATE UNIQUE INDEX IF NOT EXISTS one_draft_per_report
    ON versions(report_id) WHERE status = 'draft';
CREATE UNIQUE INDEX IF NOT EXISTS one_in_approval_per_report
    ON versions(report_id) WHERE status = 'in_approval';

-- Rule 4: a copy of the client's path, taken at the moment of submission.
-- Later path changes never touch these rows.
CREATE TABLE IF NOT EXISTS version_stages (
    version_id          INTEGER NOT NULL REFERENCES versions(id),
    position            INTEGER NOT NULL,
    name                TEXT    NOT NULL,
    approver_id         INTEGER NOT NULL REFERENCES users(id),
    allows_early_return INTEGER NOT NULL,
    PRIMARY KEY (version_id, position)
);

-- One approve/return decision on one stage of one version.
CREATE TABLE IF NOT EXISTS decisions (
    id         INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL,
    stage      INTEGER NOT NULL,
    decision   TEXT    NOT NULL CHECK (decision IN ('approve', 'return')),
    reason     TEXT,
    decided_by INTEGER NOT NULL REFERENCES users(id),
    decided_at TEXT    NOT NULL,
    -- Safety net for simultaneous requests: one decision per stage, ever.
    UNIQUE (version_id, stage),
    -- The stage must exist in this version's snapshot.
    FOREIGN KEY (version_id, stage) REFERENCES version_stages(version_id, position),
    -- Rule 2: a return needs a real written reason.
    CHECK (decision = 'approve' OR length(trim(coalesce(reason, ''))) > 0)
);
"""


def connect(db_path=DB_PATH):
    """Open a connection to the database file (creates the file if missing)."""
    conn = sqlite3.connect(
        db_path,
        timeout=10,               # wait up to 10 s if another request holds the lock
        isolation_level=None,     # we start transactions ourselves (explained later)
        check_same_thread=False,  # FastAPI may use the connection from another thread
    )
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["name"]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite only checks foreign keys if told to
    return conn


def create_tables(conn):
    """Create every table that doesn't exist yet. Safe to run more than once."""
    conn.executescript(SCHEMA)