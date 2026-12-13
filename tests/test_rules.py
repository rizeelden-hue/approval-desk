"""Tests for the business rules that protect data integrity."""
import threading

from app import service
from app.db import connect, create_tables
from app.seed import seed
from tests.conftest import (
    ADMIN, AT1, AT2_V2_DRAFT, CE1, CE1_V1, CEDAR, DANA, FARIS, HUDA, LINA, RANIA, SAMI, as_user,
)


def decide(client, user, version_id, stage, decision="approve", reason=None):
    body = {"stage": stage, "decision": decision}
    if reason is not None:
        body["reason"] = reason
    return client.post(f"/versions/{version_id}/decisions", json=body, headers=as_user(user))


def count_decisions(conn, version_id):
    return conn.execute(
        "SELECT COUNT(*) FROM decisions WHERE version_id = ?", (version_id,)
    ).fetchone()[0]


# ---------- Required by the brief ----------

def test_wrong_approver_is_rejected(client, conn):
    # Dana approves for Atlas, not Cedar; Faris is not on Cedar's path at all.
    assert decide(client, DANA, CE1_V1, stage=1).status_code == 403
    assert decide(client, FARIS, CE1_V1, stage=1).status_code == 403
    assert count_decisions(conn, CE1_V1) == 0




def test_stale_decision_on_superseded_version_is_rejected(client):
    # Lina writes and submits version 2 of CE-1, so version 1 becomes Superseded (rule 5).
    draft = client.post(f"/reports/{CE1}/versions", json={"content": "v2"}, headers=as_user(LINA))
    assert draft.status_code == 201
    v2 = draft.json()["version_id"]
    assert client.post(f"/versions/{v2}/submit", headers=as_user(LINA)).status_code == 200

    # Rania's decision still names the old version: it is stale.
    response = decide(client, RANIA, CE1_V1, stage=1)
    assert response.status_code == 409
    report = client.get(f"/reports/{CE1}").json()
    assert [v["status"] for v in report["versions"]] == ["superseded", "in_approval"]


def test_repeated_request_is_recorded_only_once(client, conn):
    first = decide(client, RANIA, CE1_V1, stage=1)
    second = decide(client, RANIA, CE1_V1, stage=1)  # double-click / automatic retry
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["decision_id"] == first.json()["decision_id"]
    assert count_decisions(conn, CE1_V1) == 1


def test_different_second_decision_on_same_stage_is_rejected(client, conn):
    assert decide(client, RANIA, CE1_V1, stage=1).status_code == 201
    response = decide(client, RANIA, CE1_V1, stage=1, decision="return", reason="Changed my mind")
    assert response.status_code == 409
    assert count_decisions(conn, CE1_V1) == 1


def test_out_of_order_decision_is_rejected(client, conn):
    # CE-1 v1 is waiting at stage 1; Huda (stage 3) tries to approve now.
    response = decide(client, HUDA, CE1_V1, stage=3)
    assert response.status_code == 409
    assert count_decisions(conn, CE1_V1) == 0


def test_author_who_is_an_approver_cannot_submit(client, conn):
    # Rania wrote AT-2 v2 and is Atlas's stage 1 approver (rule 7 conflict in the seed data).
    response = client.post(f"/versions/{AT2_V2_DRAFT}/submit", headers=as_user(RANIA))
    assert response.status_code == 409
    # Nothing was half-done: still a draft, no frozen path copied.
    status = conn.execute("SELECT status FROM versions WHERE id = ?", (AT2_V2_DRAFT,)).fetchone()[0]
    assert status == "draft"
    snapshot_rows = conn.execute(
        "SELECT COUNT(*) FROM version_stages WHERE version_id = ?", (AT2_V2_DRAFT,)
    ).fetchone()[0]
    assert snapshot_rows == 0


def test_self_approval_is_rejected_even_if_author_is_on_the_path(client, conn):
    # Second line of defence: force a version whose frozen path names its own author,
    # then check the decision itself is still refused.
    conn.execute(
        "UPDATE version_stages SET approver_id = ? WHERE version_id = ? AND position = 1",
        (LINA, CE1_V1),
    )
    response = decide(client, LINA, CE1_V1, stage=1)  # Lina authored CE-1 v1
    assert response.status_code == 403
    assert count_decisions(conn, CE1_V1) == 0


def test_path_change_after_submission_does_not_affect_submitted_version(client):
    # Admin makes Faris Cedar's stage 1 approver AFTER CE-1 v1 was submitted.
    new_path = {"stages": [
        {"name": "Internal review", "approver_id": FARIS},
        {"name": "Client approval", "approver_id": HUDA},
    ]}
    response = client.put(f"/clients/{CEDAR}/approval-path", json=new_path, headers=as_user(ADMIN))
    assert response.status_code == 200

    # CE-1 v1 still follows its frozen 3-stage path with Rania at stage 1 (rule 4).
    assert decide(client, FARIS, CE1_V1, stage=1).status_code == 403
    assert decide(client, RANIA, CE1_V1, stage=1).status_code == 201
    stages = client.get(f"/reports/{CE1}").json()["versions"][0]["stages"]
    assert [s["approver"] for s in stages] == ["Rania Haddad", "Sami Odeh", "Huda Mansour"]

    # A version submitted after the change uses the new path.
    v2 = client.post(f"/reports/{CE1}/versions", json={"content": "v2"}, headers=as_user(LINA))
    client.post(f"/versions/{v2.json()['version_id']}/submit", headers=as_user(LINA))
    stages = client.get(f"/reports/{CE1}").json()["versions"][1]["stages"]
    assert [s["approver"] for s in stages] == ["Faris Nasser", "Huda Mansour"]    




def test_two_different_decisions_at_the_same_moment(tmp_path):
    """Two real threads, each with its own database connection, released together.

    Repeated several times because a race may not show up on every run.
    """
    for attempt in range(15):
        path = tmp_path / f"race_{attempt}.db"
        setup = connect(path)
        create_tables(setup)
        seed(setup)
        setup.close()

        start_together = threading.Barrier(2)
        outcomes = []

        def act(decision, reason):
            conn = connect(path)
            try:
                start_together.wait()  # both threads go at the same instant
                service.record_decision(conn, RANIA, CE1_V1, 1, decision, reason)
                outcomes.append("ok")
            except service.Conflict:
                outcomes.append("conflict")
            finally:
                conn.close()

        threads = [
            threading.Thread(target=act, args=("approve", None)),
            threading.Thread(target=act, args=("return", "Needs more work")),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert sorted(outcomes) == ["conflict", "ok"]  # exactly one winner
        check = connect(path)
        rows = check.execute("SELECT decision FROM decisions WHERE version_id = ?", (CE1_V1,)).fetchall()
        status = check.execute("SELECT status FROM versions WHERE id = ?", (CE1_V1,)).fetchone()[0]
        check.close()
        assert len(rows) == 1
        # The version's status matches the single decision that won.
        assert status == ("in_approval" if rows[0][0] == "approve" else "returned")    