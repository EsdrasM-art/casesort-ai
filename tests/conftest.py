from datetime import date

import pytest

from casesort.db import connect
from casesort.extraction import OfflineExtractor
from casesort.seed import seed


@pytest.fixture
def conn(tmp_path):
    """A fresh in-memory database with the synthetic demo data, nothing reviewed."""
    c = connect(":memory:")
    seed(c, str(tmp_path / "uploads"), OfflineExtractor(), reviewed=False)
    return c


@pytest.fixture
def users(conn):
    return {r["username"]: r for r in conn.execute("SELECT * FROM users")}


def matter_id(conn, number):
    return conn.execute("SELECT id FROM matters WHERE matter_number = ?", (number,)).fetchone()["id"]


def candidates(conn, number, field=None):
    sql = ("SELECT c.* FROM candidates c JOIN matters m ON m.id = c.matter_id"
           " WHERE m.matter_number = ?")
    args = [number]
    if field:
        sql += " AND c.field = ?"
        args.append(field)
    return conn.execute(sql + " ORDER BY c.id", args).fetchall()


def open_flags(conn, number, kind=None):
    rows = conn.execute(
        "SELECT f.* FROM flags f JOIN matters m ON m.id = f.matter_id"
        " WHERE m.matter_number = ? AND f.status = 'open'", (number,)).fetchall()
    return [r for r in rows if kind is None or r["kind"] == kind]


TODAY = date.today()
