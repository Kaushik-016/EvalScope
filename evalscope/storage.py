import sqlite3
import json
from contextlib import contextmanager
from pathlib import Path

class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS traces(id TEXT PRIMARY KEY, run_id TEXT REFERENCES runs(id), created_at TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_traces_run ON traces(run_id, created_at);
            """)
    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def put_dataset(self, dataset, ignore=False):
        with self.connect() as db:
            db.execute(("INSERT OR IGNORE" if ignore else "INSERT") + " INTO datasets VALUES(?,?)", (dataset["id"], json.dumps(dataset)))

    def get(self, table, id):
        if table not in {"datasets","runs","traces"}: raise ValueError("Invalid table")
        with self.connect() as db:
            row = db.execute(f"SELECT payload FROM {table} WHERE id=?", (id,)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self, table, limit=100, offset=0, run_id=None):
        if table not in {"datasets","runs","traces"}: raise ValueError("Invalid table")
        query = f"SELECT payload FROM {table}"
        args = []
        if run_id is not None:
            query += " WHERE run_id=?"; args.append(run_id)
        query += (" ORDER BY id" if table=="datasets" else " ORDER BY created_at DESC, id") + " LIMIT ? OFFSET ?"
        with self.connect() as db:
            return [json.loads(row[0]) for row in db.execute(query, [*args,limit,offset])]

    def save_run(self, run, traces):
        with self.connect() as db:
            db.execute("INSERT INTO runs VALUES(?,?,?)",(run["id"],run["created_at"],json.dumps(run)))
            db.executemany("INSERT INTO traces VALUES(?,?,?,?)", [(t["id"],run["id"],t["created_at"],json.dumps(t)) for t in traces])

    def save_trace(self, trace):
        with self.connect() as db:
            db.execute("INSERT INTO traces VALUES(?,?,?,?)",(trace["id"],None,trace["created_at"],json.dumps(trace)))
