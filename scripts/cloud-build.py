"""Build a Linux ARM64 Lambda package locally. Does not use AWS credentials or APIs."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
build = ROOT / ".cloud-build"
target = build / "backend"
build.mkdir(exist_ok=True)
env = os.environ | {"UV_CACHE_DIR": str(ROOT / ".cache/uv")}
with (build / "requirements.txt").open("w") as output:
    subprocess.run(
        ["uv", "export", "--frozen", "--extra", "cloud", "--no-dev", "--no-emit-project"],
        cwd=ROOT,
        env=env,
        stdout=output,
        check=True,
    )
staging = Path(tempfile.mkdtemp(prefix="backend-", dir=build))
try:
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--target",
            str(staging),
            "--python-platform",
            "aarch64-manylinux2014",
            "--python-version",
            "3.14",
            "--only-binary",
            ":all:",
            "--require-hashes",
            "-r",
            str(build / "requirements.txt"),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    shutil.copytree(
        ROOT / "backend/revertguard",
        staging / "revertguard",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    if target.exists():
        shutil.rmtree(target)
    staging.rename(target)
finally:
    if staging.exists():
        shutil.rmtree(staging)
print("Built Linux ARM64 cloud package. No AWS resources were accessed.")
