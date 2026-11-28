"""Local KV implementation of the conditional project-record storage contract."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .models import DomainError, Incident


class LocalProjectStore:
    def __init__(self, sqlite_store):
        self.store = sqlite_store
        with self.store.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS project_records (pk TEXT PRIMARY KEY,"
                " record TEXT NOT NULL, version INTEGER NOT NULL)"
            )

    def get(self, key):
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT record,version FROM project_records WHERE pk=?", (key,)
            ).fetchone()
            return json.loads(row["record"]) | {"_version": row["version"]} if row else None

    def put_new(self, key, data):
        self.replace(key, data, None)

    def put_release(self, key, data, claim):
        with self.store.transaction() as db:
            if db.execute("SELECT 1 FROM project_records WHERE pk=?", (claim,)).fetchone():
                raise DomainError(
                    409, "release_exists", "This immutable release version is already saved."
                )
            db.execute("INSERT INTO project_records VALUES (?,?,1)", (claim, "{}"))
            db.execute("INSERT INTO project_records VALUES (?,?,1)", (key, json.dumps(data)))

    def replace(self, key, data, expected):
        document = {key: value for key, value in data.items() if key != "_version"}
        with self.store.transaction() as db:
            existing = db.execute(
                "SELECT version FROM project_records WHERE pk=?", (key,)
            ).fetchone()
            if (expected is None and existing) or (
                expected is not None and (not existing or existing["version"] != expected)
            ):
                raise DomainError(409, "state_changed", "State changed. Refresh and try again.")
            db.execute(
                (
                    "INSERT INTO project_records VALUES (?,?,?) ON CONFLICT(pk) DO "
                    "UPDATE SET record=excluded.record,version=excluded.version"
                ),
                (key, json.dumps(document), 1 if expected is None else expected + 1),
            )

    def for_owner(self, owner, prefix="PROJECT#"):
        with self.store.transaction() as db:
            rows = db.execute(
                "SELECT pk,record,version FROM project_records WHERE substr(pk,1,?)=? ORDER BY pk",
                (len(prefix), prefix),
            ).fetchall()
            return [
                json.loads(row["record"]) | {"_version": row["version"]}
                for row in rows
                if json.loads(row["record"]).get("owner") == owner
            ]

    def recovery_path(self, target_key):
        root = Path(self.store.path)
        return root.with_name(root.stem + ".projects") / f"{target_key}.sqlite3"

    def recorded_incident(self, project, incident_id):
        path = self.recovery_path(project.key)
        if path.exists():
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                data = self.store.load(db, "incidents", incident_id)
                if data and data.get("owner") == project.owner:
                    events = db.execute(
                        "SELECT id,at,stage,title,detail FROM events "
                        "WHERE incident_id=? ORDER BY id",
                        (incident_id,),
                    )
                    return Incident.model_validate(data | {"events": [dict(row) for row in events]})
        raise DomainError(404, "incident_not_found", "This incident was not found.")

    def project_busy(self, target_key):
        path = self.recovery_path(target_key)
        if not path.exists():
            return False
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return bool(db.execute("SELECT 1 FROM target_locks").fetchone())

    def all_projects(self):
        with self.store.transaction() as db:
            return [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT record FROM project_records WHERE substr(pk,1,8)='PROJECT#'"
                ).fetchall()
            ]

    def commit_project(self, key, data, expected, release=None):
        # Local recovery operations acquire this same root transaction before touching
        # a project database. Configuration changes and recovery claims serialize.
        with self.store.transaction() as db:
            row = db.execute("SELECT version FROM project_records WHERE pk=?", (key,)).fetchone()
            if not row or row["version"] != expected:
                raise DomainError(
                    409, "state_changed", "Project settings changed. Refresh and try again."
                )
            if self.project_busy(key.removeprefix("PROJECT#")):
                raise DomainError(409, "target_busy", "A recovery is executing for this project.")
            if release:
                release_key, document, version = release
                updated = db.execute(
                    (
                        "UPDATE project_records SET record=?,version=version+1 WHERE pk=?"
                        " AND version=?"
                    ),
                    (json.dumps(document), release_key, version),
                )
                if updated.rowcount != 1:
                    raise DomainError(
                        409, "state_changed", "Release verification changed. Try again."
                    )
            db.execute(
                "UPDATE project_records SET record=?,version=version+1 WHERE pk=?",
                (json.dumps(data), key),
            )
