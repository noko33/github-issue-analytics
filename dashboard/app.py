from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


@st.cache_data
def load_csv(name: str, subdir: str = "results/tables") -> pd.DataFrame:
    path = PROJECT_ROOT / subdir / name
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path)
    for column in ["week_start", "created_at", "closed_at"]:
        if column in frame.columns:
            frame[column] = pd.to_datetime(frame[column], utc=True, errors="coerce")
    return frame


repo_weekly = load_csv("weekly_repo_metrics.csv")
label_weekly = load_csv("weekly_label_metrics.csv")
anomalies = load_csv("anomaly_weeks.csv")
drilldown = load_csv("anomaly_drilldown.csv")
label_contrib = load_csv("anomaly_label_contributions.csv")
bucket_contrib = load_csv("anomaly_comment_bucket_contributions.csv")
issues = load_csv("issues.csv", "data/processed")
tests = load_csv("statistical_tests.csv")
quality = load_csv("data_quality_checks.csv")
scope = load_csv("data_scope_summary.csv")
top_slow = load_csv("top_slow_issues.csv")

st.set_page_config(page_title="GitHub Issue Analytics", layout="wide")
st.title("GitHub Issue Analytics")

if repo_weekly.empty or issues.empty:
    st.warning("No processed results found. Run `python -u run_pipeline.py --skip-fetch` first.")
    st.stop()

if not scope.empty:
    row = scope.iloc[0]
    st.info(
        "分析样本：在 "
        f"{row['configured_start_date']} 至 {row['configured_end_date']} 创建的 Issue；"
        f"生命周期观察截止至 {row['actual_max_closed_at']}。"
        "Backlog 仅指该 2025 创建 cohort 中仍未关闭的 Issue，不代表仓库全部历史积压。"
    )

repos = sorted(repo_weekly["repo_full_name"].dropna().unique())
selected_repo = st.sidebar.selectbox("Repository", repos, index=0)
compare_repos = st.sidebar.multiselect("Compare repositories", repos, default=[selected_repo])
selected_repos = compare_repos or [selected_repo]

date_min = repo_weekly["week_start"].min().date()
date_max = repo_weekly["week_start"].max().date()
selected_dates = st.sidebar.date_input("Week range", (date_min, date_max))

filtered_repo_weekly = repo_weekly[repo_weekly["repo_full_name"].isin(selected_repos)].copy()
filtered_label_weekly = label_weekly[label_weekly["repo_full_name"].isin(selected_repos)].copy()
filtered_issues = issues[issues["repo_full_name"].isin(selected_repos)].copy()
if len(selected_dates) == 2:
    start, end = selected_dates
    filtered_repo_weekly = filtered_repo_weekly[
        (filtered_repo_weekly["week_start"].dt.date >= start)
        & (filtered_repo_weekly["week_start"].dt.date <= end)
    ]
    filtered_label_weekly = filtered_label_weekly[
        (filtered_label_weekly["week_start"].dt.date >= start)
        & (filtered_label_weekly["week_start"].dt.date <= end)
    ]
    filtered_issues = filtered_issues[
        (filtered_issues["created_at"].dt.date >= start)
        & (filtered_issues["created_at"].dt.date <= end)
    ]

overview, anomaly_tab, drill_tab, lifecycle_tab, quality_tab = st.tabs(
    ["Overview", "Anomaly Monitor", "Drill-down", "Issue Lifecycle", "Quality"]
)

with overview:
    latest_backlog = (
        filtered_repo_weekly.sort_values("week_start")
        .groupby("repo_full_name")["backlog_count"]
        .last()
        .sum()
    )
    closed = filtered_issues.dropna(subset=["close_hours"])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Created", int(filtered_repo_weekly["created_count"].sum()))
    c2.metric("Closed", int(filtered_repo_weekly["closed_count"].sum()))
    c3.metric("Latest cohort backlog", int(latest_backlog))
    c4.metric("P90 close hours", f"{closed['close_hours'].quantile(0.9):.1f}" if not closed.empty else "NA")

    metric_view = st.radio(
        "Metric view",
        ["Issue flow", "Backlog", "Close duration"],
        horizontal=True,
    )
    if metric_view == "Issue flow":
        plot_frame = filtered_repo_weekly.melt(
            id_vars=["repo_full_name", "week_start"],
            value_vars=["created_count", "closed_count"],
            var_name="metric",
            value_name="value",
        )
        fig = px.line(
            plot_frame,
            x="week_start",
            y="value",
            color="repo_full_name",
            line_dash="metric",
            title=f"Weekly issue inflow and closure — {', '.join(selected_repos)}",
        )
    elif metric_view == "Backlog":
        fig = px.line(
            filtered_repo_weekly,
            x="week_start",
            y="backlog_count",
            color="repo_full_name",
            title="2025-created Issue cohort backlog over observation period",
        )
    else:
        plot_frame = filtered_repo_weekly[
            filtered_repo_weekly["closed_issue_count"] >= 10
        ].melt(
            id_vars=["repo_full_name", "week_start"],
            value_vars=["p50_close_hours", "p90_close_hours"],
            var_name="metric",
            value_name="value",
        )
        fig = px.line(
            plot_frame,
            x="week_start",
            y="value",
            color="repo_full_name",
            line_dash="metric",
            title="Weekly P50/P90 close duration — weeks with >=10 closures",
        )
    st.plotly_chart(fig, use_container_width=True)

with anomaly_tab:
    filtered_anomalies = anomalies[anomalies["repo_full_name"].isin(selected_repos)].copy()
    st.dataframe(filtered_anomalies.sort_values("week_start", ascending=False), use_container_width=True)
    anomalous = filtered_anomalies[filtered_anomalies["is_anomaly"] == True]
    if anomalous.empty:
        st.info("No anomaly rows under the current filters.")
    else:
        st.plotly_chart(
            px.scatter(
                anomalous,
                x="week_start",
                y="metric_value",
                color="metric_name",
                symbol="repo_full_name",
                hover_data=["robust_z", "sample_size", "status"],
                title="Repository-level anomaly weeks",
            ),
            use_container_width=True,
        )

with drill_tab:
    anomaly_options = anomalies[anomalies["is_anomaly"] == True].copy()
    if anomaly_options.empty:
        st.info("No anomaly weeks detected. Drill-down tables will populate when anomalies exist.")
    else:
        anomaly_options["selector"] = (
            anomaly_options["repo_full_name"]
            + " | "
            + anomaly_options["metric_name"]
            + " | "
            + anomaly_options["week"]
        )
        selected = st.selectbox("Select anomaly", anomaly_options["selector"].tolist())
        selected_row = anomaly_options[anomaly_options["selector"] == selected].iloc[0]
        detail = drilldown[
            (drilldown["repo_full_name"] == selected_row["repo_full_name"])
            & (drilldown["metric_name"] == selected_row["metric_name"])
            & (drilldown["week"] == selected_row["week"])
        ]
        if not detail.empty:
            row = detail.iloc[0]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Current value", f"{row['metric_value']:.1f}")
            c2.metric("8-week baseline", f"{row['baseline']:.1f}")
            c3.metric("Robust Z", f"{row['robust_z']:.2f}")
            c4.metric("Delta", f"{row['delta_vs_baseline']:.1f}")
            st.write(row["description"])

        label_rows = label_contrib[
            (label_contrib["repo_full_name"] == selected_row["repo_full_name"])
            & (label_contrib["metric_name"] == selected_row["metric_name"])
            & (label_contrib["week"] == selected_row["week"])
        ].sort_values("created_delta", ascending=False)
        bucket_rows = bucket_contrib[
            (bucket_contrib["repo_full_name"] == selected_row["repo_full_name"])
            & (bucket_contrib["metric_name"] == selected_row["metric_name"])
            & (bucket_contrib["week"] == selected_row["week"])
        ].sort_values("created_delta", ascending=False)
        st.subheader("Label contribution")
        st.dataframe(label_rows, use_container_width=True)
        st.subheader("Comments bucket contribution")
        st.dataframe(bucket_rows, use_container_width=True)

with lifecycle_tab:
    closed = filtered_issues.dropna(subset=["close_hours"]).copy()
    if closed.empty:
        st.info("No closed issues under the current filters.")
    else:
        p50 = closed["close_hours"].median()
        p90 = closed["close_hours"].quantile(0.9)
        p95 = closed["close_hours"].quantile(0.95)
        fig = px.histogram(
            closed,
            x="close_hours",
            color="repo_full_name",
            nbins=60,
            log_y=True,
            title="Close duration distribution with long-tail handling",
        )
        fig.update_xaxes(type="log", title="close_hours (log scale)")
        for value, label in [(p50, "P50"), (p90, "P90"), (p95, "P95")]:
            fig.add_vline(x=value, line_dash="dash", annotation_text=label)
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(
            top_slow[top_slow["repo_full_name"].isin(selected_repos)].head(20),
            use_container_width=True,
        )

with quality_tab:
    st.subheader("Quality summary")
    if not quality.empty:
        lookup = quality.set_index("check_name")["metric_value"].to_dict()
        unique_ok = int(lookup.get("unique_issue_key", 0)) == 1
        pr_ok = int(lookup.get("pull_requests_filtered", 0)) == 1
        negative_close = int(lookup.get("negative_close_hours", 0))
        missing_label = float(lookup.get("missing_label_rate", 0))
        comment_rows = int(scope.iloc[0]["comment_rows_available"]) if not scope.empty else 0
        st.write(("OK" if unique_ok else "FAIL") + " unique issue key")
        st.write(("OK" if pr_ok else "FAIL") + " Pull Requests filtered")
        st.write(("OK" if negative_close == 0 else "FAIL") + f" negative close duration = {negative_close}")
        st.write(("WARN" if missing_label > 0 else "OK") + f" missing label rate = {missing_label:.2%}")
        st.write(f"INFO comment metadata rows available in raw data = {comment_rows}")
    st.subheader("Quality details")
    st.dataframe(quality, use_container_width=True)
    st.subheader("Statistical tests")
    st.dataframe(tests, use_container_width=True)
