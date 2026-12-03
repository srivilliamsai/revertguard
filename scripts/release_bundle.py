"""Package and check the exact frontend files and ARM64 Lambda ZIP used in CI."""

import argparse
import hashlib
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

MAX_MEMBERS = 20_000
MAX_BYTES = 250 * 1024 * 1024
BACKEND = ".cloud-build/backend.zip"
MANIFEST = "manifest.json"
REVISION = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
VITE_ASSET = re.compile(r"assets/[A-Za-z0-9_.-]+-[A-Za-z0-9_-]{8}\.[A-Za-z0-9]+")
IMPORT_CHECK = """
import sys
sys.path.insert(0, sys.argv[1])
from awscrt import io
from pydantic_core import SchemaValidator
from revertguard.cloud.handlers import api_handler, dispatcher_handler, executor_handler
assert all(callable(item) for item in (SchemaValidator, io.EventLoopGroup, api_handler,
                                       dispatcher_handler, executor_handler))
"""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha256_file(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def revision_and_run(revision, run_id):
    if not isinstance(revision, str) or not REVISION.fullmatch(revision):
        raise ValueError("Expected a full Git commit SHA")
    if type(run_id) is not int or run_id < 1:
        raise ValueError("Expected a numeric GitHub Actions run ID")


def ordinary_path(name):
    return all(
        re.fullmatch(r"[A-Za-z0-9_.+-]+", p) and p not in {".", ".."} for p in name.split("/")
    )


def files(directory):
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or (not path.is_dir() and not path.is_file()):
            raise ValueError("Build outputs must contain only ordinary directories and files")
        if path.is_file():
            yield path.relative_to(directory).as_posix(), path


def archive_file(archive, name, path):
    if not ordinary_path(name):
        raise ValueError("Build output contains an unsupported archive path")
    info = ZipInfo(name)
    info.create_system = 3
    info.compress_type = ZIP_DEFLATED
    info.external_attr = (stat.S_IFREG | (0o755 if path.stat().st_mode & 0o111 else 0o644)) << 16
    with path.open("rb") as source, archive.open(info, "w") as target:
        shutil.copyfileobj(source, target)


def build(root, output, revision, run_id):
    revision_and_run(revision, run_id)
    dist, lambda_tree = root / "dist", root / ".cloud-build/backend"
    if not (dist / "index.html").is_file() or not (lambda_tree / "revertguard").is_dir():
        raise ValueError("Run the frontend and ARM64 cloud package builds before bundling")
    marker = dist / "release.json"
    if marker.is_symlink():
        raise ValueError("The frontend release marker must be an ordinary file")
    marker.write_bytes(canonical({"revision": revision}) + b"\n")
    backend = root / BACKEND
    with backend.open("xb") as target, ZipFile(target, "w") as archive:
        for name, path in files(lambda_tree):
            archive_file(archive, name, path)
    payload = [(f"dist/{name}", path) for name, path in files(dist)] + [(BACKEND, backend)]
    expected = {name: sha256_file(path) for name, path in payload}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as target, ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(
            MANIFEST,
            canonical(
                {
                    "schema": 1,
                    "revision": revision,
                    "run_id": run_id,
                    "files": expected,
                }
            ),
        )
        for name, path in payload:
            archive_file(archive, name, path)
    inspect(output, revision, run_id)


def safe_members(archive):
    entries = archive.infolist()
    if len(entries) > MAX_MEMBERS or sum(entry.file_size for entry in entries) > MAX_BYTES:
        raise ValueError("Release bundle exceeds the supported size")
    members = {}
    for info in entries:
        name = info.filename
        unix_type = stat.S_IFMT(info.external_attr >> 16) if info.create_system == 3 else 0
        if (
            info.orig_filename != name
            or not ordinary_path(name)
            or name in members
            or info.is_dir()
            or unix_type not in {0, stat.S_IFREG}
            or (name not in {MANIFEST, BACKEND} and not name.startswith("dist/"))
        ):
            raise ValueError("Release bundle has an unsafe or duplicate member")
        members[name] = info
    if not {MANIFEST, BACKEND, "dist/index.html", "dist/release.json"}.issubset(members):
        raise ValueError("Release bundle is missing required files")
    if members[MANIFEST].file_size > 4 * 1024 * 1024:
        raise ValueError("Release manifest exceeds the supported size")
    return members


def inspect(bundle, revision, run_id, destination=None, *, frontend_only=False):
    revision_and_run(revision, run_id)
    with ZipFile(bundle) as archive:
        members = safe_members(archive)
        manifest = json.loads(archive.read(MANIFEST))
        if (
            manifest.get("schema") != 1
            or manifest.get("revision") != revision
            or manifest.get("run_id") != run_id
            or not isinstance(manifest.get("files"), dict)
            or set(manifest["files"]) != set(members) - {MANIFEST}
        ):
            raise ValueError("Release manifest does not match the requested commit and CI run")
        marker = members["dist/release.json"]
        if marker.file_size > 128 or json.loads(archive.read(marker)) != {"revision": revision}:
            raise ValueError("The frontend release marker does not match the manifest")
        for name, expected in manifest["files"].items():
            with archive.open(members[name]) as item:
                if hashlib.file_digest(item, "sha256").hexdigest() != expected:
                    raise ValueError(f"Release file failed its digest check: {name}")

        targets = [name for name in manifest["files"] if not frontend_only or name != BACKEND]
        if destination is not None:
            checked_root = destination.resolve()
            for name in targets:
                path = checked_root / name
                if not path.resolve().is_relative_to(checked_root) or path.exists():
                    raise ValueError(
                        "Extraction would overwrite an existing file or leave its root"
                    )
            for name in targets:
                path = checked_root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(members[name]) as source, path.open("xb") as target:
                    shutil.copyfileobj(source, target)
    return manifest


def smoke_backend(bundle, revision, run_id):
    # The ARM64 runner checks the native dependencies in the actual ZIP in isolation.
    with tempfile.TemporaryDirectory(prefix="revertguard-zip-smoke-") as scratch:
        root = Path(scratch)
        inspect(bundle, revision, run_id, root / "bundle")
        target = root / "lambda"
        target.mkdir()
        with ZipFile(root / "bundle" / BACKEND) as package:
            entries = package.infolist()
            if len(entries) > MAX_MEMBERS or sum(entry.file_size for entry in entries) > MAX_BYTES:
                raise ValueError("Lambda package exceeds the supported size")
            for entry in entries:
                if (
                    not ordinary_path(entry.filename)
                    or entry.orig_filename != entry.filename
                    or stat.S_IFMT(entry.external_attr >> 16) != stat.S_IFREG
                ):
                    raise ValueError("Lambda package contains an unsafe file")
                path = target / entry.filename
                path.parent.mkdir(parents=True, exist_ok=True)
                with package.open(entry) as source, path.open("xb") as output:
                    shutil.copyfileobj(source, output)
        subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", IMPORT_CHECK, str(target)],
            cwd=root,
            check=True,
        )
    print("Packaged Lambda entry points and native dependencies imported successfully.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("operation", choices=("build", "unpack-frontend", "smoke-backend"))
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    args = parser.parse_args()
    if args.operation == "build":
        build(Path.cwd(), args.bundle, args.revision, args.run_id)
    elif args.operation == "smoke-backend":
        smoke_backend(args.bundle, args.revision, args.run_id)
    else:
        inspect(args.bundle, args.revision, args.run_id, Path.cwd(), frontend_only=True)


if __name__ == "__main__":
    main()
