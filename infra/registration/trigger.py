"""Cognito registration triggers. A single conditional update owns all five places."""

import hashlib
import os

import boto3
from botocore.exceptions import ClientError

CAP = 5
FULL = "Registration is full. Existing users can still sign in."


def registration(event, table, directory):
    source = event["triggerSource"]
    if source == "PostConfirmation_ConfirmForgotPassword":
        return event
    attrs = event["request"]["userAttributes"]
    email = attrs["email"]
    # Preserve case: two different names in a case-sensitive pool cannot share a place.
    seat = hashlib.sha256(email.encode()).hexdigest()
    key = {"pk": "SIGNUPS#" + event["userPoolId"]}
    names = {"#seat": seat}
    if source == "PostConfirmation_ConfirmSignUp":
        sub = attrs["sub"]
        table.update_item(
            Key=key,
            UpdateExpression="SET #seat = :confirmed",
            ConditionExpression="#seat = :pending OR #seat = :confirmed",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues={":pending": "pending", ":confirmed": "confirmed#" + sub},
        )
        return event

    if source not in {"PreSignUp_SignUp", "PreSignUp_AdminCreateUser"}:
        raise ValueError("Registration method unavailable.")
    admin = source == "PreSignUp_AdminCreateUser"
    try:
        directory.admin_get_user(UserPoolId=event["userPoolId"], Username=email)
    except directory.exceptions.UserNotFoundException:
        pass
    else:
        # Reject duplicate creation before allocating a place to an existing account.
        raise ValueError("Use Sign in or resume email verification for an existing account.")

    marker = "invited" if admin else "pending"
    try:
        table.update_item(
            Key=key,
            UpdateExpression="SET #seat = :marker ADD #used :one",
            ConditionExpression=(
                "attribute_not_exists(#seat) AND (attribute_not_exists(#used) OR #used < :cap)"
            ),
            ExpressionAttributeNames=names | {"#used": "used"},
            ExpressionAttributeValues={":marker": marker, ":one": 1, ":cap": CAP},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        row = table.get_item(Key=key, ConsistentRead=True).get("Item", {})
        if not admin and row.get(seat) == "pending":
            return event
        raise ValueError(FULL) from None
    return event


def handler(event, context):
    table = boto3.resource("dynamodb").Table(os.environ["REGISTRATION_TABLE"])
    return registration(event, table, boto3.client("cognito-idp"))
