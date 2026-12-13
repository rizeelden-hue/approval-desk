"""Business rules and database work (the "kitchen").

Nothing in this file knows about HTTP. It raises the errors below,
and main.py turns them into HTTP status codes.
"""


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