from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


@st.cache_data
def load_csv(name: str) -> pd.DataFrame:
    path = PROJECT_ROOT / "results" / "tables" / name
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path)
    for column in ["week_start", "created_at", "closed_at"]:
        if column in frame.columns:
            frame[column] = pd.to_datetime(frame[column], utc=True, errors="coerce")
    return frame


@st.cache_data
def load_processed(name: str) -> pd.DataFrame:
    path = PROJECT_ROOT / "data" / "processed" / name
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path)
    for column in ["created_at", "closed_at", "created_week", "closed_week"]:
        if column in frame.columns:
            frame[column] = pd.to_datetime(frame[column], utc=True, errors="coerce")
    return frame


weekly = load_csv("weekly_metrics.csv")
anomalies = load_csv("anomaly_weeks.csv")
drilldown = load_csv("anomaly_drilldown.csv")
issues = load_processed("issues.csv")
tests = load_csv("statistical_tests.csv")
quality = load_csv("data_quality_checks.csv")

st.set_page_config(page_title="GitHub Issue Analytics", layout="wide")
st.title("GitHub Issue Analytics")

if weekly.empty or issues.empty:
    st.warning("No processed results found. Run `python run_pipeline.py` first.")
    st.stop()

repos = sorted(weekly["repo_full_name"].dropna().unique())
labels = sorted(weekly["label_group"].dropna().unique())
selected_repos = st.sidebar.multiselect("Repositories", repos, default=repos)
selected_labels = st.sidebar.multiselect("Label groups", labels, default=labels)
date_min = weekly["week_start"].min().date()
date_max = weekly["week_start"].max().date()
selected_dates = st.sidebar.date_input("Week range", (date_min, date_max))

filtered_weekly = weekly[
    weekly["repo_full_name"].isin(selected_repos)
    & weekly["label_group"].isin(selected_labels)
].copy()
filtered_issues = issues[
    issues["repo_full_name"].isin(selected_repos)
    & issues["label_group"].isin(selected_labels)
].copy()
if len(selected_dates) == 2:
    start, end = selected_dates
    filtered_weekly = filtered_weekly[
        (filtered_weekly["week_start"].dt.date >= start)
        & (filtered_weekly["week_start"].dt.date <= end)
    ]
    filtered_issues = filtered_issues[
        (filtered_issues["created_at"].dt.date >= start)
        & (filtered_issues["created_at"].dt.date <= end)
    ]

overview, anomaly_tab, drill_tab, lifecycle_tab, quality_tab = st.tabs(
    ["Overview", "Anomaly Monitor", "Drill-down", "Issue Lifecycle", "Quality"]
)

with overview:
    created_total = int(filtered_weekly["created_count"].sum())
    closed_total = int(filtered_weekly["closed_count"].sum())
    backlog_latest = (
        filtered_weekly.sort_values("week_start")
        .groupby("repo_full_name")["backlog_count"]
        .last()
        .sum()
    )
    closed = filtered_issues.dropna(subset=["close_hours"])
    p50 = closed["close_hours"].median() if not closed.empty else None
    p90 = closed["close_hours"].quantile(0.9) if not closed.empty else None
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Created", created_total)
    c2.metric("Closed", closed_total)
    c3.metric("Latest backlog", int(backlog_latest))
    c4.metric("P50 close hours", f"{p50:.1f}" if p50 is not None else "NA")
    c5.metric("P90 close hours", f"{p90:.1f}" if p90 is not None else "NA")

    trend = (
        filtered_weekly.groupby(["repo_full_name", "week_start"], as_index=False)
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
    st.plotly_chart(
        px.line(trend, x="week_start", y="value", color="repo_full_name", line_dash="metric"),
        use_container_width=True,
    )

with anomaly_tab:
    filtered_anomalies = anomalies[
        anomalies["repo_full_name"].isin(selected_repos)
        & anomalies["label_group"].isin(selected_labels)
    ].copy()
    st.dataframe(filtered_anomalies.sort_values("week_start", ascending=False), use_container_width=True)
    anomalous = filtered_anomalies[filtered_anomalies["is_anomaly"] == True]
    if not anomalous.empty:
        st.plotly_chart(
            px.scatter(
                anomalous,
                x="week_start",
                y="metric_value",
                color="metric_name",
                symbol="repo_full_name",
                hover_data=["label_group", "robust_z", "status"],
            ),
            use_container_width=True,
        )
    else:
        st.info("No anomaly rows under the current filters.")

with drill_tab:
    filtered_drilldown = drilldown[
        drilldown["repo_full_name"].isin(selected_repos)
        & drilldown["label_group"].isin(selected_labels)
    ].copy()
    st.dataframe(filtered_drilldown, use_container_width=True)
    if "description" in filtered_drilldown.columns:
        for description in filtered_drilldown["description"].dropna().head(10):
            st.write(description)
    label_counts = (
        filtered_issues.groupby(["repo_full_name", "label_group"], as_index=False)
        .size()
        .rename(columns={"size": "issue_count"})
    )
    st.plotly_chart(
        px.bar(label_counts, x="repo_full_name", y="issue_count", color="label_group"),
        use_container_width=True,
    )

with lifecycle_tab:
    closed = filtered_issues.dropna(subset=["close_hours"])
    if not closed.empty:
        st.plotly_chart(
            px.histogram(closed, x="close_hours", color="repo_full_name", log_y=True, nbins=60),
            use_container_width=True,
        )
        st.plotly_chart(
            px.box(closed, x="label_group", y="close_hours", color="repo_full_name", log_y=True),
            use_container_width=True,
        )
    response = filtered_issues.dropna(subset=["first_maintainer_response_hours"])
    if not response.empty:
        st.plotly_chart(
            px.histogram(
                response,
                x="first_maintainer_response_hours",
                color="repo_full_name",
                log_y=True,
                nbins=50,
            ),
            use_container_width=True,
        )
    long_backlog = filtered_issues[filtered_issues["long_backlog"] == True]
    st.dataframe(
        long_backlog[
            ["repo_full_name", "issue_number", "created_at", "label_group", "comments_count"]
        ].head(200),
        use_container_width=True,
    )

with quality_tab:
    st.subheader("Data Quality Checks")
    st.dataframe(quality, use_container_width=True)
    st.subheader("Statistical Tests")
    st.dataframe(tests, use_container_width=True)
