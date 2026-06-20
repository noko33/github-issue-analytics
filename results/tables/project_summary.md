# Project Summary

## 1. Data Scope and Sample Size

- Configured created-at window: 2024-01-01T00:00:00+00:00 to 2025-12-31T23:59:59+00:00
- Actual created-at range: 2025-01-02T05:33:11+00:00 to 2025-12-31T16:13:21+00:00
- Lifecycle observation latest close: 2026-03-31T07:54:56+00:00
- Repositories: mybatis/mybatis-3,spring-projects/spring-boot
- Issues: 4288; closed: 4201; open cohort backlog: 87
- Pull requests filtered during fetch: 843
- Comment metadata rows available in raw data: 0

## 2. Repository Totals

- mybatis/mybatis-3: created 40, closed 24, cohort backlog 16
- spring-projects/spring-boot: created 4248, closed 4177, cohort backlog 71

## 3. Close Duration

- mybatis/mybatis-3: P50 25.7 hours, P90 783.7 hours
- spring-projects/spring-boot: P50 1.0 hours, P90 291.5 hours

## 4. Anomalies

8 anomaly rows detected. Strongest: spring-projects/spring-boot 2025-W32 p90_close_hours robust_z=-5.13.

## 5. Label Close-Duration Test

Kruskal-Wallis p-value=1.684e-93; lowest median: Documentation=0.04h; highest median: Feature=248.68h

## 6. Data Limitations

- Backlog is cohort backlog for issues created in 2025, not full repository historical backlog.
- Comment bodies are not stored. Existing raw comment metadata may be present only if an earlier fetch collected it.
- Anomaly drill-down describes associations and contribution patterns, not strict causality.
