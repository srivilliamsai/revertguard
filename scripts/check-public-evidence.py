"""Validate the static package without AWS credentials or private artifacts."""

import json
from pathlib import Path

from revertguard.proof import DeployedStressResults, StressResult, validate_public_text

root = Path(__file__).resolve().parents[1]
data = validate_public_text(json.loads((root / "public/evidence/manifest.json").read_text()))
assert data == json.loads((root / "web/evidence.generated.json").read_text())
cases = DeployedStressResults(
    mode="deployed-system",
    cases=[
        StressResult.model_validate(
            {key: value for key, value in case.items() if key in StressResult.model_fields}
        )
        for case in data["stress_cases"]
    ],
)
assert data["stress_passed"] == sum(case.outcome == "passed" for case in cases.cases)
if data["local_evaluation"]:
    assert data["local_evaluation"]["mode"] == "local-deterministic-simulation"
    assert data["local_evaluation"]["cloud_verified"] is False
if data["cloud_recovery"]:
    assert (root / "public" / data["cloud_recovery"]["screenshot"].lstrip("/")).is_file()
references = json.loads((root / "docs/reference-audit.json").read_text())
assert len(references["repositories"]) == 15
assert references == json.loads((root / "public/evidence/reference-audit.json").read_text())
print("Static evidence validated: scope labels, observations, redaction and assets.")
