import copy
import json

import pytest

from infra.failure_signal_policy import upgrade
from infra.iam_policies import identity_template, policies


def test_existing_stack_upgrade_changes_build_policy_only_and_stays_within_quota():
    original = identity_template("123456789012", policies("123456789012", "abcde", "EABCDE"))
    before = copy.deepcopy(original)
    changed = upgrade(original, "123456789012")
    assert original == before
    assert changed["Parameters"] == before["Parameters"]
    assert changed["Resources"].keys() == before["Resources"].keys()
    for resource in ["RuntimeBoundary", "DeploymentRole", "AgentCoreRuntimeIdentity"]:
        assert changed["Resources"][resource] == before["Resources"][resource]
    document = changed["Resources"]["BuildPolicy"]["Properties"]["PolicyDocument"]
    assert len(json.dumps(document, separators=(",", ":"))) <= 6144
    scoped = next(row for row in document["Statement"] if "cloudformation:*" in row["Action"])
    assert "events:*" in scoped["Action"]
    assert "cloudwatch:*" in scoped["Action"]
    assert "arn:aws:events:us-east-1:123456789012:rule/RevertGuardDev-*" in scoped["Resource"]
    assert "arn:aws:cloudwatch:us-east-1:123456789012:alarm:RevertGuardDev-*" in scoped["Resource"]
    assert upgrade(changed, "123456789012") == changed


def test_upgrade_rejects_unrelated_account_template():
    original = identity_template("123456789012", policies("123456789012", "abcde", "EABCDE"))
    with pytest.raises(ValueError):
        upgrade(original, "999999999999")
