"""Prepare sanitized static evidence locally. No AWS access or publication."""

import json
import shutil
from pathlib import Path

from revertguard.proof import prepare_proof, validate_public_text

root = Path(__file__).resolve().parents[1]
data = prepare_proof(root)
# Publication metadata does not alter the recorded test observations or their build IDs.
data["source_repository"] = "https://github.com/srivilliamsai/revertguard"
data["publication_status"] = "Source and demo available; entry awaiting entrant confirmation"
for requirement in data["requirements"]:
    if requirement["title"] == "Repository or demo and submission":
        requirement.update(
            status="Source and demo available; entry pending",
            detail=(
                "MIT source and the static evidence view are available. Eligibility, originality "
                "and final Builder Center submission remain entrant confirmations."
            ),
        )
validate_public_text(data)
encoded = json.dumps(data, indent=2) + "\n"
destination = root / "public/evidence"
destination.mkdir(parents=True, exist_ok=True)
(destination / "manifest.json").write_text(encoded)
(root / "web/evidence.generated.json").write_text(encoded)
image = root / "artifacts/screenshots/live-recovery.jpg"
if data["cloud_recovery"] and image.exists():
    shutil.copyfile(image, destination / "recovery-cloud-20261126.jpg")
shutil.copyfile(root / "docs/reference-audit.json", destination / "reference-audit.json")
print("Prepared allowlisted recorded evidence. Publication and fresh cloud tests remain separate.")
