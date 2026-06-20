from __future__ import annotations

import argparse
import sys

from src.build_database import build_database
from src.build_metrics import (
    build_issue_lifecycle_tables,
    build_weekly_label_metrics,
    build_weekly_repo_metrics,
)
from src.config import load_settings
from src.data_scope import build_data_scope_summary
from src.detect_anomalies import detect_anomalies
from src.drilldown_analysis import build_anomaly_drilldowns
from src.fetch_github_data import fetch_all
from src.generate_project_summary import generate_project_summary
from src.normalize_data import run_normalization, run_quality_checks
from src.run_sql_analysis import run_sql_analysis
from src.statistical_tests import run_statistical_tests
from src.visualize import export_figures


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the GitHub Issue Analytics MVP pipeline.")
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Use existing raw JSON files in data/raw instead of calling the GitHub API.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        settings = load_settings(require_token=not args.skip_fetch)
        if not args.skip_fetch:
            fetch_all(settings)

        frames = run_normalization(settings)
        build_data_scope_summary(frames, settings)
        quality_checks = run_quality_checks(frames)
        quality_checks.to_csv(settings.results_tables_dir / "data_quality_checks.csv", index=False)
        print("Building SQLite database...", flush=True)
        build_database(frames, settings)
        weekly_label_metrics = build_weekly_label_metrics(frames, settings)
        weekly_repo_metrics = build_weekly_repo_metrics(frames, settings)
        build_issue_lifecycle_tables(frames, settings)
        run_sql_analysis(frames, weekly_repo_metrics, settings)
        print("Detecting anomalies...", flush=True)
        anomalies = detect_anomalies(weekly_repo_metrics, settings)
        build_anomaly_drilldowns(anomalies, weekly_repo_metrics, weekly_label_metrics, settings)
        statistical_tests = run_statistical_tests(frames, settings)
        export_figures(frames, weekly_repo_metrics, settings)
        generate_project_summary(frames, weekly_repo_metrics, anomalies, statistical_tests, settings)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Pipeline failed: {exc}", file=sys.stderr)
        sys.exit(1)

    print("Pipeline complete.", flush=True)
    print(f"SQLite database: {settings.database_path}", flush=True)
    print(f"Tables and results: {settings.results_tables_dir}", flush=True)
    print(f"Figures: {settings.results_figures_dir}", flush=True)


if __name__ == "__main__":
    main()
