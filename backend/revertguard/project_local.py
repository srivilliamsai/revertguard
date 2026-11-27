"""Per-owner local connection simulations. No AWS clients are initialized."""

import json
from functools import wraps
from pathlib import Path

from .models import DomainError, Scenario
from .projects import resource_arn
from .service import RecoveryService
from .store import Store


class LocalRecoveryFactory:
    def __init__(self, root_store, projects):
        self.root = root_store
        self.directory = Path(root_store.path).parent / (Path(root_store.path).stem + ".projects")
        self.projects = projects

    def recover_interrupted(self):
        from .projects import Project

        for row in self.projects.store.all_projects():
            project = Project.model_validate(row)
            if project.healthy_release_id:
                self(project).service.recover_interrupted()

    def __call__(self, project):
        release = self.projects.release(project, project.healthy_release_id)
        connection = project.connection
        alias = (
            getattr(connection, "alias", None)
            or getattr(connection, "origin_id", None)
            or ("service" if connection.kind == "ecs" else "deployment-group")
        )
        service = RecoveryService(
            Store(str(self.directory / f"{project.key}.sqlite3")),
            target_id=project.id,
            target_name=project.name,
            resource_name=getattr(connection, "function_name", None) or resource_arn(project),
            alias=alias,
            healthy_version=release.version,
            region=project.region,
            environment=project.environment,
            initial_scenario=Scenario.HEALTHY,
        )
        with self.root.transaction():
            with service.store.transaction() as db:
                row = db.execute(
                    "SELECT value FROM counters WHERE id='project_revision'"
                ).fetchone()
                if not row or row[0] != project.revision:
                    if db.execute("SELECT 1 FROM target_locks").fetchone():
                        raise DomainError(409, "target_busy", "A recovery is executing.")
                    service._save_deployment(db, service._fixture(Scenario.HEALTHY))
                    db.execute(
                        "INSERT OR REPLACE INTO counters VALUES ('project_revision',?)",
                        (project.revision,),
                    )
        return GuardedLocalRecovery(service, self.root, project)


class GuardedLocalRecovery:
    def __init__(self, service, root, project):
        self.service, self.root, self.project = service, root, project

    def __getattr__(self, name):
        value = getattr(self.service, name)
        if not callable(value):
            return value

        @wraps(value)
        def guarded(*args, **kwargs):
            with self.root.transaction() as db:
                row = db.execute(
                    "SELECT record FROM project_records WHERE pk=?",
                    (f"PROJECT#{self.project.key}",),
                ).fetchone()
                current = json.loads(row[0]) if row else {}
                if (
                    current.get("revision") != self.project.revision
                    or current.get("status") != "simulation"
                ):
                    raise DomainError(
                        409,
                        "connection_changed",
                        "Project configuration changed. Refresh and investigate again.",
                    )
                return value(*args, **kwargs)

        return guarded
