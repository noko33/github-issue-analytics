from __future__ import annotations

import pandas as pd
import plotly.express as px

from src.config import Settings


def export_figures(frames: dict[str, pd.DataFrame], weekly_metrics: pd.DataFrame, settings: Settings) -> None:
    issues = frames["issues"].copy()
    closed = issues.dropna(subset=["close_hours"])
    if not closed.empty:
        fig = px.histogram(
            closed,
            x="close_hours",
            color="repo_full_name",
            log_y=True,
            nbins=60,
            title="Closed Issue Duration Distribution",
        )
        fig.write_html(settings.results_figures_dir / "close_hours_distribution.html")

        box = px.box(
            closed,
            x="label_group",
            y="close_hours",
            color="repo_full_name",
            points=False,
            title="Close Hours by Label Group",
        )
        box.update_yaxes(type="log")
        box.write_html(settings.results_figures_dir / "close_hours_by_label_group.html")

    trend = (
        weekly_metrics.groupby(["repo_full_name", "week_start"], as_index=False)
        .agg(
            created_count=("created_count", "sum"),
            closed_count=("closed_count", "sum"),
            backlog_count=("backlog_count", "sum"),
        )
        .melt(
            id_vars=["repo_full_name", "week_start"],
            value_vars=["created_count", "closed_count", "backlog_count"],
            var_name="metric",
            value_name="value",
        )
    )
    if not trend.empty:
        fig = px.line(
            trend,
            x="week_start",
            y="value",
            color="repo_full_name",
            line_dash="metric",
            title="Weekly Issue Flow and Backlog",
        )
        fig.write_html(settings.results_figures_dir / "weekly_issue_flow.html")
