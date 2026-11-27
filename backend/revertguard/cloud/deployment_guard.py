"""Shared deployment leases for providers without API revision preconditions."""

import re

from ..models import DomainError


class DeploymentGuard:
    def __init__(self, store, project):
        self.store, self.project = store, project

    @property
    def key(self):
        return f"LOCK#{self.project.id}"

    def acquire(self, run_id):
        if not re.fullmatch(r"[A-Za-z0-9._/-]{8,128}", run_id):
            raise DomainError(422, "invalid_run", "Use a unique CI run identifier.")
        existing = self.store.get(self.key)
        if existing:
            if existing.get("kind") == "deployment" and existing.get("run_id") == run_id:
                return {"acquired": True, "run_id": run_id}
            raise DomainError(
                409, "target_busy", "Another deployment or recovery owns this target."
            )
        lock = {"pk": self.key, "kind": "deployment", "run_id": run_id}
        self.store.transact(
            [
                {
                    "Put": {
                        "TableName": self.store.table_name,
                        "Item": self.store.encode(lock),
                        "ConditionExpression": "attribute_not_exists(pk)",
                    }
                }
            ]
        )
        return {"acquired": True, "run_id": run_id}

    def release(self, run_id, expected_version, target):
        # There is deliberately no force release, timer takeover or blind retry.
        before = target.alias()
        after = target.alias()
        if (
            before != after
            or after.get("FunctionVersion") != expected_version
            or not after.get("DeploymentReady")
        ):
            raise DomainError(
                409,
                "deployment_unsettled",
                "Keep the guard until the expected deployment is stable.",
            )
        self.store.transact(
            [
                {
                    "Delete": {
                        "TableName": self.store.table_name,
                        "Key": self.store.encode({"pk": self.key}),
                        "ConditionExpression": "#kind = :kind AND run_id = :run",
                        "ExpressionAttributeNames": {"#kind": "kind"},
                        "ExpressionAttributeValues": self.store.encode(
                            {":kind": "deployment", ":run": run_id}
                        ),
                    }
                }
            ]
        )
        return {"released": True, "run_id": run_id}
