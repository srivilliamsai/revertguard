"""Prepared public proof must never promote simulator or missing cloud evidence."""

import json

import pytest
from pydantic import ValidationError
from revertguard.proof import (
    DeployedStressResults,
    StressResult,
    prepare_proof,
    validate_public_text,
)


def test_missing_private_evidence_does_not_claim_cloud_acceptance(tmp_path):
    data = prepare_proof(tmp_path)
    assert data["cloud_recovery"] is None
    assert data["stress_passed"] == 0
    assert len(data["stress_cases"]) == 5
    assert all(case["observed"] is None for case in data["stress_cases"])


def test_public_evidence_rejects_identity_or_credential_fields():
    for value in [
        {"owner": "a person"},
        {"action_hash": "a" * 64},
        {"observed": "private.person@example.com"},
        {"observed": "123456789012"},
        {"observed": "AKIA" + "A" * 16},
    ]:
        with pytest.raises(ValueError):
            validate_public_text(value)


def test_stress_pass_requires_actual_observation_and_unchanged_deployment():
    with pytest.raises(ValidationError):
        StressResult(id="forged_approval", outcome="passed")
    with pytest.raises(ValidationError):
        StressResult(
            id="forged_approval",
            outcome="passed",
            observed="refused",
            layer="request",
            checked_at="2026-11-27T10:00:00Z",
            build_sha256="a" * 64,
            alias_unchanged=False,
        )
    with pytest.raises(ValidationError):
        DeployedStressResults(mode="local", cases=[])


def test_simulator_results_remain_labelled_separately(tmp_path):
    directory = tmp_path / "artifacts"
    directory.mkdir()
    (directory / "local-evaluation.json").write_text(
        json.dumps(
            {
                "mode": "local-deterministic-simulation",
                "passed": 8,
                "total": 8,
            }
        )
    )
    data = prepare_proof(tmp_path)
    assert data["local_evaluation"]["cloud_verified"] is False
    assert data["stress_passed"] == 0
