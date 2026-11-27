"""Project registration and immutable release history, separate from AWS grants."""

import uuid
from datetime import UTC, datetime

from .models import DomainError
from .projects import Project, Release, connection_digest


class ProjectService:
    def __init__(self, store, *, mode, approved=None, adapter_factory=None, clock=None):
        self.store = store
        self.mode = mode
        self.approved = approved or {}
        self.adapter_factory = adapter_factory
        self.clock = clock or (lambda: datetime.now(UTC))

    def now(self):
        return self.clock().isoformat()

    @staticmethod
    def project_key(project_id, owner):
        import hashlib

        return "PROJECT#" + hashlib.sha256(f"{owner}\0{project_id}".encode()).hexdigest()[:32]

    def get(self, project_id, owner):
        item = self.store.get(self.project_key(project_id, owner))
        if not item or item.get("owner") != owner:
            raise DomainError(404, "project_not_found", "This project was not found.")
        return Project.model_validate(
            {key: value for key, value in item.items() if key in Project.model_fields}
        )

    def list(self, owner):
        return [
            Project.model_validate({k: v for k, v in row.items() if k in Project.model_fields})
            for row in self.store.for_owner(owner, prefix="PROJECT#")
        ]

    def register(self, request, owner):
        project = Project(
            **request.model_dump(),
            owner=owner,
            revision=1,
            created_at=self.now(),
            updated_at=self.now(),
            mode=self.mode,
            status="simulation" if self.mode == "local" else "pending_review",
        )
        project.readiness = (
            ["Local simulation; AWS resources are not accessed."]
            if self.mode == "local"
            else [
                "Review exact AWS resources and permissions before activation.",
                "Save and verify a healthy release.",
            ]
        )
        self.store.put_new(self.project_key(project.id, owner), project.model_dump())
        return project

    def releases(self, project_id, owner):
        project = self.get(project_id, owner)
        return sorted(
            [
                Release.model_validate({k: v for k, v in row.items() if k in Release.model_fields})
                for row in self.store.for_owner(owner, prefix=f"RELEASE#{project.key}#")
            ],
            key=lambda row: row.created_at,
            reverse=True,
        )

    def release(self, project, release_id):
        row = self.store.get(f"RELEASE#{project.key}#{release_id}")
        if not row or row.get("owner") != project.owner or row.get("project_id") != project.id:
            raise DomainError(404, "release_not_found", "This release was not found.")
        return Release.model_validate({k: v for k, v in row.items() if k in Release.model_fields})

    def save_release(self, project_id, request, owner):
        project = self.get(project_id, owner)
        from .recovery_adapters import validate_release

        validate_release(project, request)
        release = Release(
            **request.model_dump(),
            id=uuid.uuid4().hex,
            project_id=project.id,
            project_key=project.key,
            owner=owner,
            created_at=self.now(),
            verification="simulation" if self.mode == "local" else "unverified",
        )
        import hashlib

        claim = (
            f"RELEASEVERSION#{project.key}#" + hashlib.sha256(release.version.encode()).hexdigest()
        )
        self.store.put_release(f"RELEASE#{project.key}#{release.id}", release.model_dump(), claim)
        return release

    def select_healthy(self, project_id, release_id, owner, expected_revision):
        project = self.get(project_id, owner)
        if project.revision != expected_revision:
            raise DomainError(
                409, "state_changed", "Project settings changed. Refresh and try again."
            )
        if self.store.project_busy(project.key):
            raise DomainError(409, "target_busy", "A recovery is executing for this project.")
        release = self.release(project, release_id)
        release_update = None
        if self.mode == "cloud":
            binding = self.approved.get(project.key)
            if not binding or binding["configuration_sha256"] != connection_digest(project):
                raise DomainError(
                    409,
                    "permissions_pending",
                    (
                        "This connection needs reviewed AWS permissions before it can "
                        "verify a release."
                    ),
                )
            try:
                adapter = self.adapter_factory(project, release)
                adapter.verify_artifact(release)
                checks = adapter.checks(release.version)
            except DomainError:
                raise
            except Exception as error:
                raise DomainError(
                    409,
                    "connection_check_failed",
                    "AWS connection checks did not complete. Review the setup plan and release.",
                ) from error
            if (
                len(checks) != len(project.health_checks)
                or {row["name"] for row in checks} != {row.name for row in project.health_checks}
                or not all(
                    check["passed"] and check["version"] == release.version for check in checks
                )
            ):
                raise DomainError(
                    409, "unhealthy_release", "The selected release failed its health checks."
                )
            release.verification = "healthy"
            release.verified_at = self.now()
            release.checks = checks
            row = self.store.get(f"RELEASE#{project.key}#{release.id}")
            release_update = (
                f"RELEASE#{project.key}#{release.id}",
                release.model_dump(),
                row["_version"],
            )
            project.status = "active"
            project.readiness = ["Reviewed AWS connection and healthy release verified."]
        else:
            project.status = "simulation"
        project.healthy_release_id = release.id
        project.revision += 1
        project.updated_at = self.now()
        self.store.commit_project(
            self.project_key(project.id, owner),
            project.model_dump(),
            expected_revision,
            release_update,
        )
        return project

    def pause(self, project_id, owner, expected_revision):
        project = self.get(project_id, owner)
        if project.revision != expected_revision or self.store.project_busy(project.key):
            raise DomainError(409, "state_changed", "Project changed or a recovery is executing.")
        project.status = "paused"
        project.revision += 1
        project.updated_at = self.now()
        self.store.commit_project(
            self.project_key(project.id, owner), project.model_dump(), expected_revision
        )
        return project

    def plan(self, project_id, owner):
        from .connection_plan import connection_plan

        project = self.get(project_id, owner)
        releases = self.releases(project_id, owner)
        selected = releases[:8]
        if project.healthy_release_id and not any(
            row.id == project.healthy_release_id for row in selected
        ):
            selected = [self.release(project, project.healthy_release_id), *releases[:7]]
        return connection_plan(project, selected)

    def resume(self, project_id, owner, expected_revision):
        project = self.get(project_id, owner)
        if (
            project.revision != expected_revision
            or project.status != "paused"
            or not project.healthy_release_id
        ):
            raise DomainError(
                409,
                "state_changed",
                "A paused connection needs its saved healthy release and current settings.",
            )
        if self.mode == "cloud":
            self.adapter_factory(project).control_checks()
        project.status = "simulation" if self.mode == "local" else "active"
        project.revision += 1
        project.updated_at = self.now()
        self.store.commit_project(
            self.project_key(project.id, owner), project.model_dump(), expected_revision
        )
        return project
