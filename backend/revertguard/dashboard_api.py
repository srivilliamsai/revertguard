"""Authenticated reporting routes shared by local and cloud applications."""

from typing import Annotated, Literal

from fastapi import Depends, Query, Response

from .dashboard_models import (
    DashboardHealthRefresh,
    DashboardIncidentPage,
    DashboardRange,
    DashboardSnapshot,
)


def add_dashboard_routes(app, operator, dashboard):
    Owner = Annotated[str, Depends(operator)]

    @app.get("/api/dashboard")
    def overview(
        owner: Owner,
        window: Annotated[DashboardRange, Query(alias="range")] = "7d",
        project_id: str | None = Query(default=None, max_length=64),
    ) -> DashboardSnapshot:
        view = dashboard.view(owner, window, project_id)
        return view.model_copy(update={"incidents": view.incidents[:6]})

    @app.get("/api/dashboard/incidents")
    def incidents(
        owner: Owner,
        window: Annotated[DashboardRange | Literal["all"], Query(alias="range")] = "7d",
        project_id: str | None = Query(default=None, max_length=64),
        status: str | None = Query(default=None, max_length=32),
        q: str = Query(default="", max_length=200),
        cursor: str | None = Query(default=None, max_length=2048),
        limit: int = Query(default=20, ge=1, le=100),
    ) -> DashboardIncidentPage:
        return dashboard.page(owner, window, project_id, status, q.strip(), cursor, limit)

    @app.post("/api/dashboard/health-refresh")
    def health(body: DashboardHealthRefresh, owner: Owner):
        return dashboard.refresh_health(owner, body.project_id)

    @app.get("/api/dashboard/report")
    def report(
        owner: Owner,
        window: Annotated[DashboardRange, Query(alias="range")] = "7d",
        project_id: str | None = Query(default=None, max_length=64),
        format: Literal["json", "csv"] = "json",
    ):
        return Response(
            dashboard.report(owner, window, project_id, format),
            media_type="application/json" if format == "json" else "text/csv",
            headers={"Content-Disposition": f'attachment; filename="revertguard-report.{format}"'},
        )
