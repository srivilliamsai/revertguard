import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class Store:
    """SQLite adapter. Transactions serialize approval and simulated alias changes."""

    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS deployments (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL,
                    at TEXT NOT NULL, stage TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, owner TEXT NOT NULL, expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS decisions (
                    proposal_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL, owner TEXT NOT NULL,
                    request_key TEXT NOT NULL, payload_hash TEXT NOT NULL,
                    decision TEXT NOT NULL, consumed INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS target_locks (
                    target_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL, expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mutations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL,
                    from_version TEXT NOT NULL, to_version TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS counters (id TEXT PRIMARY KEY, value INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS failure_receipts (
                    id TEXT PRIMARY KEY, incident_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS incident_telemetry (
                    incident_id TEXT PRIMARY KEY, origin TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dashboard_health (
                    owner TEXT NOT NULL, project_id TEXT NOT NULL,
                    next_refresh REAL NOT NULL, snapshot TEXT,
                    PRIMARY KEY(owner, project_id)
                );
                CREATE INDEX IF NOT EXISTS incident_owner_date ON incidents(
                    json_extract(data,'$.owner'), json_extract(data,'$.created_at') DESC, id DESC
                );
                CREATE INDEX IF NOT EXISTS event_incident ON events(incident_id, id);
            """)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def load(db: sqlite3.Connection, table: str, key: str) -> dict | None:
        if table not in {"incidents", "deployments"}:
            raise ValueError("Unsupported table")
        row = db.execute(f"SELECT data FROM {table} WHERE id=?", (key,)).fetchone()
        return json.loads(row["data"]) if row else None

    @staticmethod
    def save(db: sqlite3.Connection, table: str, key: str, data: dict) -> None:
        if table not in {"incidents", "deployments"}:
            raise ValueError("Unsupported table")
        db.execute(
            f"INSERT INTO {table}(id,data) VALUES (?,?) "
            "ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (key, json.dumps(data)),
        )
