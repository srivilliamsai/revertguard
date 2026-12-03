"""Prepare, review, execute and verify an attested release for the existing dev stack."""

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import boto3
from botocore.config import Config
from release_bundle import (
    BACKEND,
    SHA256,
    VITE_ASSET,
    canonical,
    files,
    inspect,
    revision_and_run,
    sha256_file,
)

REPO = "srivilliamsai/revertguard"
WORKFLOW = ".github/workflows/check.yml"
REGION = "us-east-1"
STACK = "RevertGuardDev"
TOOLKIT = "RevertGuardToolkit"
CONFIG = Config(retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=20)
STABLE = {"CREATE_COMPLETE", "UPDATE_COMPLETE", "UPDATE_ROLLBACK_COMPLETE"}
STAGE_RECORD = "synthesis.json"
PLAN_RECORD = "change-set.json"
VERIFICATION_RECORD = "verification.json"
RELEASE_RETENTION = timedelta(days=30)
IMMUTABLE_REVISIONS = {"AWS::Lambda::Version", "AWS::Bedrock::GuardrailVersion"}
PROTECTED_TYPES = {
    "AWS::Budgets::Budget",
    "AWS::DynamoDB::Table",
    "AWS::Cognito::UserPool",
    "AWS::KMS::Key",
    "AWS::S3::Bucket",
}


def read_json(path):
    return json.loads(path.read_bytes())


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def write_private(path, value):
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(canonical(value) + b"\n")
            output.flush()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def require_digest(value, approved):
    if not SHA256.fullmatch(approved) or digest(value) != approved:
        raise ValueError("The approved digest does not match the reviewed release file")


def gh_json(*arguments):
    output = subprocess.run(
        ["gh", "api", "--hostname", "github.com", *arguments],
        check=True,
        capture_output=True,
    )
    return json.loads(output.stdout)


def verify_github(bundle, revision, ref, run_id):
    revision_and_run(revision, run_id)
    if ref != "refs/heads/main" and not re.fullmatch(r"refs/heads/release/[A-Za-z0-9._/-]+", ref):
        raise ValueError("The approved source ref must be main or a release branch")
    api = f"repos/{REPO}/actions/runs/{run_id}"
    run = gh_json(api)
    if (
        run.get("id") != run_id
        or run.get("path") != WORKFLOW
        or run.get("head_sha") != revision
        or run.get("head_branch") != ref.removeprefix("refs/heads/")
        or (run.get("head_repository") or {}).get("full_name") != REPO
        or run.get("event") != "push"
        or run.get("status") != "completed"
        or run.get("conclusion") != "success"
    ):
        raise ValueError("GitHub did not verify a successful trusted push run for the approved SHA")
    require_jobs(run_id, {"local", "Release dependency gate", "Verified release artifact"})
    scans = gh_json(
        f"repos/{REPO}/actions/workflows/codeql.yml/runs?head_sha={revision}&event=push&per_page=100"
    )
    matching_scans = [
        scan
        for scan in scans["workflow_runs"]
        if scan["head_sha"] == revision
        and scan["head_branch"] == run["head_branch"]
        and scan["path"] == ".github/workflows/codeql.yml"
        and scan["event"] == "push"
        and (scan.get("head_repository") or {}).get("full_name") == REPO
    ]
    if not matching_scans or (matching_scans[0]["status"], matching_scans[0]["conclusion"]) != (
        "completed",
        "success",
    ):
        raise ValueError("The approved SHA must have a successful CodeQL push run on its branch")
    require_jobs(
        matching_scans[0]["id"],
        {
            "Analyze (actions)",
            "Analyze (javascript-typescript)",
            "Analyze (python)",
        },
    )
    subprocess.run(
        [
            "gh",
            "attestation",
            "verify",
            str(bundle),
            "--repo",
            REPO,
            "--signer-workflow",
            f"{REPO}/{WORKFLOW}",
            "--signer-digest",
            revision,
            "--source-ref",
            ref,
            "--source-digest",
            revision,
            "--predicate-type",
            "https://slsa.dev/provenance/v1",
            "--deny-self-hosted-runners",
        ],
        check=True,
    )
    return inspect(bundle, revision, run_id)


def require_jobs(run_id, expected):
    jobs = gh_json(f"repos/{REPO}/actions/runs/{run_id}/jobs?filter=latest&per_page=100")
    if jobs["total_count"] > len(jobs["jobs"]):
        raise ValueError("GitHub did not return the complete list of release checks")
    for name in expected:
        matches = [job for job in jobs["jobs"] if job["name"] == name]
        if len(matches) != 1 or matches[0]["conclusion"] != "success":
            raise ValueError(f"Required check did not pass for this release: {name}")


def account_id(root):
    account = read_json(root / ".cloud-build/restricted-iam/manifest.json")
    if not re.fullmatch(r"[0-9]{12}", account["account"]) or account["region"] != REGION:
        raise ValueError("Prepare the reviewed account manifest for us-east-1 first")
    return account["account"]


def stage_root(root):
    location = root / ".cloud-build/releases"
    location.mkdir(mode=0o700, parents=True, exist_ok=True)
    return location.resolve()


def stage_path(root, supplied):
    stage = supplied.resolve(strict=True)
    if stage.parent != stage_root(root) or not stage.is_dir():
        raise ValueError("Select a release directory created under .cloud-build/releases")
    return stage


def clean_environment():
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("AWS_", "CDK_", "REVERTGUARD_"))
    } | {"AWS_EC2_METADATA_DISABLED": "true", "CDK_DISABLE_VERSION_CHECK": "true"}


def aws_free_environment(account, connection_plans):
    env = clean_environment() | {
        "AWS_CONFIG_FILE": os.devnull,
        "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
        "CDK_DEFAULT_ACCOUNT": account,
        "CDK_DEFAULT_REGION": REGION,
        "REVERTGUARD_CI_ARTIFACT": "1",
    }
    if connection_plans is not None:
        env["REVERTGUARD_CONNECTION_PLANS"] = str(connection_plans.resolve(strict=True))
    return env


def assembly_digest(stage):
    return digest({name: sha256_file(path) for name, path in files(stage / "assembly")})


def template(stage):
    return read_json(stage / "assembly" / f"{STACK}.template.json")


def stage_cdk(root, stage, revision, connection_plans, account):
    source = stage / "source"
    source.mkdir()
    with tempfile.TemporaryFile() as git_archive:
        subprocess.run(["git", "archive", revision], cwd=root, stdout=git_archive, check=True)
        git_archive.seek(0)
        with tarfile.open(fileobj=git_archive) as archive:
            archive.extractall(source, filter="data")
    record = read_json(stage / STAGE_RECORD)
    inspect(stage / "release.zip", revision, record["run_id"], source)

    env = aws_free_environment(account, connection_plans)
    subprocess.run(["npm", "ci", "--ignore-scripts"], cwd=source, env=env, check=True)
    if connection_plans is not None:
        subprocess.run(
            ["uv", "sync", "--frozen", "--python", "3.14.4", "--extra", "cloud", "--no-dev"],
            cwd=source,
            env=env,
            check=True,
        )
    subprocess.run(
        [
            "node",
            str(source / "node_modules/aws-cdk/bin/cdk"),
            "synth",
            STACK,
            "--strict",
            "--quiet",
            "--no-lookups",
            "--telemetry=false",
            "--notices=false",
            "--output",
            str(stage / "assembly"),
        ],
        cwd=source,
        env=env,
        check=True,
    )


def verify_assets(stage, manifest):
    resources = template(stage)["Resources"]
    code = [
        resource["Properties"]["Code"]
        for name, resource in resources.items()
        if name.startswith("Api")
        and resource.get("Type") == "AWS::Lambda::Function"
        and resource["Properties"].get("Handler") == "revertguard.cloud.handlers.api_handler"
    ]
    if len(code) != 1 or not isinstance(code[0].get("S3Key"), str):
        raise ValueError("Expected exactly one packaged API Lambda ZIP")
    assets = read_json(stage / "assembly" / f"{STACK}.assets.json")["files"]
    assembly = (stage / "assembly").resolve()

    def staged(key, packaging):
        matches = [
            asset["source"]
            for asset in assets.values()
            if any(dest.get("objectKey") == key for dest in asset["destinations"].values())
        ]
        if len(matches) != 1 or matches[0].get("packaging") != packaging:
            raise ValueError("The assembly has an unexpected release asset format")
        path = (assembly / matches[0]["path"]).resolve(strict=True)
        if not path.is_relative_to(assembly):
            raise ValueError("The assembly asset is outside the reviewed release directory")
        return path

    if sha256_file(staged(code[0]["S3Key"], "file")) != manifest["files"][BACKEND]:
        raise ValueError("The synthesized API Lambda does not use the attested build bytes")

    web = [
        resource["Properties"]
        for name, resource in resources.items()
        if name.startswith("WebAssets") and resource["Type"] == "Custom::CDKBucketDeployment"
    ]
    if len(web) != 1 or len(web[0]["SourceObjectKeys"]) != 1 or web[0].get("Prune") is not False:
        raise ValueError("The existing website must retain its versioned assets")
    directory = staged(web[0]["SourceObjectKeys"][0], "zip")
    expected = {
        key.removeprefix("dist/"): value
        for key, value in manifest["files"].items()
        if key.startswith("dist/") and key != "dist/config.json"
    }
    # CDK stages the source directory and applies its excludes on the custom resource.
    actual = {name: sha256_file(path) for name, path in files(directory)}
    if actual.pop("config.json", None) is not None and "config.json" not in web[0].get(
        "Exclude", []
    ):
        raise ValueError("The release would overwrite the live authentication configuration")
    if actual != expected:
        raise ValueError("The synthesized frontend does not use the attested build bytes")


def create_stage(root, args):
    revision_and_run(args.revision, args.run_id)
    stage = Path(tempfile.mkdtemp(prefix=f"{args.revision[:12]}-", dir=stage_root(root)))
    try:
        bundle = stage / "release.zip"
        shutil.copyfile(args.bundle, bundle)
        bundle.chmod(0o600)
        manifest = verify_github(bundle, args.revision, args.ref, args.run_id)
        record = {
            "revision": args.revision,
            "ref": args.ref,
            "run_id": args.run_id,
            "account": account_id(root),
            "region": REGION,
            "stack": STACK,
            "bundle_sha256": sha256_file(bundle),
            "restores": None,
        }
        if args.restore is not None:
            prior = verified_stage(root, args.restore)
            if prior["bundle_sha256"] != record["bundle_sha256"]:
                raise ValueError("Restore requires the exact previously verified release bundle")
            record["restores"] = args.restore.resolve().name
        write_private(stage / STAGE_RECORD, record)
        stage_cdk(root, stage, args.revision, args.connection_plans, record["account"])
        verify_assets(stage, manifest)
        record["assembly_sha256"] = assembly_digest(stage)
        record["template_sha256"] = digest(template(stage))
        write_private(stage / STAGE_RECORD, record)
    except BaseException:
        shutil.rmtree(stage)
        raise
    print(f"Synthesis complete. Review {stage / 'assembly' / (STACK + '.template.json')}")
    print(f"Release directory {stage}\nSynthesis digest {digest(record)}")


def checked_stage(root, args):
    stage = stage_path(root, args.stage)
    record = read_json(stage / STAGE_RECORD)
    if (
        record["account"] != account_id(root)
        or record["region"] != REGION
        or record["stack"] != STACK
    ):
        raise ValueError("The staged release is outside the reviewed account, region, or stack")
    bundle = stage / "release.zip"
    if sha256_file(bundle) != record["bundle_sha256"]:
        raise ValueError("The staged release bundle changed")
    if assembly_digest(stage) != record["assembly_sha256"]:
        raise ValueError("The reviewed CDK assembly changed")
    manifest = verify_github(bundle, record["revision"], record["ref"], record["run_id"])
    verify_assets(stage, manifest)
    return stage, record, manifest


def checked_stack(cf, account, *, updated=False):
    stacks = cf.describe_stacks(StackName=STACK)["Stacks"]
    arn = rf"arn:aws:cloudformation:{REGION}:{account}:stack/{STACK}/[A-Za-z0-9-]+"
    valid_states = {"UPDATE_COMPLETE"} if updated else STABLE
    if (
        len(stacks) != 1
        or not re.fullmatch(arn, stacks[0]["StackId"])
        or stacks[0]["StackStatus"] not in valid_states
    ):
        raise ValueError("The reviewed existing dev stack is not in the required stable state")
    return stacks[0]


def outputs(stack):
    return {output["OutputKey"]: output["OutputValue"] for output in stack.get("Outputs", [])}


def baseline(stack):
    return {
        "stack_id": stack["StackId"],
        "status": stack["StackStatus"],
        "updated_at": stack.get("LastUpdatedTime", stack["CreationTime"]).isoformat(),
        "revision": outputs(stack).get("ReleaseRevision", "unverified"),
    }


def stack_template(cf, **kwargs):
    body = cf.get_template(TemplateStage="Original", **kwargs)["TemplateBody"]
    return json.loads(body) if isinstance(body, str) else body


def check_resource_protection(previous, proposed):
    for name, resource in previous["Resources"].items():
        kind = resource["Type"]
        if kind not in PROTECTED_TYPES:
            continue
        candidate = proposed["Resources"].get(name, {})
        if candidate.get("Type") != kind:
            raise ValueError(f"Reviewed template must preserve {name} ({kind})")
        for policy in ("DeletionPolicy", "UpdateReplacePolicy"):
            if resource.get(policy) == "Retain" and candidate.get(policy) != "Retain":
                raise ValueError(f"Reviewed template must preserve retention for {name}")


def conditional_update(resource, previous, proposed, by_id):
    """Resolve only the two conditional cases used by the existing dev stack."""
    name = resource["LogicalResourceId"]
    old = previous.get(name, {})
    new = proposed.get(name, {})
    kind = resource["ResourceType"]
    if old.get("Type") != kind or new.get("Type") != kind:
        return None
    if kind == "AWS::Lambda::Permission" and old == new and resource.get("Details"):
        for detail in resource["Details"]:
            field = detail.get("Target", {}).get("Name")
            logical_id, separator, attribute = detail.get("CausingEntity", "").rpartition(".")
            upstream = by_id.get(logical_id, {})
            if (
                detail.get("ChangeSource") != "ResourceAttribute"
                or detail.get("Evaluation") != "Dynamic"
                or field not in {"FunctionName", "SourceArn"}
                or not separator
                or attribute != "Arn"
                or old["Properties"].get(field) != {"Fn::GetAtt": [logical_id, "Arn"]}
                or upstream.get("Action") != "Modify"
                or upstream.get("Replacement") != "False"
            ):
                return None
        return "Unchanged Lambda permission references ARNs on in-place updates."
    if kind == "Custom::CDKBucketDeployment" and name.startswith("WebAssetsCustomResource"):
        old_props, new_props = old["Properties"], new["Properties"]
        old_keys, new_keys = old_props.get("SourceObjectKeys"), new_props.get("SourceObjectKeys")
        if (
            {key: value for key, value in old_props.items() if key != "SourceObjectKeys"}
            == {key: value for key, value in new_props.items() if key != "SourceObjectKeys"}
            and isinstance(old_keys, list)
            and len(old_keys) == 1
            and isinstance(new_keys, list)
            and len(new_keys) == 1
            and old_keys != new_keys
            and old_props.get("Prune") is False
            and old_props.get("RetainOnDelete", True) is True
            and "config.json" in old_props.get("Exclude", [])
            and old.get("Condition") == new.get("Condition")
            and resource.get("Details")
            and all(
                detail.get("ChangeSource") == "DirectModification"
                and detail.get("Target", {}).get("Name") == "SourceObjectKeys"
                for detail in resource["Details"]
            )
        ):
            return "The signed website asset changes. Existing objects are retained."
    return None


def review_changeset(cf, name, prior, change_name, expected_template, revision):
    pages = cf.get_paginator("describe_change_set").paginate(
        ChangeSetName=name,
        StackName=prior["stack_id"],
    )
    previous_template = stack_template(cf, StackName=prior["stack_id"])
    resources = []
    change_id = None
    for page in pages:
        if (
            page["StackId"] != prior["stack_id"]
            or page["StackName"] != STACK
            or page["ChangeSetName"] != change_name
            or page["Status"] != "CREATE_COMPLETE"
            or page["ExecutionStatus"] != "AVAILABLE"
            or page.get("ParentChangeSetId")
            or page.get("RootChangeSetId") not in (None, page["ChangeSetId"])
        ):
            raise ValueError("The named change set is not executable on the reviewed dev stack")
        if change_id is None:
            change_id = page["ChangeSetId"]
        if change_id != page["ChangeSetId"]:
            raise ValueError("The change set changed while it was being reviewed")
        resources.extend(entry["ResourceChange"] for entry in page["Changes"])
        revisions = [
            param for param in page["Parameters"] if param["ParameterKey"] == "ArtifactRevision"
        ]
        if len(revisions) != 1 or revisions[0].get("ParameterValue") != revision:
            raise ValueError("The deployable change set does not carry the approved source SHA")
    if change_id is None:
        raise ValueError("The reviewed change set does not exist")
    proposed = stack_template(cf, StackName=prior["stack_id"], ChangeSetName=change_id)
    if digest(proposed) != expected_template:
        raise ValueError("CloudFormation did not receive the reviewed synthesized template")
    before, after = previous_template["Resources"], proposed["Resources"]
    if any(
        value["Type"] == "AWS::CloudFormation::Stack"
        for template in (before, after)
        for value in template.values()
    ):
        raise ValueError("A reviewed dev release cannot contain nested stacks")
    by_id = {resource["LogicalResourceId"]: resource for resource in resources}
    if len(by_id) != len(resources):
        raise ValueError("CloudFormation returned duplicate resource changes")
    changes = []
    for logical_id, resource in by_id.items():
        action, kind = resource["Action"], resource["ResourceType"]
        replacement = resource.get("Replacement")
        retained_revision = (
            action == "Remove"
            and kind in IMMUTABLE_REVISIONS
            and before.get(logical_id, {}).get("DeletionPolicy") == "Retain"
        )
        conditional = (
            conditional_update(resource, before, after, by_id)
            if replacement == "Conditional"
            else None
        )
        if (
            kind == "AWS::CloudFormation::Stack"
            or (action not in {"Add", "Modify"} and not retained_revision)
            or (action == "Modify" and replacement != "False" and not conditional)
        ):
            raise ValueError(f"Change set would remove or replace {logical_id} ({kind})")
        changes.append(
            {
                "id": logical_id,
                "type": kind,
                "action": action,
                "replacement": replacement,
                "conditional_review": conditional,
                "scopes": sorted(resource.get("Scope", [])),
                "retains_old_revision": retained_revision,
            }
        )
    check_resource_protection(previous_template, proposed)
    return {"change_set_id": change_id, "changes": sorted(changes, key=lambda item: item["id"])}


def deployment_session(profile, account, checked_identity):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", profile):
        raise ValueError("Use the configured restricted deployment profile name")
    session = boto3.Session(profile_name=profile, region_name=REGION)
    checked_identity(session, account)
    return session


def prepare(root, args, checked_identity):
    stage, staged, _ = checked_stage(root, args)
    require_digest(staged, args.approve_synth)
    session = deployment_session(args.profile, staged["account"], checked_identity)
    cf = session.client("cloudformation", config=CONFIG)
    prior = baseline(checked_stack(cf, staged["account"]))
    if prior["revision"] == staged["revision"]:
        raise ValueError(
            "This revision is already deployed. Verify the original release directory."
        )
    name = f"RevertGuardRelease-{stage.name}"
    env = clean_environment() | {
        key: os.environ[key]
        for key in ("AWS_CONFIG_FILE", "AWS_SHARED_CREDENTIALS_FILE", "AWS_CA_BUNDLE")
        if key in os.environ
    }
    # CDK creates ZIP caches inside its input assembly during asset publication.
    # Keep the reviewed assembly byte-for-byte intact for execution and verification.
    with tempfile.TemporaryDirectory(prefix="publish-", dir=stage) as temp:
        published = Path(temp) / "assembly"
        shutil.copytree(stage / "assembly", published)
        subprocess.run(
            [
                "node",
                str(stage / "source/node_modules/aws-cdk/bin/cdk"),
                "deploy",
                STACK,
                "--app",
                str(published),
                "--profile",
                args.profile,
                "--toolkit-stack-name",
                TOOLKIT,
                "--method",
                "prepare-change-set",
                "--change-set-name",
                name,
                "--require-approval",
                "never",
                "--previous-parameters",
                "true",
                "--parameters",
                f"{STACK}:ArtifactRevision={staged['revision']}",
                "--no-lookups",
                "--telemetry=false",
                "--notices=false",
            ],
            cwd=stage,
            env=env,
            check=True,
        )
    if baseline(checked_stack(cf, staged["account"])) != prior:
        raise ValueError("The running stack changed during preparation. Review a fresh release.")
    plan = {
        **review_changeset(cf, name, prior, name, staged["template_sha256"], staged["revision"]),
        "baseline": prior,
        "name": name,
        "synthesis_sha256": digest(staged),
    }
    write_private(stage / PLAN_RECORD, plan)
    print(f"Change set ready for review in {stage / PLAN_RECORD}")
    print(f"Change-set digest {digest(plan)}")


def deployment_plan(stage, staged):
    plan = read_json(stage / PLAN_RECORD)
    if (
        plan["synthesis_sha256"] != digest(staged)
        or plan["name"] != f"RevertGuardRelease-{stage.name}"
    ):
        raise ValueError("The change set file is not the plan for this release")
    return plan


def execute(root, args, checked_identity):
    stage, staged, _ = checked_stage(root, args)
    plan = deployment_plan(stage, staged)
    require_digest(plan, args.approve_plan)
    session = deployment_session(args.profile, staged["account"], checked_identity)
    cf = session.client("cloudformation", config=CONFIG)
    prior = baseline(checked_stack(cf, staged["account"]))
    if plan["baseline"] != prior:
        raise ValueError("The approved baseline changed. Review a fresh change set.")
    actual = review_changeset(
        cf,
        plan["change_set_id"],
        prior,
        plan["name"],
        staged["template_sha256"],
        staged["revision"],
    )
    if any(plan[key] != value for key, value in actual.items()):
        raise ValueError("The CloudFormation change set differs from the approved plan")
    record = {"status": "EXECUTION_REQUESTED", "change_set_sha256": digest(plan)}
    write_private(stage / VERIFICATION_RECORD, record)
    cf.execute_change_set(
        StackName=prior["stack_id"],
        ChangeSetName=plan["change_set_id"],
        ClientRequestToken=f"RevertGuard-{digest(plan)}",
        DisableRollback=False,
    )
    print("CloudFormation accepted the update. Run verify after stack completion.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_site(url, path):
    origin = urlsplit(url)
    if (
        origin.scheme != "https"
        or not origin.hostname
        or origin.netloc != origin.hostname
        or origin.path not in {"", "/"}
        or origin.query
        or origin.fragment
    ):
        raise ValueError("Expected the HTTPS website origin from the reviewed stack")
    request = Request(url.rstrip("/") + path, headers={"Cache-Control": "no-cache"})
    with build_opener(NoRedirect()).open(request, timeout=10) as response:
        body = response.read(20 * 1024 * 1024 + 1)
    if len(body) > 20 * 1024 * 1024:
        raise ValueError("The deployed website returned an oversized response")
    return body


def smoke_site(site, live, manifest):
    expected = manifest["files"]
    # Verify the HTML and the content-addressed JS/CSS/font dependency set from CI.
    paths = [
        name
        for name in expected
        if name in {"dist/index.html", "dist/release.json"} or name.startswith("dist/assets/")
    ]
    for name in sorted(paths):
        body = read_site(site, "/" + name.removeprefix("dist/"))
        if hashlib.sha256(body).hexdigest() != expected[name]:
            raise ValueError(f"Live frontend differs from the CI artifact: {name}")
    health = json.loads(read_site(site, "/api/health"))
    if (health.get("status"), health.get("mode"), health.get("release_revision")) != (
        "ok",
        "cloud",
        manifest["revision"],
    ):
        raise ValueError("The live API health response does not match the approved release")
    config = json.loads(read_site(site, "/config.json"))
    if config.get("mode") != "cloud" or config.get("clientId") != live["ClientId"]:
        raise ValueError("The deployed frontend does not use the existing Cognito browser client")
    return len(paths)


def verify_lambda(cf, lambda_client, stack_id, assembled, live, manifest):
    functions = {
        row["LogicalResourceId"]: row["PhysicalResourceId"]
        for page in cf.get_paginator("list_stack_resources").paginate(StackName=stack_id)
        for row in page["StackResourceSummaries"]
        if row["ResourceType"] == "AWS::Lambda::Function"
    }
    name = [key for key, name in functions.items() if name == live["ApiFunctionName"]]
    if len(name) != 1:
        raise ValueError("The reviewed stack must own the deployed API Lambda")
    resources = assembled["Resources"]
    api_code = resources[name[0]]["Properties"]["Code"]
    comparable = [
        logical_id
        for logical_id, resource in resources.items()
        if resource["Type"] == "AWS::Lambda::Function"
        and resource["Properties"]["Code"] == api_code
    ]
    expected = base64.b64encode(bytes.fromhex(manifest["files"][BACKEND])).decode()
    for logical_id in comparable:
        function = functions.get(logical_id, "")
        if not function.startswith(f"{STACK}-"):
            raise ValueError(f"Expected a stack-owned Python Lambda for {logical_id}")
        configuration = lambda_client.get_function_configuration(FunctionName=function)
        if configuration["CodeSha256"] != expected or configuration.get("State") != "Active":
            raise ValueError(f"Live Lambda code is not the active CI artifact for {logical_id}")
    return sorted(comparable)


def verify(root, args, checked_identity):
    stage, staged, manifest = checked_stage(root, args)
    plan = deployment_plan(stage, staged)
    record = read_json(stage / VERIFICATION_RECORD)
    if record.get("change_set_sha256") != digest(plan):
        raise ValueError("No execution receipt matches this reviewed change set")
    session = deployment_session(args.profile, staged["account"], checked_identity)
    cf = session.client("cloudformation", config=CONFIG)
    stack = checked_stack(cf, staged["account"], updated=True)
    live = outputs(stack)
    if (
        stack["StackId"] != plan["baseline"]["stack_id"]
        or live["ReleaseRevision"] != staged["revision"]
    ):
        raise ValueError("The updated stack does not report the approved release revision")
    if digest(stack_template(cf, StackName=stack["StackId"])) != staged["template_sha256"]:
        raise ValueError("The live stack template differs from the approved change set")
    functions = verify_lambda(
        cf,
        session.client("lambda", config=CONFIG),
        stack["StackId"],
        template(stage),
        live,
        manifest,
    )
    frontend_files = smoke_site(live["WebsiteUrl"], live, manifest)
    record.update(
        {
            "status": "VERIFIED",
            "verified_at": datetime.now(UTC).isoformat(),
            "revision": staged["revision"],
            "bundle_sha256": staged["bundle_sha256"],
            "frontend_files_verified": frontend_files,
            "lambda_functions_verified": functions,
        }
    )
    write_private(stage / VERIFICATION_RECORD, record)
    print(f"Verified deployed release {staged['revision']}. Evidence {stage / VERIFICATION_RECORD}")


def verified_stage(root, path):
    stage = stage_path(root, path)
    receipt = read_json(stage / VERIFICATION_RECORD)
    staged = read_json(stage / STAGE_RECORD)
    bundle = stage / "release.zip"
    if (
        receipt["status"] != "VERIFIED"
        or receipt["revision"] != staged["revision"]
        or staged["account"] != account_id(root)
        or receipt["bundle_sha256"] != sha256_file(bundle)
    ):
        raise ValueError(
            "Select a locally archived release with a matching live verification receipt"
        )
    return receipt


def inventory(root, args):
    current = verified_stage(root, args.current)
    previous = verified_stage(root, args.previous)
    if current["revision"] == previous["revision"]:
        raise ValueError("Inventory requires distinct active and rollback revisions")
    cutoff = datetime.now(UTC) - RELEASE_RETENTION
    retained = {args.current.resolve(), args.previous.resolve()}
    for stage in stage_root(root).iterdir():
        if stage in retained or not (stage / VERIFICATION_RECORD).is_file():
            continue
        record = read_json(stage / VERIFICATION_RECORD)
        if (
            record["status"] == "VERIFIED"
            and datetime.fromisoformat(record["verified_at"]) >= cutoff
        ):
            verified_stage(root, stage)
            retained.add(stage)
    keep = set()
    revisions = set()
    for stage in sorted(retained):
        staged = read_json(stage / STAGE_RECORD)
        revisions.add(staged["revision"])
        release = inspect(stage / "release.zip", staged["revision"], staged["run_id"])
        keep.update(
            name.removeprefix("dist/") for name in release["files"] if name.startswith("dist/")
        )
    candidates = []
    for item in read_json(args.objects)["Contents"]:
        name = item["Key"]
        if (
            VITE_ASSET.fullmatch(name)
            and name not in keep
            and datetime.fromisoformat(item["LastModified"]) < cutoff
        ):
            candidates.append(name)
    print(
        canonical(
            {
                "retained_revisions": sorted(revisions),
                "cutoff": cutoff.isoformat(),
                "review_only_candidates": sorted(set(candidates)),
            }
        ).decode()
    )


def main(root, checked_identity, finish_logging_setup):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    synth = commands.add_parser("synth", allow_abbrev=False)
    synth.add_argument("--bundle", required=True, type=Path)
    synth.add_argument("--revision", required=True)
    synth.add_argument("--run-id", required=True, type=int)
    synth.add_argument("--ref", required=True)
    synth.add_argument("--connection-plans", type=Path)
    synth.add_argument("--restore", type=Path)
    for command in ("prepare", "execute", "verify", "finish-logging"):
        step = commands.add_parser(command, allow_abbrev=False)
        step.add_argument("--profile", required=True)
        if command != "finish-logging":
            step.add_argument("--stage", required=True, type=Path)
        if command in {"prepare", "execute"}:
            step.add_argument(
                "--approve-synth" if command == "prepare" else "--approve-plan", required=True
            )
    retired = commands.add_parser("inventory", allow_abbrev=False)
    for field in ("current", "previous", "objects"):
        retired.add_argument(f"--{field}", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "synth":
        create_stage(root, args)
    elif args.command == "inventory":
        inventory(root, args)
    elif args.command == "finish-logging":
        finish_logging_setup(deployment_session(args.profile, account_id(root), checked_identity))
    else:
        {"prepare": prepare, "execute": execute, "verify": verify}[args.command](
            root, args, checked_identity
        )
