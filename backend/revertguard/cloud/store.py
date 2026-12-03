"""Single-table DynamoDB storage with conditional writes and a transactional outbox."""

import json
from contextlib import contextmanager
from contextvars import ContextVar

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from ..models import DomainError

RECOVERY_CONTROL_KEY = "CONTROL#RECOVERY"
RECOVERY_PAUSED_MESSAGE = "The owner has paused new investigations and rollback execution."
_read_capacity = ContextVar("revertguard_read_capacity", default=None)


@contextmanager
def observe_dynamo_reads():
    """Read capacity is scoped to one operation, including its nested stores."""
    measures = []
    token = _read_capacity.set(measures)
    try:
        yield measures
    finally:
        _read_capacity.reset(token)


def recovery_paused_error():
    return DomainError(503, "recovery_paused", RECOVERY_PAUSED_MESSAGE)


class DynamoStore:
    def __init__(self, table_name, client, *, metadata_key="version"):
        self.table_name = table_name
        self.client = client
        self.serializer = TypeSerializer()
        self.deserializer = TypeDeserializer()
        self.metadata_key = metadata_key

    def encode(self, data):
        return {key: self.serializer.serialize(value) for key, value in data.items()}

    def decode(self, data):
        return {key: self.deserializer.deserialize(value) for key, value in data.items()}

    def read_request(self, action, **kwargs):
        measures = _read_capacity.get()
        if measures is None:
            return action(**kwargs)
        result = action(**kwargs, ReturnConsumedCapacity="TOTAL")
        consumed = result.get("ConsumedCapacity")
        if isinstance(consumed, dict):
            consumed = [consumed]
        measures.append(
            sum(float(entry["CapacityUnits"]) for entry in consumed) if consumed else None
        )
        return result

    def get(self, key):
        item = self.read_request(
            self.client.get_item,
            TableName=self.table_name,
            Key=self.encode({"pk": key}),
            ConsistentRead=True,
        ).get("Item")
        if not item:
            return None
        row = self.decode(item)
        if "record" not in row:
            return row
        return json.loads(row["record"]) | {self.metadata_key: int(row["version"])}

    def put_op(self, key, data, expected=None):
        document = {k: v for k, v in data.items() if k != self.metadata_key}
        row = {
            "pk": key,
            "record": json.dumps(document),
            "version": 1 if expected is None else expected + 1,
        }
        if data.get("owner") and data.get("created_at"):
            row.update(owner=data["owner"], created=data["created_at"])
        operation = {"TableName": self.table_name, "Item": self.encode(row)}
        if expected is None:
            operation["ConditionExpression"] = "attribute_not_exists(pk)"
        else:
            operation.update(
                ConditionExpression="#v = :v",
                ExpressionAttributeNames={"#v": "version"},
                ExpressionAttributeValues=self.encode({":v": expected}),
            )
        return {"Put": operation}

    def recovery_paused(self):
        control = self.get(RECOVERY_CONTROL_KEY)
        return control is not None and control.get("paused") is not False

    def require_recovery_enabled(self):
        if self.recovery_paused():
            raise recovery_paused_error()

    def transact(self, operations, *, require_enabled=False):
        if require_enabled:
            operations = [
                *operations,
                {
                    "ConditionCheck": {
                        "TableName": self.table_name,
                        "Key": self.encode({"pk": RECOVERY_CONTROL_KEY}),
                        "ConditionExpression": "attribute_not_exists(pk) OR #paused = :false",
                        "ExpressionAttributeNames": {"#paused": "paused"},
                        "ExpressionAttributeValues": self.encode({":false": False}),
                    }
                },
            ]
        try:
            self.client.transact_write_items(TransactItems=operations)
        except ClientError as error:
            code = error.response["Error"]["Code"]
            reasons = error.response.get("CancellationReasons", [])
            if require_enabled and len(reasons) == len(operations):
                if reasons[-1].get("Code") == "ConditionalCheckFailed":
                    raise recovery_paused_error() from error
            if code in {
                "TransactionCanceledException",
                "ConditionalCheckFailedException",
            }:
                if require_enabled and self.recovery_paused():
                    raise recovery_paused_error() from error
                if any(
                    reason.get("Code")
                    in {
                        "TransactionConflict",
                        "ProvisionedThroughputExceeded",
                        "ThrottlingError",
                    }
                    for reason in reasons
                ):
                    raise DomainError(
                        503, "workflow_busy", "Recovery state is busy. Try the request again."
                    ) from error
                raise DomainError(
                    409, "state_changed", "State changed. Refresh and try again."
                ) from error
            raise

    def put_new(self, key, data):
        self.transact([self.put_op(key, data)])

    def replace(self, key, data, expected, *, require_enabled=False):
        self.transact([self.put_op(key, data, expected)], require_enabled=require_enabled)

    def enqueue_incident(self, incident, limit, receipt=None):
        counter = {
            "Update": {
                "TableName": self.table_name,
                "Key": self.encode({"pk": "BUDGET#BUILD"}),
                "UpdateExpression": "ADD #count :one",
                "ConditionExpression": "attribute_not_exists(#count) OR #count < :limit",
                "ExpressionAttributeNames": {"#count": "count"},
                "ExpressionAttributeValues": self.encode({":one": 1, ":limit": limit}),
            }
        }
        job = {"kind": "investigate", "incident_id": incident["id"]}
        try:
            operations = [
                counter,
                self.put_op(f"INC#{incident['id']}", incident),
                self.put_op(f"JOB#investigate#{incident['id']}", job),
            ]
            if receipt:
                operations.append(self.put_op(*receipt))
            self.transact(operations, require_enabled=True)
        except DomainError as error:
            if receipt and self.get(receipt[0]):
                return False
            if error.code == "state_changed":
                raise DomainError(
                    429, "run_limit", "The cloud investigation allowance is reached."
                ) from error
            raise
        return True

    def for_owner(self, owner, prefix="INC#"):
        # The index supplies IDs only. Strong reads below enforce current ownership/state.
        args = {
            "TableName": self.table_name,
            "IndexName": "ByOwner",
            "KeyConditionExpression": "#owner = :owner",
            "ExpressionAttributeNames": {"#owner": "owner"},
            "ExpressionAttributeValues": self.encode({":owner": owner}),
            "ProjectionExpression": "pk",
            "Select": "SPECIFIC_ATTRIBUTES",
            "ScanIndexForward": False,
        }
        items = []
        while True:
            page = self.read_request(self.client.query, **args)
            for row in page.get("Items", []):
                key = self.decode(row)["pk"]
                if not key.startswith(prefix):
                    continue
                current = self.get(key)
                if current and current.get("owner") == owner:
                    items.append(current)
            if "LastEvaluatedKey" not in page:
                return items
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def batch_records(self, keys, owner=None):
        """Bounded strong reads, with ownership rechecked after the eventual index."""
        records = []
        for start in range(0, len(keys), 25):
            pending = {
                self.table_name: {
                    "Keys": [self.encode({"pk": key}) for key in keys[start : start + 25]],
                    "ConsistentRead": True,
                }
            }
            for _ in range(3):
                result = self.read_request(self.client.batch_get_item, RequestItems=pending)
                for item in result.get("Responses", {}).get(self.table_name, []):
                    row = self.decode(item)
                    record = json.loads(row["record"]) if "record" in row else row
                    if owner is None or record.get("owner") == owner:
                        records.append(record | {"_key": row["pk"]})
                pending = result.get("UnprocessedKeys", {})
                if not pending:
                    break
            if pending:
                raise DomainError(503, "dashboard_busy", "Stored history is busy. Try again.")
        return records

    def owner_index_page(self, owner, since, until, limit, anchor=None):
        args = {
            "TableName": self.table_name,
            "IndexName": "ByOwner",
            "KeyConditionExpression": "#owner=:owner AND #created BETWEEN :since AND :until",
            "ExpressionAttributeNames": {"#owner": "owner", "#created": "created"},
            "ExpressionAttributeValues": self.encode(
                {":owner": owner, ":since": since, ":until": until}
            ),
            "ProjectionExpression": "pk, #created",
            "Select": "SPECIFIC_ATTRIBUTES",
            "ScanIndexForward": False,
            "Limit": limit,
        }
        if anchor:
            args["ExclusiveStartKey"] = self.encode(
                {"owner": owner, "created": anchor[0], "pk": anchor[1]}
            )
        result = self.read_request(self.client.query, **args)
        keys = [(item["created"]["S"], item["pk"]["S"]) for item in result["Items"]]
        end = result.get("LastEvaluatedKey")
        return keys, (end["created"]["S"], end["pk"]["S"]) if end else None

    def owner_keys(self, owner, since, until, *, limit=500):
        """Use a bounded index read for aggregate reporting."""
        keys, anchor = [], None
        for _ in range(10):
            rows, anchor = self.owner_index_page(owner, since, until, limit - len(keys), anchor)
            keys.extend(key for _, key in rows)
            if not anchor or len(keys) >= limit:
                break
        return keys, bool(anchor)

    def owner_records(self, owner, since, until, *, limit=500):
        keys, truncated = self.owner_keys(owner, since, until, limit=limit)
        return self.batch_records(keys, owner), truncated
