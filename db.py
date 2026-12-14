"""Database layer for the SmartHomeHub app.

Every statement goes through query() / execute() so the UI can show the
exact SQL (with parameter values filled in) that ran for each page.
"""
import os
import sqlite3
from contextlib import contextmanager

from flask import g

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("SMARTHOME_DB", os.path.join(BASE_DIR, "smarthomehub.db"))

# SQL run by the most recent POST action, shown on the page we redirect to.
LAST_ACTION_LOG = []


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")  # needed for ON DELETE CASCADE
        g.db = conn
        g.sql_log = []
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def render_sql(sql, params=()):
    """Fill ? placeholders with literal values so the log is readable."""
    parts = sql.split("?")
    if len(parts) - 1 != len(params):
        return sql
    out = parts[0]
    for p, rest in zip(params, parts[1:]):
        out += _literal(p) + rest
    return out.strip()


def _log(sql, params):
    get_db()
    g.sql_log.append(render_sql(sql, params))


def query(sql, params=()):
    """Run a SELECT and return a list of dicts."""
    _log(sql, params)
    cur = get_db().execute(sql, params)
    return [dict(r) for r in cur.fetchall()]


def query_one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def query_with_columns(sql, params=()):
    _log(sql, params)
    cur = get_db().execute(sql, params)
    cols = [d[0] for d in cur.description] if cur.description else []
    return cols, [list(r) for r in cur.fetchall()]


def execute(sql, params=()):
    """Run INSERT/UPDATE/DELETE and return the number of affected rows."""
    _log(sql, params)
    cur = get_db().execute(sql, params)
    return cur.rowcount


@contextmanager
def transaction():
    """Commit on success, roll back everything on any error."""
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        g.sql_log.append("-- ROLLBACK (statement failed, no changes were saved)")
        raise


def next_id(table, col):
    row = query_one(f'SELECT COALESCE(MAX({col}), 0) + 1 AS N FROM {table}')
    return row["N"]


def init_db(force=False):
    """Create the database from schema.sql + seed.sql if it doesn't exist."""
    if os.path.exists(DB_PATH) and not force:
        return
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    with open(os.path.join(BASE_DIR, "schema.sql")) as f:
        conn.executescript(f.read())
    with open(os.path.join(BASE_DIR, "seed.sql")) as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()
