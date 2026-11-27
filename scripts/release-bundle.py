"""Prepare an explicit public source allowlist for review; never publish or commit."""

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / ".cloud-build/public-source-review"
ROOT_FILES = {
    ".env.example",
    ".gitignore",
    ".prettierignore",
    ".prettierrc.json",
    "AGENTS.md",
    "DESIGN.md",
    "LICENSE",
    "README.md",
    "cdk.json",
    "index.html",
    "package-lock.json",
    "package.json",
    "playwright.config.ts",
    "playwright.preview.config.ts",
    "pyproject.toml",
    "theme.css",
    "tokens.json",
    "tsconfig.json",
    "uv.lock",
    "variables.css",
    "vite.config.ts",
}
DIRECTORIES = {
    "web",
    "backend",
    "infra",
    "scripts",
    "docs",
    "public",
    "e2e",
    "artifacts",
    ".github",
}
markers = [str(ROOT).encode(), Path.home().as_posix().encode()]
private = ROOT / ".cloud-build/implementation-20261126/live-acceptance.json"
if private.exists():
    account = json.loads(private.read_text()).get("account")
    if account:
        markers.append(str(account).encode())
files = [ROOT / name for name in sorted(ROOT_FILES)]
for directory in sorted(DIRECTORIES):
    files.extend(path for path in sorted((ROOT / directory).rglob("*")) if path.is_file())
manifest = []
for source in files:
    relative = source.relative_to(ROOT)
    if any(
        part in {"__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
        for part in relative.parts
    ):
        continue
    if (
        source.suffix in {".pyc", ".pyo", ".tsbuildinfo"}
        or source.name == ".DS_Store"
        or str(relative) == "infra/outputs.json"
    ):
        continue
    if relative.parts[:2] == ("artifacts", "screenshots") and source.name not in {
        "live-recovery.jpg",
        "dashboard-desktop.png",
        "dashboard-mobile.png",
        "preview-workspace.png",
    }:
        continue
    content = source.read_bytes()
    if any(marker in content for marker in markers):
        raise ValueError(f"Personal deployment information needs review: {relative}")
    manifest.append(
        {
            "path": relative.as_posix(),
            "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content),
        }
    )
if DESTINATION.exists():
    shutil.rmtree(DESTINATION)
DESTINATION.mkdir(parents=True)
for row in manifest:
    target = DESTINATION / row["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / row["path"], target)
report = {"status": "PREPARED_FOR_REVIEW_NOT_PUBLISHED", "files": manifest}
(ROOT / ".cloud-build/public-source-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
print(f"Prepared {len(manifest)} allowlisted files for review. No GitHub or AWS changes.")
