"""Bounded stored-state reads. No target adapters are initialized by these readers."""

import hashlib
import heapq
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from .projects import Project


@dataclass
class DashboardRecords:
    incidents: list[dict] = field(default_factory=list)
    projects: list[dict] = field(default_factory=list)
    truncated: bool = False
    used: int | None = None
    limit: int | None = None
    health: dict = field(default_factory=dict)


def health_key(owner: str, project_id: str) -> str:
    return "DASHHEALTH#" + hashlib.sha256(f"{owner}\0{project_id}".encode()).hexdigest()


class LocalDashboardSource:
    def __init__(self, root_store):
        self.root = root_store

    @staticmethod
    def read_database(path: Path):
        return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))

    def read_incidents(self, path, owner, project_id, since, until, *, anchor=None, limit=501):
        predicate = ""
        params = [owner, since, until]
        if anchor:
            predicate = "AND (json_extract(data,'$.created_at'), ? || id) < (?, ?) "
            params.extend([project_id + "#", *anchor])
        with self.read_database(Path(path)) as db:
            items = [
                json.loads(row[0]) | {"_project_id": project_id}
                for row in db.execute(
                    "SELECT data FROM incidents WHERE json_extract(data,'$.owner')=? "
                    "AND json_extract(data,'$.created_at') BETWEEN ? AND ? "
                    + predicate
                    + "ORDER BY json_extract(data,'$.created_at') DESC,id DESC LIMIT ?",
                    (*params, limit),
                )
            ]
            if items:
                by_id = {item["id"]: item for item in items}
                placeholders = ",".join("?" for _ in items)
                for row in db.execute(
                    "SELECT incident_id,id,at,stage,title FROM events "
                    f"WHERE incident_id IN ({placeholders}) ORDER BY id",
                    tuple(by_id),
                ):
                    by_id[row[0]].setdefault("events", []).append(
                        dict(zip(("id", "at", "stage", "title"), row[1:], strict=True))
                    )
                for row in db.execute(
                    "SELECT incident_id,origin FROM incident_telemetry "
                    f"WHERE incident_id IN ({placeholders})",
                    tuple(by_id),
                ):
                    by_id[row[0]]["origin"] = row[1]
            return items

    def read(self, owner, since, until):
        result = DashboardRecords(limit=250)
        result.incidents = self.read_incidents(
            self.root.path, owner, "sandbox:checkout-dev", since, until
        )
        with self.read_database(Path(self.root.path)) as db:
            result.projects = [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT record FROM project_records WHERE substr(pk,1,8)='PROJECT#' "
                    "AND json_extract(record,'$.owner')=? ORDER BY pk LIMIT 101",
                    (owner,),
                )
            ]
            counter = db.execute("SELECT value FROM counters WHERE id='investigations'").fetchone()
            result.used = counter[0] if counter else 0
            result.health = {
                row[0]: json.loads(row[1])
                for row in db.execute(
                    "SELECT project_id,snapshot FROM dashboard_health "
                    "WHERE owner=? AND snapshot IS NOT NULL LIMIT 101",
                    (owner,),
                )
            }
        result.truncated = len(result.projects) > 100
        result.projects = result.projects[:100]
        directory = Path(self.root.path).parent / (Path(self.root.path).stem + ".projects")

        for item in result.projects:
            project = Project.model_validate(item)
            path = directory / f"{project.key}.sqlite3"
            if path.exists():
                result.incidents.extend(
                    self.read_incidents(path, owner, f"project:{project.id}", since, until)
                )
        result.incidents.sort(key=lambda row: (row["created_at"], row["id"]), reverse=True)
        result.truncated |= len(result.incidents) > 500
        result.incidents = result.incidents[:500]
        return result

    def history_batch(self, owner, since, until, project_id, anchor, size):
        root = Path(self.root.path)
        sources = []
        if project_id in (None, "sandbox:checkout-dev"):
            sources.append((root, "sandbox:checkout-dev", "Checkout API"))
        if project_id != "sandbox:checkout-dev":
            with self.read_database(root) as db:
                rows = db.execute(
                    "SELECT record FROM project_records WHERE substr(pk,1,8)='PROJECT#' "
                    "AND json_extract(record,'$.owner')=? "
                    "AND (? IS NULL OR 'project:' || json_extract(record,'$.id')=?)",
                    (owner, project_id, project_id),
                )
                for (raw,) in rows:
                    project = Project.model_validate_json(raw)
                    path = root.with_name(root.stem + ".projects") / f"{project.key}.sqlite3"
                    if path.exists():
                        sources.append((path, "project:" + project.id, project.name))

        def candidates():
            for path, scope, name in sources:
                for item in self.read_incidents(
                    path, owner, scope, since, until, anchor=anchor, limit=size + 1
                ):
                    key = (item["created_at"], scope + "#" + item["id"])
                    yield key, item | {"_project_name": name}

        rows = heapq.nlargest(size + 1, candidates(), key=lambda pair: pair[0])
        return rows[:size], rows[size - 1][0] if len(rows) > size else None

    def health(self, owner, project_id):
        with self.read_database(Path(self.root.path)) as db:
            row = db.execute(
                "SELECT snapshot FROM dashboard_health WHERE owner=? AND project_id=?",
                (owner, project_id),
            ).fetchone()
            return json.loads(row[0]) if row and row[0] else {}

    def reserve_refresh(self, owner, project_id, now):
        with self.root.transaction() as db:
            row = db.execute(
                "SELECT next_refresh FROM dashboard_health WHERE owner=? AND project_id=?",
                (owner, project_id),
            ).fetchone()
            if row and row[0] > now:
                return False
            db.execute(
                "INSERT INTO dashboard_health(owner,project_id,next_refresh) VALUES (?,?,?) "
                "ON CONFLICT(owner,project_id) DO UPDATE SET next_refresh=excluded.next_refresh",
                (owner, project_id, now + 30),
            )
            return True

    def save_health(self, owner, project_id, snapshot):
        with self.root.transaction() as db:
            db.execute(
                "UPDATE dashboard_health SET snapshot=? WHERE owner=? AND project_id=?",
                (json.dumps(snapshot), owner, project_id),
            )
