"""Load the brief's seed data into a fresh database.

Run from the project folder with:   python -m app.seed
WARNING: this deletes the existing database first, so you always start clean.
"""
from app.db import DB_PATH, connect, create_tables

# Fixed timestamps (UTC) so the seed data is identical every time.
T1 = "2026-11-01T09:00:00+00:00"
T2 = "2026-11-02T09:00:00+00:00"
T3 = "2026-11-03T09:00:00+00:00"
T4 = "2026-11-04T09:00:00+00:00"
T5 = "2026-11-05T09:00:00+00:00"

# (id, name, [roles])
USERS = [
    (1, "Lina Saleh",   ["consultant"]),
    (2, "Rania Haddad", ["project_manager", "consultant"]),
    (3, "Faris Nasser", ["client_reviewer"]),
    (4, "Dana Khoury",  ["client_approver"]),
    (5, "Sami Odeh",    ["legal_reviewer"]),
    (6, "Huda Mansour", ["client_approver"]),
    (7, "Admin",        ["admin"]),
]

CLIENTS = [(1, "Atlas Services"), (2, "Cedar Group")]

# (client_id, position, stage name, approver_id, allows_early_return)
PATH_STAGES = [
    (1, 1, "Internal review", 2, 0),
    (1, 2, "Client review",   3, 0),
    (1, 3, "Client approval", 4, 0),
    (2, 1, "Internal review", 2, 0),
    (2, 2, "Legal review",    5, 1),  # Cedar's request: legal may return early
    (2, 3, "Client approval", 6, 0),
]

# (id, code, title, client_id)
REPORTS = [
    (1, "AT-1", "HR assessment",         1),
    (2, "AT-2", "Operations assessment", 1),
    (3, "CE-1", "Finance assessment",    2),
]

# (id, report_id, number, author_id, content, status, created_at, submitted_at, closed_at)
VERSIONS = [
    (1, 1, 1, 1, "HR assessment, version 1",         "approved",    T1, T1, T3),
    (2, 2, 1, 1, "Operations assessment, version 1", "returned",    T1, T1, T2),
    (3, 2, 2, 2, "Operations assessment, version 2", "draft",       T4, None, None),
    (4, 3, 1, 1, "Finance assessment, version 1",    "in_approval", T5, T5, None),
]

# (version_id, stage, decision, reason, decided_by, decided_at)
DECISIONS = [
    (1, 1, "approve", None, 2, T1),
    (1, 2, "approve", None, 3, T2),
    (1, 3, "approve", None, 4, T3),
    (2, 1, "approve", None, 2, T1),
    (2, 2, "return",  "Missing evidence", 3, T2),
]


def copy_path_to_version(conn, version_id):
    """Rule 4: freeze the client's current path onto a submitted version."""
    conn.execute(
        """
        INSERT INTO version_stages (version_id, position, name, approver_id, allows_early_return)
        SELECT v.id, ps.position, ps.name, ps.approver_id, ps.allows_early_return
        FROM versions v
        JOIN reports r      ON r.id = v.report_id
        JOIN path_stages ps ON ps.client_id = r.client_id
        WHERE v.id = ?
        """,
        (version_id,),
    )


def seed(conn):
    """Fill an empty database with the brief's seed data, all in one transaction."""
    conn.execute("BEGIN")
    try:
        for user_id, name, roles in USERS:
            conn.execute("INSERT INTO users (id, name) VALUES (?, ?)", (user_id, name))
            for role in roles:
                conn.execute("INSERT INTO user_roles (user_id, role) VALUES (?, ?)", (user_id, role))
        conn.executemany("INSERT INTO clients (id, name) VALUES (?, ?)", CLIENTS)
        conn.executemany(
            "INSERT INTO path_stages (client_id, position, name, approver_id, allows_early_return)"
            " VALUES (?, ?, ?, ?, ?)",
            PATH_STAGES,
        )
        conn.executemany("INSERT INTO reports (id, code, title, client_id) VALUES (?, ?, ?, ?)", REPORTS)
        conn.executemany(
            "INSERT INTO versions (id, report_id, number, author_id, content, status,"
            " created_at, submitted_at, closed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            VERSIONS,
        )
        # Every version that was ever submitted gets its frozen path copy.
        for version in VERSIONS:
            if version[7] is not None:  # submitted_at is set
                copy_path_to_version(conn, version[0])
        conn.executemany(
            "INSERT INTO decisions (version_id, stage, decision, reason, decided_by, decided_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            DECISIONS,
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")  # all or nothing: undo everything if any step failed
        raise


def main():
    if DB_PATH.exists():
        DB_PATH.unlink()  # start from an empty database
    conn = connect()
    create_tables(conn)
    seed(conn)
    conn.close()
    print("Seed data loaded into", DB_PATH.name)


if __name__ == "__main__":
    main()