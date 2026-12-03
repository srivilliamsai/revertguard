"""Exercise release provenance and rollback guards without AWS or GitHub sessions."""

import importlib
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
REVISION = "a" * 40
RUN = 321


@pytest.fixture
def releases(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return importlib.import_module("release_deployment")


@pytest.fixture
def bundle(releases, tmp_path):
    bundler = importlib.import_module("release_bundle")
    sources = tmp_path / "source"
    dist = sources / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<html>built frontend</html>")
    (dist / "assets").mkdir()
    (dist / "assets/app-12345678.js").write_text("console.info('reviewed')")
    backend = sources / ".cloud-build/backend/revertguard"
    backend.mkdir(parents=True)
    (backend / "api.py").write_text("print('cloud module')")
    path = tmp_path / "release.zip"
    bundler.build(sources, path, REVISION, RUN)
    return path


def test_bundle_extracts_exact_asset_bytes_without_overwriting(releases, bundle, tmp_path):
    target = tmp_path / "work"
    manifest = releases.inspect(bundle, REVISION, RUN, target)
    assert manifest["files"][releases.BACKEND] == releases.sha256_file(target / releases.BACKEND)
    assert (target / "dist/assets/app-12345678.js").read_text() == "console.info('reviewed')"
    assert releases.read_json(target / "dist/release.json") == {"revision": REVISION}
    with pytest.raises(ValueError, match="overwrite"):
        releases.inspect(bundle, REVISION, RUN, target)


@pytest.mark.parametrize(("revision", "run_id"), [("b" * 40, RUN), (REVISION, RUN + 1)])
def test_bundle_must_bind_the_approved_source_and_run(releases, bundle, revision, run_id):
    with pytest.raises(ValueError, match="commit and CI run"):
        releases.inspect(bundle, revision, run_id)


def test_bundle_refuses_an_unlisted_file_before_extraction(releases, bundle, tmp_path):
    with ZipFile(bundle, "a") as archive:
        archive.writestr("foreign-manifest.json", "{}")
    destination = tmp_path / "extract"
    with pytest.raises(ValueError, match="unsafe or duplicate"):
        releases.inspect(bundle, REVISION, RUN, destination)
    assert not destination.exists()


def test_backend_smoke_uses_only_the_extracted_lambda_package(releases, bundle, monkeypatch):
    bundler = importlib.import_module("release_bundle")

    def import_check(command, **kwargs):
        assert command[1:5] == ["-I", "-S", "-B", "-c"]
        assert "from pydantic_core import SchemaValidator" in command[-2]
        package = Path(command[-1])
        assert package.parent == kwargs["cwd"]
        assert (package / "revertguard/api.py").read_text() == "print('cloud module')"

    smoke = Mock(side_effect=import_check)
    monkeypatch.setattr(bundler.subprocess, "run", smoke)
    bundler.smoke_backend(bundle, REVISION, RUN)
    smoke.assert_called_once()


@pytest.fixture
def github(releases, monkeypatch):
    run = {
        "id": RUN,
        "path": releases.WORKFLOW,
        "head_sha": REVISION,
        "head_branch": "main",
        "head_repository": {"full_name": releases.REPO},
        "event": "push",
        "status": "completed",
        "conclusion": "success",
    }
    scan_id = RUN + 100
    scan = {**run, "id": scan_id, "path": ".github/workflows/codeql.yml"}
    jobs = {
        "total_count": 3,
        "jobs": [
            {"name": name, "conclusion": "success"}
            for name in ("local", "Release dependency gate", "Verified release artifact")
        ],
    }
    analysis = {
        "total_count": 3,
        "jobs": [
            {"name": f"Analyze ({lang})", "conclusion": "success"}
            for lang in ("actions", "javascript-typescript", "python")
        ],
    }
    api = f"repos/{releases.REPO}/actions"
    responses = {
        f"{api}/runs/{RUN}": run,
        f"{api}/runs/{RUN}/jobs?filter=latest&per_page=100": jobs,
        f"{api}/runs/{scan_id}/jobs?filter=latest&per_page=100": analysis,
        f"{api}/workflows/codeql.yml/runs?head_sha={REVISION}&event=push&per_page=100": {
            "workflow_runs": [scan],
        },
    }
    called = Mock()
    monkeypatch.setattr(releases, "gh_json", responses.__getitem__)
    monkeypatch.setattr(releases.subprocess, "run", called)
    return SimpleNamespace(run=run, scan=scan, jobs=jobs, analysis=analysis, attestation=called)


def test_github_requires_signed_exact_artifact_after_checks(releases, bundle, github):
    manifest = releases.verify_github(bundle, REVISION, "refs/heads/main", RUN)
    assert manifest["revision"] == REVISION
    command = github.attestation.call_args.args[0]
    assert command[:4] == ["gh", "attestation", "verify", str(bundle)]
    assert command[command.index("--signer-workflow") + 1] == f"{releases.REPO}/{releases.WORKFLOW}"
    assert command[command.index("--source-digest") + 1] == REVISION
    assert command[command.index("--signer-digest") + 1] == REVISION
    assert "--deny-self-hosted-runners" in command


@pytest.mark.parametrize("bad", ["run", "job", "scan", "language"])
def test_github_rejects_untrusted_or_failed_ci_before_attestation(releases, bundle, github, bad):
    if bad == "run":
        github.run["event"] = "pull_request"
    elif bad == "job":
        github.jobs["jobs"][0]["conclusion"] = "failure"
    elif bad == "scan":
        github.scan["head_sha"] = "b" * 40
    else:
        github.analysis["jobs"][0]["conclusion"] = "skipped"
    with pytest.raises(ValueError, match="successful|Required check"):
        releases.verify_github(bundle, REVISION, "refs/heads/main", RUN)
    github.attestation.assert_not_called()


def change_set(releases, action, kind, *, replacement=None, old_policy=None):
    cloud = Mock()
    old = {"Resources": {"Thing": {"Type": kind, "DeletionPolicy": old_policy}}}
    candidate = {"Resources": {"Other": {"Type": kind}}}
    plan = {
        "StackId": "reviewed-dev-stack",
        "StackName": releases.STACK,
        "ChangeSetName": "reviewed",
        "ChangeSetId": "reviewed-id",
        "Status": "CREATE_COMPLETE",
        "ExecutionStatus": "AVAILABLE",
        "Parameters": [{"ParameterKey": "ArtifactRevision", "ParameterValue": REVISION}],
        "Changes": [
            {
                "ResourceChange": {
                    "Action": action,
                    "LogicalResourceId": "Thing",
                    "ResourceType": kind,
                    "Replacement": replacement,
                }
            }
        ],
    }
    cloud.get_paginator.return_value.paginate.return_value = [plan]
    cloud.get_template.side_effect = [{"TemplateBody": old}, {"TemplateBody": candidate}]
    return cloud, candidate


@pytest.mark.parametrize(
    ("action", "kind", "replacement"),
    [
        ("Remove", "AWS::DynamoDB::Table", None),
        ("Modify", "AWS::Cognito::UserPool", "Conditional"),
        ("Modify", "AWS::KMS::Key", "True"),
        ("Remove", "AWS::Lambda::Version", None),
    ],
)
def test_destructive_change_sets_are_rejected(releases, action, kind, replacement):
    cloud, candidate = change_set(releases, action, kind, replacement=replacement)
    with pytest.raises(ValueError, match="remove or replace Thing"):
        releases.review_changeset(
            cloud,
            "reviewed",
            {"stack_id": "reviewed-dev-stack"},
            "reviewed",
            releases.digest(candidate),
            REVISION,
        )


def test_only_retained_immutable_version_can_leave_the_stack(releases):
    cloud, candidate = change_set(releases, "Remove", "AWS::Lambda::Version", old_policy="Retain")
    result = releases.review_changeset(
        cloud,
        "reviewed",
        {"stack_id": "reviewed-dev-stack"},
        "reviewed",
        releases.digest(candidate),
        REVISION,
    )
    assert result["changes"][0]["retains_old_revision"]


def test_submitted_template_must_match_reviewed_synthesis(releases):
    cloud, _ = change_set(releases, "Modify", "AWS::Lambda::Function", replacement="False")
    with pytest.raises(ValueError, match="reviewed synthesized template"):
        releases.review_changeset(
            cloud, "reviewed", {"stack_id": "reviewed-dev-stack"}, "reviewed", "0" * 64, REVISION
        )


def test_cdk_nested_review_flag_does_not_allow_nested_resources(releases):
    for nested_stack in (False, True):
        cloud, candidate = change_set(
            releases, "Modify", "AWS::Lambda::Function", replacement="False"
        )
        page = cloud.get_paginator.return_value.paginate.return_value[0]
        page["IncludeNestedStacks"] = True
        if nested_stack:
            candidate["Resources"]["Nested"] = {"Type": "AWS::CloudFormation::Stack"}
        args = (
            cloud,
            "reviewed",
            {"stack_id": "reviewed-dev-stack"},
            "reviewed",
            releases.digest(candidate),
            REVISION,
        )
        if nested_stack:
            with pytest.raises(ValueError, match="nested stacks"):
                releases.review_changeset(*args)
        else:
            assert releases.review_changeset(*args)["changes"][0]["replacement"] == "False"


@pytest.mark.parametrize("unsafe", [None, "permission", "upstream_replacement", "pruning"])
def test_only_known_non_destructive_conditional_changes_are_reviewable(releases, unsafe):
    cloud, _ = change_set(releases, "Modify", "AWS::Lambda::Permission", replacement="Conditional")
    permission = {
        "Type": "AWS::Lambda::Permission",
        "Properties": {
            "FunctionName": {"Fn::GetAtt": ["Lambda", "Arn"]},
            "Principal": "apigateway.amazonaws.com",
        },
    }
    web_id = "WebAssetsCustomResourceFixture"
    web = {
        "Type": "Custom::CDKBucketDeployment",
        "Properties": {
            "DestinationBucketName": {"Ref": "Site"},
            "Prune": False,
            "Exclude": ["config.json"],
            "SourceObjectKeys": ["before.zip"],
        },
    }
    old = {"Resources": {"Thing": permission, web_id: web}}
    new = deepcopy(old)
    new["Resources"][web_id]["Properties"]["SourceObjectKeys"] = ["after.zip"]
    if unsafe == "permission":
        new["Resources"]["Thing"]["Properties"]["Principal"] = "events.amazonaws.com"
    if unsafe == "pruning":
        new["Resources"][web_id]["Properties"]["Prune"] = True
    cloud.get_template.side_effect = [{"TemplateBody": old}, {"TemplateBody": new}]
    page = cloud.get_paginator.return_value.paginate.return_value[0]
    page["Changes"][0]["ResourceChange"]["Details"] = [
        {
            "Target": {"Name": "FunctionName"},
            "ChangeSource": "ResourceAttribute",
            "Evaluation": "Dynamic",
            "CausingEntity": "Lambda.Arn",
        }
    ]
    page["Changes"] += [
        {
            "ResourceChange": {
                "Action": "Modify",
                "ResourceType": "AWS::Lambda::Function",
                "LogicalResourceId": "Lambda",
                "Replacement": "True" if unsafe == "upstream_replacement" else "False",
            }
        },
        {
            "ResourceChange": {
                "Action": "Modify",
                "ResourceType": "Custom::CDKBucketDeployment",
                "LogicalResourceId": web_id,
                "Replacement": "Conditional",
                "Details": [
                    {"Target": {"Name": "SourceObjectKeys"}, "ChangeSource": "DirectModification"}
                ],
            }
        },
    ]
    args = (
        cloud,
        "reviewed",
        {"stack_id": "reviewed-dev-stack"},
        "reviewed",
        releases.digest(new),
        REVISION,
    )
    if unsafe:
        with pytest.raises(ValueError, match="remove or replace"):
            releases.review_changeset(*args)
    else:
        result = releases.review_changeset(*args)
        assert sum(bool(row["conditional_review"]) for row in result["changes"]) == 2


def test_in_place_state_change_cannot_drop_retention(releases):
    cloud, _ = change_set(
        releases, "Modify", "AWS::DynamoDB::Table", replacement="False", old_policy="Retain"
    )
    proposed = {"Resources": {"Thing": {"Type": "AWS::DynamoDB::Table"}}}
    old = {
        "Resources": {
            "Thing": {"Type": "AWS::DynamoDB::Table", "DeletionPolicy": "Retain"},
        }
    }
    cloud.get_template.side_effect = [{"TemplateBody": old}, {"TemplateBody": proposed}]
    with pytest.raises(ValueError, match="preserve retention for Thing"):
        releases.review_changeset(
            cloud,
            "reviewed",
            {"stack_id": "reviewed-dev-stack"},
            "reviewed",
            releases.digest(proposed),
            REVISION,
        )


def test_prepare_keeps_the_original_assembly_free_of_publication_cache(
    releases, tmp_path, monkeypatch
):
    stage = tmp_path / "release"
    assembly = stage / "assembly"
    assembly.mkdir(parents=True)
    (assembly / "manifest.json").write_bytes(b"attested staging metadata")
    original_digest = releases.assembly_digest(stage)
    staged = {"account": "123456789012", "revision": REVISION, "template_sha256": "f" * 64}
    args = SimpleNamespace(profile="revertguard-deploy", approve_synth=releases.digest(staged))
    monkeypatch.setattr(releases, "checked_stage", lambda *_args: (stage, staged, {}))
    monkeypatch.setattr(releases, "deployment_session", lambda *_args: Mock())
    monkeypatch.setattr(
        releases,
        "checked_stack",
        lambda *_args: {
            "StackId": "reviewed-dev-stack",
            "StackStatus": "UPDATE_COMPLETE",
            "CreationTime": datetime(2026, 1, 1, tzinfo=UTC),
        },
    )
    monkeypatch.setattr(releases, "review_changeset", lambda *_args: {"change_set_id": "queued"})

    def publish(command, **_kwargs):
        active = Path(command[command.index("--app") + 1])
        assert active != assembly
        assert (active / "manifest.json").read_bytes() == (assembly / "manifest.json").read_bytes()
        (active / ".cache").mkdir()
        (active / ".cache/aws-upload.zip").write_bytes(b"CDK upload cache")

    monkeypatch.setattr(releases.subprocess, "run", publish)
    releases.prepare(tmp_path, args, Mock())
    assert releases.assembly_digest(stage) == original_digest
    assert (stage / "change-set.json").is_file()


def test_stale_or_changed_approval_is_rejected_before_aws(releases, monkeypatch, tmp_path):
    monkeypatch.setattr(releases, "checked_stage", lambda *args: (tmp_path, {}, {}))
    monkeypatch.setattr(releases, "deployment_plan", lambda *args: {"change_set_id": "approved"})
    session = Mock()
    monkeypatch.setattr(releases, "deployment_session", session)
    with pytest.raises(ValueError, match="approved digest"):
        releases.execute(tmp_path, SimpleNamespace(approve_plan="0" * 64), Mock())
    session.assert_not_called()


def test_website_hash_and_auth_verify_the_same_deployed_release(releases, bundle, monkeypatch):
    manifest = releases.inspect(bundle, REVISION, RUN)
    with ZipFile(bundle) as archive:
        replies = {
            "/" + name.removeprefix("dist/"): archive.read(name)
            for name in manifest["files"]
            if name.startswith("dist/")
        }
    replies["/api/health"] = releases.canonical(
        {
            "status": "ok",
            "mode": "cloud",
            "release_revision": REVISION,
        }
    )
    replies["/config.json"] = releases.canonical({"mode": "cloud", "clientId": "existing"})
    monkeypatch.setattr(releases, "read_site", lambda url, path: replies[path])
    live = {"ClientId": "existing"}
    assert releases.smoke_site("https://example.invalid", live, manifest) == 3
    replies["/index.html"] = b"stale frontend"
    with pytest.raises(ValueError, match="Live frontend differs"):
        releases.smoke_site("https://example.invalid", live, manifest)


def test_lambda_verification_checks_all_functions_using_the_release_zip(releases, bundle):
    manifest = releases.inspect(bundle, REVISION, RUN)
    expected = releases.base64.b64encode(
        bytes.fromhex(manifest["files"][releases.BACKEND])
    ).decode()
    code = {"S3Key": "verified-arm64.zip"}
    resources = {
        "Resources": {
            "Api": {"Type": "AWS::Lambda::Function", "Properties": {"Code": code}},
            "Worker": {"Type": "AWS::Lambda::Function", "Properties": {"Code": code}},
            "Sandbox": {
                "Type": "AWS::Lambda::Function",
                "Properties": {"Code": {"ZipFile": "test"}},
            },
        }
    }
    cloud = Mock()
    cloud.get_paginator.return_value.paginate.return_value = [
        {
            "StackResourceSummaries": [
                {
                    "LogicalResourceId": name,
                    "PhysicalResourceId": f"RevertGuardDev-{name}",
                    "ResourceType": "AWS::Lambda::Function",
                }
                for name in resources["Resources"]
            ]
        }
    ]
    live = {"ApiFunctionName": "RevertGuardDev-Api"}
    lambda_client = Mock()
    lambda_client.get_function_configuration.return_value = {
        "State": "Active",
        "CodeSha256": expected,
    }
    assert releases.verify_lambda(cloud, lambda_client, "stack", resources, live, manifest) == [
        "Api",
        "Worker",
    ]
    assert lambda_client.get_function_configuration.call_count == 2
    lambda_client.get_function_configuration.return_value = {
        "State": "Active",
        "CodeSha256": "other",
    }
    with pytest.raises(ValueError, match="Live Lambda code is not the active CI artifact"):
        releases.verify_lambda(cloud, lambda_client, "stack", resources, live, manifest)


def test_retirement_inventory_preserves_current_previous_and_recent_assets(
    releases,
    tmp_path,
    monkeypatch,
    capsys,
):
    stage_root = tmp_path / "stages"
    stage_root.mkdir()
    now = datetime.now(UTC)
    records = {}
    retain = {}
    for label in ("current", "previous", "recent"):
        stage = stage_root / label
        stage.mkdir()
        revision = label[0] * 40
        releases.write_private(stage / releases.STAGE_RECORD, {"revision": revision, "run_id": RUN})
        records[stage] = {
            "status": "VERIFIED",
            "verified_at": now.isoformat(),
            "revision": revision,
        }
        releases.write_private(stage / releases.VERIFICATION_RECORD, records[stage])
        retain[stage / "release.zip"] = {"files": {f"dist/assets/{label}-12345678.js": "hash"}}
    monkeypatch.setattr(releases, "stage_root", lambda root: stage_root)
    monkeypatch.setattr(releases, "verified_stage", lambda root, stage: records[stage])
    monkeypatch.setattr(releases, "inspect", lambda bundle, *_args: retain[bundle])
    keys = ["assets/obsolete-12345678.js", "assets/fresh-12345678.js", "config.json", "index.html"]
    keys.extend(next(iter(record["files"])).removeprefix("dist/") for record in retain.values())
    source = tmp_path / "inventory.json"
    releases.write_private(
        source,
        {
            "Contents": [
                {
                    "Key": key,
                    "LastModified": (
                        now if "fresh" in key else now - timedelta(days=60)
                    ).isoformat(),
                }
                for key in keys
            ]
        },
    )
    args = SimpleNamespace(
        current=stage_root / "current", previous=stage_root / "previous", objects=source
    )
    releases.inventory(tmp_path, args)
    assert releases.json.loads(capsys.readouterr().out)["review_only_candidates"] == [
        "assets/obsolete-12345678.js",
    ]
