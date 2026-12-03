"""AWS dashboard adapter: stored facts only, isolated from recovery execution."""

from botocore.exceptions import ClientError

from ..dashboard_sources import DashboardRecords, health_key


class CloudDashboardSource:
    def __init__(self, store, run_limit):
        self.store, self.run_limit = store, run_limit

    def read(self, owner, since, until):
        keys, truncated = self.store.owner_keys(owner, since, until)
        if since == "0000":
            metadata, metadata_truncated = keys, truncated
        else:
            metadata, metadata_truncated = self.store.owner_keys(owner, "0000", until)
        incident_keys = [
            key
            for key in keys
            if key.startswith("INC#") or (key.startswith("PROJECTDATA#") and "#INC#" in key)
        ]
        project_keys = {key for key in metadata if key.startswith("PROJECT#")}
        project_keys.update(
            "PROJECT#" + key.split("#")[1]
            for key in incident_keys
            if key.startswith("PROJECTDATA#")
        )
        rows = self.store.batch_records([*incident_keys, *sorted(project_keys)], owner)
        projects = [row for row in rows if row["_key"].startswith("PROJECT#")]
        project_by_key = {row["_key"].removeprefix("PROJECT#"): row for row in projects}
        incidents = []
        for row in rows:
            key = row["_key"]
            if key.startswith("INC#"):
                incidents.append(row | {"_project_id": "sandbox:checkout-dev"})
            elif key.startswith("PROJECTDATA#") and "#INC#" in key:
                project = project_by_key.get(key.split("#")[1])
                if project:
                    incidents.append(row | {"_project_id": f"project:{project['id']}"})
        project_ids = ["sandbox:checkout-dev", *[f"project:{row['id']}" for row in projects]]
        health = self.store.batch_records([health_key(owner, key) for key in project_ids])
        by_key = {row["_key"]: row.get("snapshot", {}) for row in health}
        counter = self.store.get("BUDGET#BUILD")
        return DashboardRecords(
            incidents=incidents,
            projects=projects,
            truncated=truncated or metadata_truncated,
            used=int(counter.get("count", 0)) if counter else 0,
            limit=self.run_limit,
            health={key: by_key.get(health_key(owner, key), {}) for key in project_ids},
        )

    def history_batch(self, owner, since, until, project_id, anchor, size):
        keys, next_anchor = self.store.owner_index_page(owner, since, until, size, anchor)
        namespaces = {
            key.split("#")[1]
            for _, key in keys
            if key.startswith("PROJECTDATA#") and "#INC#" in key
        }
        projects = {
            row["_key"]: row
            for row in self.store.batch_records(["PROJECT#" + ns for ns in namespaces], owner)
        }
        matches = {}
        for key in keys:
            pk = key[1]
            if pk.startswith("INC#"):
                scope, name = "sandbox:checkout-dev", "Checkout API"
            elif pk.startswith("PROJECTDATA#") and "#INC#" in pk:
                project = projects.get("PROJECT#" + pk.split("#")[1])
                if not project:
                    continue
                scope, name = "project:" + project["id"], project["name"]
            else:
                continue
            if project_id in (None, scope):
                matches[pk] = (key, scope, name)
        records = {row["_key"]: row for row in self.store.batch_records(list(matches), owner)}
        return [
            (key, records[pk] | {"_project_id": scope, "_project_name": name})
            for pk, (key, scope, name) in matches.items()
            if pk in records
        ], next_anchor

    def reserve_refresh(self, owner, project_id, now):
        try:
            self.store.client.update_item(
                TableName=self.store.table_name,
                Key=self.store.encode({"pk": health_key(owner, project_id)}),
                UpdateExpression="SET next_refresh=:next",
                ConditionExpression="attribute_not_exists(next_refresh) OR next_refresh<=:now",
                ExpressionAttributeValues=self.store.encode(
                    {":next": int(now) + 30, ":now": int(now)}
                ),
            )
            return True
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def save_health(self, owner, project_id, snapshot):
        self.store.client.update_item(
            TableName=self.store.table_name,
            Key=self.store.encode({"pk": health_key(owner, project_id)}),
            UpdateExpression="SET #snapshot=:snapshot",
            ExpressionAttributeNames={"#snapshot": "snapshot"},
            ExpressionAttributeValues=self.store.encode({":snapshot": snapshot}),
        )
