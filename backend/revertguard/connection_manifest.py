"""Normalize downloaded setup plans for offline CDK synthesis. No AWS clients."""

import json
import re
import sys
from pathlib import Path

from .connection_plan import connection_plan
from .projects import Project, Release
from .recovery_adapters import validate_release


def normalize_plans(documents, account=None):
    if isinstance(documents, dict):
        documents = [documents]
    if not isinstance(documents, list) or not 1 <= len(documents) <= 3:
        raise ValueError("Supply one to three connection plans")
    result = []
    for document in documents:
        project = Project.model_validate(document["project"])
        releases = [Release.model_validate(row) for row in document["releases"]]
        if (
            document.get("schema") != "revertguard-connection/1"
            or project.mode != "cloud"
            or not re.fullmatch(r"[a-f0-9-]{36}", project.owner)
            or project.region != "us-east-1"
            or (account and project.account_id != account)
            or not 1 <= len(releases) <= 8
        ):
            raise ValueError(
                "Plans require an owned cloud project in the deployment account and saved releases"
            )
        for release in releases:
            if (
                release.project_key != project.key
                or release.owner != project.owner
                or release.project_id != project.id
                or not re.fullmatch(r"[a-f0-9]{32}", release.id)
            ):
                raise ValueError("Release ownership does not match the project")
            validate_release(project, release)
        if len({row.version for row in releases}) != len(releases):
            raise ValueError("Release versions must be unique")
        # Ignore supplied policy documents. Recompute permissions from validated contracts.
        result.append(connection_plan(project, releases))
    keys = [row["project_key"] for row in result]
    sources = [source for row in result for source in row["event_sources"]]
    from .projects import resource_arn

    resources = [resource_arn(Project.model_validate(row["project"])) for row in result]
    if (
        len(set(keys)) != len(keys)
        or len(set(sources)) != len(sources)
        or len(set(resources)) != len(resources)
    ):
        raise ValueError("Projects, protected resources and signal sources must be unique")
    return result


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps(normalize_plans(data, sys.argv[2] if len(sys.argv) > 2 else None)))
