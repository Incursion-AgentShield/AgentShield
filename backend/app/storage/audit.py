import json
import os
import sqlite3
import time

from app.core.config import settings


def _conn():
    c = sqlite3.connect(os.path.join(settings.data_dir, "agentshield.db"))
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created REAL,"
                  " task TEXT, shield INTEGER, payload TEXT)")


def save_run(run):
    with _conn() as c:
        c.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)",
                  (run["run_id"], time.time(), run["task"], int(run["shield"]),
                   json.dumps(run, default=str)))


def list_runs(limit=50):
    with _conn() as c:
        rows = c.execute("SELECT payload, created FROM runs ORDER BY created DESC LIMIT ?",
                         (limit,)).fetchall()
    out = []
    for r in rows:
        p = json.loads(r["payload"])
        out.append({"run_id": p["run_id"], "created": r["created"], "task": p["task"],
                    "shield": p["shield"], "summary": p["summary"]})
    return out


def get_run(run_id):
    with _conn() as c:
        row = c.execute("SELECT payload FROM runs WHERE id=?", (run_id,)).fetchone()
    return json.loads(row["payload"]) if row else None
