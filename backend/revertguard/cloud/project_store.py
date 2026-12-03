"""Owned project metadata and project-scoped transactional recovery records."""

from ..models import DomainError, Incident
from .store import DynamoStore


class DynamoProjectStore(DynamoStore):
    def __init__(self, table_name, client):
        super().__init__(table_name, client, metadata_key="_version")

    def put_op(self, key, data, expected=None):
        operation = super().put_op(key, data, expected)
        if key.startswith("PROJECT#"):
            operation["Put"]["Item"]["active"] = {"BOOL": data.get("status") == "active"}
        return operation

    def recorded_incident(self, project, incident_id):
        item = self.get(f"PROJECTDATA#{project.key}#INC#{incident_id}")
        if not item or item.get("owner") != project.owner:
            raise DomainError(404, "incident_not_found", "This incident was not found.")
        return Incident.model_validate({k: item[k] for k in Incident.model_fields if k in item})

    def project_busy(self, key):
        # Locks are never stolen on a timer: an unknown deployment outcome stays locked.
        project = self.get(f"PROJECT#{key}")
        return bool(project and self.get(f"PROJECTDATA#{key}#LOCK#{project['id']}"))

    def put_release(self, key, data, claim):
        self.transact([self.put_op(claim, {}), self.put_op(key, data)])

    def commit_project(self, key, data, expected, release=None):
        lock = f"PROJECTDATA#{key.removeprefix('PROJECT#')}#LOCK#{data['id']}"
        operations = [
            self.put_op(key, data, expected),
            {
                "ConditionCheck": {
                    "TableName": self.table_name,
                    "Key": self.encode({"pk": lock}),
                    "ConditionExpression": "attribute_not_exists(pk)",
                }
            },
        ]
        if release:
            operations.append(self.put_op(*release))
        self.transact(operations)


class ProjectRecoveryStore:
    """The namespace comes from server-owned metadata, never model tool arguments."""

    def __init__(self, base, project):
        self.base, self.project = base, project
        self.table_name = base.table_name
        self.prefix = f"PROJECTDATA#{project.key}#"

    def scoped(self, key):
        return self.prefix + key

    def encode(self, data):
        if "pk" in data:
            data = data | {"pk": self.scoped(data["pk"])}
        return self.base.encode(data)

    def get(self, key):
        return self.base.get(self.scoped(key))

    def put_op(self, key, data, expected=None):
        if key.startswith("INC#"):
            data = data | {"project_revision": self.project.revision}
        elif key.startswith("JOB#"):
            data = data | {"project_key": self.project.key}
        return self.base.put_op(self.scoped(key), data, expected)

    def config_check(self):
        return {
            "ConditionCheck": {
                "TableName": self.table_name,
                "Key": self.base.encode({"pk": f"PROJECT#{self.project.key}"}),
                "ConditionExpression": "#v = :v AND active = :active",
                "ExpressionAttributeNames": {"#v": "version"},
                "ExpressionAttributeValues": self.base.encode(
                    {":v": self.project.revision, ":active": True}
                ),
            }
        }

    def recovery_paused(self):
        return self.base.recovery_paused()

    def require_recovery_enabled(self):
        self.base.require_recovery_enabled()

    def transact(self, operations, *, require_enabled=False):
        self.base.transact([*operations, self.config_check()], require_enabled=require_enabled)

    def replace(self, key, data, expected, *, require_enabled=False):
        self.transact([self.put_op(key, data, expected)], require_enabled=require_enabled)

    def enqueue_incident(self, incident, limit, receipt=None):
        operations = [
            {
                "Update": {
                    "TableName": self.table_name,
                    "Key": self.base.encode({"pk": "BUDGET#BUILD"}),
                    "UpdateExpression": "ADD #n :one",
                    "ConditionExpression": "attribute_not_exists(#n) OR #n < :limit",
                    "ExpressionAttributeNames": {"#n": "count"},
                    "ExpressionAttributeValues": self.base.encode({":one": 1, ":limit": limit}),
                }
            },
            self.put_op(f"INC#{incident['id']}", incident),
            self.put_op(
                f"JOB#investigate#{incident['id']}",
                {"kind": "investigate", "incident_id": incident["id"]},
            ),
        ]
        if receipt:
            operations.append(self.put_op(*receipt))
        try:
            self.transact(operations, require_enabled=True)
        except DomainError as error:
            if receipt and self.get(receipt[0]):
                return False
            if error.code != "state_changed":
                raise
            raise DomainError(
                409, "event_or_state_changed", "Investigation allowance or project state changed."
            ) from error
        return True

    def for_owner(self, owner):
        return self.base.for_owner(owner, self.scoped("INC#"))
