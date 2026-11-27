"""Single-table DynamoDB storage with conditional writes and a transactional outbox."""

import json

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from ..models import DomainError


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

    def get(self, key):
        item = self.client.get_item(
            TableName=self.table_name, Key=self.encode({"pk": key}), ConsistentRead=True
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

    def transact(self, operations):
        try:
            self.client.transact_write_items(TransactItems=operations)
        except ClientError as error:
            if error.response["Error"]["Code"] in {
                "TransactionCanceledException",
                "ConditionalCheckFailedException",
            }:
                raise DomainError(
                    409, "state_changed", "State changed. Refresh and try again."
                ) from error
            raise

    def put_new(self, key, data):
        self.transact([self.put_op(key, data)])

    def replace(self, key, data, expected):
        self.transact([self.put_op(key, data, expected)])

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
            self.transact(operations)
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
            "ScanIndexForward": False,
        }
        items = []
        while True:
            page = self.client.query(**args)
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
                result = self.client.batch_get_item(RequestItems=pending)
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

    def owner_records(self, owner, since, until, *, limit=500):
        """Read at most 500 indexed records in ten bounded requests; never scan."""
        args = {
            "TableName": self.table_name,
            "IndexName": "ByOwner",
            "KeyConditionExpression": "#owner=:owner AND #created BETWEEN :since AND :until",
            "ExpressionAttributeNames": {"#owner": "owner", "#created": "created"},
            "ExpressionAttributeValues": self.encode(
                {":owner": owner, ":since": since, ":until": until}
            ),
            "ProjectionExpression": "pk",
            "ScanIndexForward": False,
        }
        keys, more = [], False
        for _ in range(10):
            args["Limit"] = limit - len(keys)
            result = self.client.query(**args)
            keys.extend(self.decode(item)["pk"] for item in result.get("Items", []))
            more = bool(result.get("LastEvaluatedKey"))
            if not more or len(keys) >= limit:
                break
            args["ExclusiveStartKey"] = result["LastEvaluatedKey"]
        return self.batch_records(keys, owner), more

    def release_lock(self, incident_id):
        try:
            self.client.delete_item(
                TableName=self.table_name,
                Key=self.encode({"pk": "LOCK#checkout-dev"}),
                ConditionExpression="incident_id = :incident AND attribute_not_exists(uncertain)",
                ExpressionAttributeValues=self.encode({":incident": incident_id}),
            )
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
