"""Business rules and database work (the "kitchen").

Nothing in this file knows about HTTP. It raises the errors below,
and main.py turns them into HTTP status codes.
"""
from contextlib import contextmanager
from datetime import datetime, timezone


# ---------- Errors ----------
# Each error type carries the HTTP status code it should become.

class ServiceError(Exception):
    status_code = 400


class NotFound(ServiceError):      # "which": the thing doesn't exist
    status_code = 404


class Forbidden(ServiceError):     # "who": this person isn't allowed
    status_code = 403


class Conflict(ServiceError):      # "when/state": clashes with the current data
    status_code = 409


class Invalid(ServiceError):       # "what": the request itself is incomplete or wrong
    status_code = 422

# ---------- Small helpers ----------

def now():
    """Current time in UTC, as text like 2026-12-13T14:00:00+00:00."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def write_transaction(conn):
    """All-or-nothing block that also locks the database for writing.

    BEGIN IMMEDIATE takes the write lock *before* we read and check anything.
    A second request arriving at the same moment waits here until we finish,
    and then sees our changes. COMMIT saves everything; ROLLBACK undoes everything.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def get_user(conn, user_id):
    user = conn.execute("SELECT id, name FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        raise Forbidden(f"Unknown user {user_id}")
    return user


def has_role(conn, user_id, role):
    row = conn.execute(
        "SELECT 1 FROM user_roles WHERE user_id = ? AND role = ?", (user_id, role)
    ).fetchone()
    return row is not None


def get_version(conn, version_id):
    version = conn.execute(
        """
        SELECT v.*, r.client_id
        FROM versions v JOIN reports r ON r.id = v.report_id
        WHERE v.id = ?
        """,
        (version_id,),
    ).fetchone()
    if version is None:
        raise NotFound(f"Version {version_id} does not exist")
    return version


def clean_text(text):
    """Strip spaces; treat a blank string as missing."""
    if text is None:
        return None
    text = text.strip()
    return text or None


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

def version_summary(conn, version_id):
    v = get_version(conn, version_id)
    return {
        "version_id": v["id"],
        "report_id": v["report_id"],
        "number": v["number"],
        "author_id": v["author_id"],
        "status": v["status"],
        "content": v["content"],
    }
# ---------- Reading ----------

def current_stage(conn, version_id):
    """The lowest stage of a version's frozen path that has no decision yet (or None)."""
    return conn.execute(
        """
        SELECT vs.position, vs.name, vs.approver_id, u.name AS approver
        FROM version_stages vs
        JOIN users u ON u.id = vs.approver_id
        WHERE vs.version_id = ?
          AND NOT EXISTS (SELECT 1 FROM decisions d
                          WHERE d.version_id = vs.version_id AND d.stage = vs.position)
        ORDER BY vs.position
        LIMIT 1
        """,
        (version_id,),
    ).fetchone()


def get_report(conn, report_id):
    """A report's current status plus its full history: versions, stages, decisions."""
    report = conn.execute(
        """
        SELECT r.id, r.code, r.title, c.name AS client
        FROM reports r JOIN clients c ON c.id = r.client_id
        WHERE r.id = ?
        """,
        (report_id,),
    ).fetchone()
    if report is None:
        raise NotFound(f"Report {report_id} does not exist")

    versions = []
    for v in conn.execute(
        """
        SELECT v.id, v.number, u.name AS author, v.status, v.content,
               v.created_at, v.submitted_at, v.closed_at
        FROM versions v JOIN users u ON u.id = v.author_id
        WHERE v.report_id = ?
        ORDER BY v.number
        """,
        (report_id,),
    ):
        stages = []
        for s in conn.execute(
            """
            SELECT vs.position, vs.name, a.name AS approver, vs.allows_early_return,
                   d.decision, d.reason, du.name AS decided_by, d.decided_at
            FROM version_stages vs
            JOIN users a ON a.id = vs.approver_id
            LEFT JOIN decisions d ON d.version_id = vs.version_id AND d.stage = vs.position
            LEFT JOIN users du ON du.id = d.decided_by
            WHERE vs.version_id = ?
            ORDER BY vs.position
            """,
            (v["id"],),
        ):
            stages.append({
                "stage": s["position"],
                "name": s["name"],
                "approver": s["approver"],
                "allows_early_return": bool(s["allows_early_return"]),
                "decision": None if s["decision"] is None else {
                    "decision": s["decision"],
                    "reason": s["reason"],
                    "decided_by": s["decided_by"],
                    "decided_at": s["decided_at"],
                },
            })

        waiting_at = None
        if v["status"] == "in_approval":
            cs = current_stage(conn, v["id"])
            waiting_at = {"stage": cs["position"], "name": cs["name"], "approver": cs["approver"]}

        versions.append({
            "version_id": v["id"],
            "number": v["number"],
            "author": v["author"],
            "status": v["status"],
            "waiting_at": waiting_at,
            "content": v["content"],
            "created_at": v["created_at"],
            "submitted_at": v["submitted_at"],
            "closed_at": v["closed_at"],
            "stages": stages,  # empty for a draft: it has no frozen path yet
        })

    latest = versions[-1] if versions else None
    return {
        "report_id": report["id"],
        "code": report["code"],
        "title": report["title"],
        "client": report["client"],
        "status": latest["status"] if latest else "no versions",
        "latest_version": latest["number"] if latest else None,
        "versions": versions,
    }



# ---------- Drafts ----------

def create_draft(conn, user_id, report_id, content):
    """A consultant starts a new version of a report. It is a draft until submitted."""
    content = clean_text(content)
    if content is None:
        raise Invalid("Content must not be empty")

    with write_transaction(conn):
        get_user(conn, user_id)
        if not has_role(conn, user_id, "consultant"):
            raise Forbidden("Only consultants can create versions")
        if conn.execute("SELECT 1 FROM reports WHERE id = ?", (report_id,)).fetchone() is None:
            raise NotFound(f"Report {report_id} does not exist")
        if conn.execute(
            "SELECT 1 FROM versions WHERE report_id = ? AND status = 'draft'", (report_id,)
        ).fetchone() is not None:
            raise Conflict("This report already has a draft; edit or submit it first")

        # The server picks the next number; users never choose it.
        number = conn.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 FROM versions WHERE report_id = ?", (report_id,)
        ).fetchone()[0]
        cursor = conn.execute(
            """
            INSERT INTO versions (report_id, number, author_id, content, status, created_at)
            VALUES (?, ?, ?, ?, 'draft', ?)
            """,
            (report_id, number, user_id, content, now()),
        )
        version_id = cursor.lastrowid
    return version_summary(conn, version_id)


def edit_draft(conn, user_id, version_id, content):
    """Only the author may change a version, and only while it is still a draft."""
    content = clean_text(content)
    if content is None:
        raise Invalid("Content must not be empty")

    with write_transaction(conn):
        get_user(conn, user_id)
        version = get_version(conn, version_id)
        if version["author_id"] != user_id:
            raise Forbidden("Only the author can edit this version")
        if version["status"] != "draft":
            # Rule 3: submitted and approved versions are locked.
            raise Conflict(f"Version is {version['status']}; only drafts can be edited")
        conn.execute("UPDATE versions SET content = ? WHERE id = ?", (content, version_id))
    return version_summary(conn, version_id)




# ---------- Submitting ----------

def submit_version(conn, user_id, version_id):
    """The author sends a draft into approval, starting at stage 1."""
    with write_transaction(conn):
        get_user(conn, user_id)
        version = get_version(conn, version_id)
        if version["author_id"] != user_id:
            raise Forbidden("Only the author can submit this version")
        if version["status"] != "draft":
            raise Conflict(f"Version is {version['status']}; only drafts can be submitted")

        path = conn.execute(
            "SELECT position, approver_id FROM path_stages WHERE client_id = ?",
            (version["client_id"],),
        ).fetchall()
        if not path:
            raise Conflict("This client has no approval path")
        # Decision: refuse up front if the author would have to approve their own work (rule 7).
        for stage in path:
            if stage["approver_id"] == user_id:
                raise Conflict(
                    f"The author is the approver of stage {stage['position']}; "
                    "an admin must change the approval path before this version can be submitted"
                )

        timestamp = now()
        # Rule 5: an earlier version still in approval becomes Superseded.
        conn.execute(
            """
            UPDATE versions SET status = 'superseded', closed_at = ?
            WHERE report_id = ? AND status = 'in_approval'
            """,
            (timestamp, version["report_id"]),
        )
        conn.execute(
            "UPDATE versions SET status = 'in_approval', submitted_at = ? WHERE id = ?",
            (timestamp, version_id),
        )
        # Rule 4: freeze the path as it is right now.
        copy_path_to_version(conn, version_id)
    return version_summary(conn, version_id)