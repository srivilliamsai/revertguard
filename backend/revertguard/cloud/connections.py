"""Deployment-approved, owner-bound connectors and isolated native harnesses."""

import json
import os
import re
from types import SimpleNamespace

from ..models import DomainError, Proposal
from ..project_service import ProjectService
from ..projects import Project, connection_digest
from ..recovery_adapters import ADAPTERS
from .guardrails import Guardrails
from .harness import HarnessInvestigator
from .project_store import DynamoProjectStore, ProjectRecoveryStore
from .service import CloudRecoveryService
from .store import DynamoStore


def approved_bindings():
    result = json.loads(os.environ.get("REVERTGUARD_PROJECT_BINDINGS", "{}"))
    if (
        not isinstance(result, dict)
        or len(result) > 3
        or any(not re.fullmatch(r"[a-f0-9]{32}", key) for key in result)
    ):
        raise ValueError("Invalid reviewed project bindings")
    return result


class DeploymentCoordinator:
    def __init__(self, store):
        self.store = store

    def assert_recovery_lock(self, project_key, proposal):
        lock = self.store.get(f"LOCK#{proposal.target_id}")
        incident = self.store.get(f"INC#{lock.get('incident_id', '')}") if lock else None
        current = (
            Proposal.model_validate(incident["proposal"])
            if incident and incident.get("proposal")
            else None
        )
        if (
            not current
            or current.id != proposal.id
            or current.action_hash != proposal.action_hash
            or incident["owner"] != proposal.owner
            or incident["status"] != "executing"
        ):
            raise DomainError(
                409, "deployment_guard", "Recovery does not hold the project deployment guard."
            )


class CloudProjectFactory:
    def __init__(self, settings, client, bindings=None, *, read_only=False):
        self.settings, self.client = settings, client
        self.read_only = read_only
        self.bindings = approved_bindings() if bindings is None else bindings
        self.base = DynamoStore(settings.table_name, client("dynamodb"))
        self.metadata = DynamoProjectStore(settings.table_name, client("dynamodb"))
        self.projects = ProjectService(
            self.metadata, mode="cloud", approved=self.bindings, adapter_factory=self.adapter
        )

    def by_key(self, key, *, active=True):
        if not re.fullmatch(r"[a-f0-9]{32}", key):
            raise DomainError(404, "project_not_found", "This project was not found.")
        row = self.metadata.get(f"PROJECT#{key}")
        if not row:
            raise DomainError(404, "project_not_found", "This project was not found.")
        project = Project.model_validate(
            {k: v for k, v in row.items() if k in Project.model_fields}
        )
        if project.key != key or (active and project.status != "active"):
            raise DomainError(
                409, "connection_inactive", "The reviewed project connection is inactive."
            )
        self.binding(project)
        return project

    def binding(self, project):
        binding = self.bindings.get(project.key, {})
        harness = binding.get("harness_arn", "")
        prefix = (
            f"arn:aws:bedrock-agentcore:{project.region}:{project.account_id}:harness/RevertGuard_"
        )
        if (
            project.mode != "cloud"
            or project.account_id != self.settings.account_id
            or project.region != self.settings.region
            or binding.get("configuration_sha256") != connection_digest(project)
            or (not self.read_only and (not harness.startswith(prefix) or "*" in harness))
            or not binding.get("release_ids")
        ):
            raise DomainError(
                409,
                "permissions_pending",
                "The connection needs a reviewed resource and isolated harness binding.",
            )
        return binding

    def adapter(self, project, healthy=None):
        binding = self.binding(project)
        releases = [
            self.projects.release(project, release_id) for release_id in binding["release_ids"]
        ]
        healthy = healthy or next(
            (row for row in releases if row.id == project.healthy_release_id), None
        )
        if not healthy or healthy.id not in {row.id for row in releases}:
            raise DomainError(
                409,
                "release_pending",
                "Include this saved release in the reviewed deployment plan first.",
            )
        clients = {
            name: self.client(name)
            for name in {
                "logs",
                "s3",
                project.connection.kind
                if project.connection.kind != "codedeploy"
                else "codedeploy",
            }
        }
        store = ProjectRecoveryStore(self.base, project)
        return ADAPTERS[project.connection.kind](
            project, healthy, releases, clients, coordinator=DeploymentCoordinator(store)
        )

    def __call__(self, project):
        if self.read_only:
            raise DomainError(
                403, "read_only_tools", "Native tools cannot create a recovery controller."
            )
        if project.status != "active":
            raise DomainError(409, "connection_inactive", "The project connection is inactive.")
        binding = self.binding(project)
        target = self.adapter(project)
        settings = SimpleNamespace(
            **(
                self.settings.model_dump()
                | {
                    "project_key": project.key,
                    "project_revision": project.revision,
                    "target_id": project.id,
                    "function_name": target.resource_name,
                    "alias": target.alias_name,
                    "healthy_version": target.healthy.version,
                    "harness_arn": binding["harness_arn"],
                }
            )
        )
        return CloudRecoveryService(
            settings,
            ProjectRecoveryStore(self.base, project),
            target,
            Guardrails(
                self.client("bedrock-runtime"), settings.guardrail_id, settings.guardrail_version
            ),
            HarnessInvestigator(self.client("bedrock-agentcore"), settings.harness_arn),
            request_guardrails=Guardrails(
                self.client("bedrock-runtime"),
                settings.request_guardrail_id,
                settings.request_guardrail_version,
            ),
        )
