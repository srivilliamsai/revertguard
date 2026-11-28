"""Owner-scoped, bounded reporting. Display state cannot authorize a recovery."""

import base64
import csv
import hashlib
import io
import json
import math
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from statistics import median

from .dashboard_models import (
    DashboardBudget,
    DashboardCoverage,
    DashboardDay,
    DashboardIncident,
    DashboardIncidentPage,
    DashboardMetrics,
    DashboardProject,
    DashboardSnapshot,
)
from .investigator import redact
from .models import DomainError, Incident

WINDOWS = {"24h": 1, "7d": 7, "30d": 30}
STATUSES = set(Incident.model_fields["status"].annotation.__args__)
SANDBOX = "sandbox:checkout-dev"


def timestamp(value):
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return date.timestamp() if date.tzinfo else None
    except AttributeError, TypeError, ValueError:
        return None


def interval(start, end):
    first, last = timestamp(start), timestamp(end)
    return (
        round(last - first, 2) if first is not None and last is not None and last >= first else None
    )


def measured(values):
    known = [value for value in values if value is not None]
    return round(median(known), 2) if known else None


class DashboardService:
    def __init__(
        self, source, service, *, mode, projects=None, recovery_factory=None, clock=time.time
    ):
        self.source, self.service, self.mode = source, service, mode
        self.projects, self.recovery_factory, self.clock = projects, recovery_factory, clock

    def view(self, owner, window="7d", project_id=None, *, until=None):
        now = self.clock()
        end = datetime.fromtimestamp(until if until is not None else now, UTC)
        since = end - timedelta(days=WINDOWS[window])
        records = self.source.read(owner, since.isoformat(), end.isoformat())
        projects = [
            DashboardProject(
                id=SANDBOX,
                name="Checkout API",
                target_id="checkout-dev",
                kind="lambda",
                status="active" if self.mode == "cloud" else "simulation",
                environment="development",
                automatic_detection=self.mode == "cloud",
                href="/app",
                workspace_href="/app",
                readiness=["Local simulation; no AWS resources are accessed."]
                if self.mode == "local"
                else [],
            )
        ]
        if project_id and project_id.startswith("project:") and self.projects:
            requested = project_id.removeprefix("project:")
            if all(row["id"] != requested for row in records.projects):
                records.projects.append(self.projects.get(requested, owner).model_dump())
        for project in records.projects:
            path = f"/app/projects/{project['id']}"
            projects.append(
                DashboardProject(
                    id=f"project:{project['id']}",
                    name=redact(project["name"]),
                    target_id=project["id"],
                    kind=project["connection"]["kind"],
                    status=project["status"],
                    environment=project["environment"],
                    href=path,
                    workspace_href=path + "/workspace"
                    if project.get("healthy_release_id")
                    and project["status"] in {"active", "simulation"}
                    else None,
                    automatic_detection=bool(project.get("event_sources"))
                    and project["status"] == "active",
                    readiness=[redact(value) for value in project.get("readiness", [])],
                )
            )
        by_project = {project.id: project for project in projects}
        if project_id and project_id not in by_project:
            raise DomainError(404, "project_not_found", "This project was not found.")
        rows = []
        for item in records.incidents:
            project = by_project.get(item["_project_id"])
            if not project:
                continue
            row = self.row(item, project.id, project.name, now)
            rows.append(row)
            # Only recorded snapshots are displayed; an incident status is not a live probe.
            snapshot = item.get("deployment_snapshot")
            observed = item.get("deployment_observed_at")
            if (
                snapshot
                and observed
                and (not project.health_checked_at or observed > project.health_checked_at)
            ):
                project.health = snapshot.get("health", "unknown")
                project.current_version = snapshot.get("current_version")
                project.healthy_version = snapshot.get("healthy_version")
                project.health_checked_at = item.get("deployment_observed_at")
        for project in projects:
            snapshot = records.health.get(project.id, {})
            if snapshot and (
                not project.health_checked_at or snapshot["checked_at"] >= project.health_checked_at
            ):
                project.health = snapshot["health"]
                project.current_version = snapshot["current_version"]
                project.healthy_version = snapshot["healthy_version"]
                project.health_checked_at = snapshot["checked_at"]
        rows = sorted(rows, key=lambda row: (row.created_at, row.id), reverse=True)
        if project_id:
            rows = [row for row in rows if row.project_id == project_id]
            projects = [by_project[project_id]]
        outcomes = Counter(row.status for row in rows)
        input_usage = [row.input_tokens for row in rows if row.input_tokens is not None]
        output_usage = [row.output_tokens for row in rows if row.output_tokens is not None]
        days = {}
        for offset in range(WINDOWS[window] + 1):
            date = (since + timedelta(days=offset)).date().isoformat()
            days[date] = DashboardDay(date=date)
        for row in rows:
            day = days.get(row.created_at[:10])
            if day:
                day.investigations += 1
                day.verified += row.status == "verified"
                day.blocked += row.status == "blocked"
        metrics = DashboardMetrics(
            investigations=len(rows),
            awaiting_approval=outcomes["awaiting_approval"],
            verified=outcomes["verified"],
            blocked=outcomes["blocked"],
            needs_review=outcomes["needs_review"],
            failed=outcomes["failed"],
            outcomes=dict(outcomes),
            recovery_seconds=measured(row.recovery_seconds for row in rows),
            approval_wait_seconds=measured(row.approval_wait_seconds for row in rows),
            input_tokens=sum(input_usage) if input_usage else None,
            output_tokens=sum(output_usage) if output_usage else None,
            usage_records=sum(
                row.input_tokens is not None or row.output_tokens is not None for row in rows
            ),
        )
        return DashboardSnapshot(
            mode=self.mode,
            range=window,
            as_of=datetime.fromtimestamp(now, UTC).isoformat(),
            coverage=DashboardCoverage(
                records=len(rows),
                truncated=records.truncated,
                from_at=since.isoformat(),
                to_at=end.isoformat(),
            ),
            metrics=metrics,
            projects=projects,
            incidents=rows,
            actions=sorted(
                [
                    row
                    for row in rows
                    if row.status in {"awaiting_approval", "needs_review", "failed", "expired"}
                ],
                key=lambda row: (
                    row.status != "awaiting_approval",
                    row.expires_at or math.inf,
                    row.created_at,
                ),
            )[:10],
            trend=list(days.values()),
            budget=DashboardBudget(
                used=records.used,
                limit=records.limit,
                remaining=max(0, records.limit - records.used)
                if records.limit is not None and records.used is not None
                else None,
                scope="deployment lifetime"
                if self.mode == "cloud"
                else "checkout-dev local simulation",
            ),
        )

    def row(self, item, project_id, project_name, now):
        workspace = (
            "/app"
            if project_id == SANDBOX
            else f"/app/projects/{project_id.removeprefix('project:')}/workspace"
        )
        proposal = item.get("proposal") or {}
        status = item["status"]
        if status == "awaiting_approval" and proposal.get("expires_at", 0) <= now:
            status = "expired"
        events = item.get("events", [])
        approval = next((event["at"] for event in events if event["stage"] == "approval"), None)
        decision = next((event["at"] for event in events if event["stage"] == "decision"), None)
        verified = next(
            (event["at"] for event in reversed(events) if event["stage"] == "verification"), None
        )
        usage = item.get("usage") or {}

        def tokens(name):
            value = usage.get(name)
            return value if type(value) is int and value >= 0 else None

        origin = item.get("origin", "unknown")
        if origin not in {"manual", "automatic", "simulated_event"}:
            origin = "unknown"
        return DashboardIncident(
            id=item["id"],
            project_id=project_id,
            project_name=project_name,
            description=redact(item.get("description", ""))[:2000],
            summary=redact(item.get("summary", ""))[:1500],
            status=status,
            recorded_status=item["status"],
            created_at=item["created_at"],
            updated_at=item["updated_at"],
            origin=origin,
            href=f"{workspace}/incidents/{item['id']}",
            from_version=proposal.get("expected_version"),
            to_version=proposal.get("target_version"),
            expires_at=proposal.get("expires_at"),
            recovery_seconds=interval(item["created_at"], verified)
            if status == "verified"
            else None,
            approval_wait_seconds=interval(approval, decision),
            input_tokens=tokens("inputTokens"),
            output_tokens=tokens("outputTokens"),
            screening=item.get("screening", []),
            uncertain=status == "needs_review" and bool(item.get("execution")),
        )

    def page(self, owner, window, project_id, status, q, cursor, limit):
        if status and status not in STATUSES:
            raise DomainError(422, "invalid_status", "Choose a valid incident status.")
        criteria = hashlib.sha256(
            json.dumps([owner, window, project_id, status, q]).encode()
        ).hexdigest()
        anchor, until = None, self.clock()
        if cursor:
            try:
                if len(cursor) > 2048:
                    raise ValueError
                data = json.loads(base64.urlsafe_b64decode(cursor.encode()))
                until = float(data["until"])
                if (
                    data["criteria"] != criteria
                    or not self.clock() - 900 <= until <= self.clock() + 1
                ):
                    raise ValueError
                anchor = tuple(data["anchor"])
                if len(anchor) != 2 or not all(
                    isinstance(value, str) and 0 < len(value) <= 512 for value in anchor
                ):
                    raise ValueError
            except (ValueError, KeyError, TypeError, UnicodeError) as error:
                raise DomainError(
                    400, "invalid_cursor", "Refresh the filtered incident list."
                ) from error
        if project_id and project_id != SANDBOX:
            if not project_id.startswith("project:") or not self.projects:
                raise DomainError(404, "project_not_found", "This project was not found.")
            self.projects.get(project_id.removeprefix("project:"), owner)
        end = datetime.fromtimestamp(until, UTC)
        since = (
            (end - timedelta(days=WINDOWS[window])).isoformat()
            if window != "all"
            else "0001-01-01T00:00:00+00:00"
        )
        items = []
        last_match = None
        search = q.casefold()
        for _ in range(10):
            batch, after_batch = self.source.history_batch(
                owner, since, end.isoformat(), project_id, anchor, max(50, limit)
            )
            for key, item in batch:
                row = self.row(item, item["_project_id"], redact(item["_project_name"]), until)
                if status and row.status != status:
                    continue
                if (
                    search
                    and search
                    not in f"{row.description} {row.project_name} {row.summary}".casefold()
                ):
                    continue
                items.append(row)
                if len(items) == limit:
                    last_match = key
                elif len(items) > limit:
                    break
            if len(items) > limit:
                items.pop()
                anchor = last_match
                break
            anchor = after_batch
            if not anchor:
                break
        next_cursor = None
        if anchor:
            next_cursor = base64.urlsafe_b64encode(
                json.dumps({"criteria": criteria, "until": until, "anchor": anchor}).encode()
            ).decode()
        return DashboardIncidentPage(
            items=items,
            next_cursor=next_cursor,
            coverage=DashboardCoverage(
                limit=limit,
                records=len(items),
                truncated=bool(anchor),
                from_at=since,
                to_at=end.isoformat(),
            ),
        )

    def refresh_health(self, owner, project_id):
        service = self.service
        if project_id != SANDBOX:
            if (
                not project_id.startswith("project:")
                or not self.projects
                or not self.recovery_factory
            ):
                raise DomainError(404, "project_not_found", "This project was not found.")
            project = self.projects.get(project_id.removeprefix("project:"), owner)
            if project.status not in {"active", "simulation"} or not project.healthy_release_id:
                raise DomainError(
                    409, "connection_inactive", "Complete project setup before checking health."
                )
            # Local connector initialization happens only for this explicit action.
            service = self.recovery_factory(project)
        now = self.clock()
        if not self.source.reserve_refresh(owner, project_id, now):
            raise DomainError(
                429, "health_throttled", "Wait 30 seconds before checking this service again."
            )
        try:
            deployment = service.deployment()
        except Exception as error:
            raise DomainError(
                503,
                "health_unavailable",
                "Health checks could not complete. Recorded results are unchanged.",
            ) from error
        snapshot = {
            "health": deployment.health,
            "current_version": deployment.current_version,
            "healthy_version": deployment.healthy_version,
            "checked_at": datetime.fromtimestamp(self.clock(), UTC).isoformat(),
        }
        self.source.save_health(owner, project_id, snapshot)
        return snapshot

    def report(self, owner, window, project_id, format):
        view = self.view(owner, window, project_id)
        # Allowlisted facts only: no free-text fields, raw logs, owner IDs or approval material.
        columns = (
            "id",
            "project_id",
            "status",
            "origin",
            "created_at",
            "updated_at",
            "recovery_seconds",
            "approval_wait_seconds",
            "input_tokens",
            "output_tokens",
        )
        rows = [{column: getattr(row, column) for column in columns} for row in view.incidents]
        if format == "json":
            return json.dumps(
                {
                    "mode": self.mode,
                    "as_of": view.as_of,
                    "coverage": view.coverage.model_dump(),
                    "incidents": rows,
                },
                indent=2,
            )
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            # Defense against spreadsheet formula interpretation, including leading whitespace.
            writer.writerow(
                {
                    key: "'" + value
                    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                    else value
                    for key, value in row.items()
                }
            )
        return output.getvalue()
