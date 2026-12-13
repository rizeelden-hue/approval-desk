"""Shared test setup: every test gets its own fresh, seeded database file."""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect, create_tables
from app.seed import seed

# Seed IDs, named so the tests read like the brief.
LINA, RANIA, FARIS, DANA, SAMI, HUDA, ADMIN = 1, 2, 3, 4, 5, 6, 7
ATLAS, CEDAR = 1, 2
AT1, AT2, CE1 = 1, 2, 3
CE1_V1 = 4        # CE-1 version 1: in approval, waiting at stage 1 (Rania)
AT2_V2_DRAFT = 3  # AT-2 version 2: Rania's draft


@pytest.fixture
def db_path(tmp_path):
    """A brand-new database file in a temporary folder, filled with the seed data."""
    path = tmp_path / "test.db"
    conn = connect(path)
    create_tables(conn)
    seed(conn)
    conn.close()
    return path


@pytest.fixture
def conn(db_path):
    """A direct database connection, for checking what was actually saved."""
    c = connect(db_path)
    yield c
    c.close()


@pytest.fixture
def client(db_path):
    """A fake HTTP client that talks to our app, using the test database."""
    def test_conn():
        c = connect(db_path)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = test_conn
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def as_user(user_id):
    """The header that says who is acting."""
    return {"X-User-Id": str(user_id)}