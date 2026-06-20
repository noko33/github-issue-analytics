# GitHub 开源项目 Issue 生命周期与维护负载异常诊断
## 今日完成版（MVP）实施说明

> **项目定位**：基于 GitHub 公开 Issue 数据，分析开源 Java 项目的 Issue 流入、关闭、积压和响应效率；使用异常检测与维度下钻识别“哪些仓库 / 哪类 Issue / 哪段时间”与维护负载异常相关。  
> **注意表述**：本项目做的是**异常归因下钻与关联因素分析**，不声称证明严格因果关系。  
> **目标**：今天完成一个可运行、可截图、可写进简历的 MVP；不要为了堆技术而加入 Spark、Kafka、Airflow、复杂深度学习或自动化调度。

---

## 0. 你需要先决定的内容

下面带 `【你决定】` 的地方需要你确认；如果今天想快速完成，直接采用推荐默认值。

| 决策项 | 推荐默认值 | 你可改成 |
|---|---|---|
| 项目仓库名 | `github-issue-analytics` | 任意英文仓库名 |
| 分析对象 | `spring-projects/spring-boot`、`mybatis/mybatis-3`、`apache/dubbo` | 换成 2–3 个同一技术生态的公开仓库 |
| 时间范围 | `2024-01-01` 至 `2025-12-31` | 近 12–24 个月；不要含未结束的 2026 年 |
| API | GitHub REST API | GraphQL API；今天不推荐切换 |
| 数据库存储 | **SQLite（推荐今天使用）** | MySQL 8；若你已能快速启动 Docker/MySQL |
| Dashboard | **Streamlit（推荐今天使用）** | Tableau；只有你今天能手动完成 Dashboard 时才选 |
| 标签标准化 | Bug / Feature / Documentation / Question / Other | 可自行增加 Security、Performance 等 |
| 数据范围 | Issue、标签、评论元数据；不保存评论正文 | 可增加 milestone、release 信息（第二阶段） |
| 异常阈值 | Robust Z-score `|z| >= 3.5` | `>= 3.0` 或按分位数阈值 |
| 维护者首响定义 | 评论作者 `author_association` 属于 `OWNER/MEMBER/COLLABORATOR` | 只用 `OWNER/MEMBER`，视数据情况调整 |

### 今日推荐的最终选择

```text
3 个 Java 生态仓库
2024-01-01 到 2025-12-31
GitHub REST API
SQLite
Streamlit
按周聚合
Robust Z-score 异常检测
标签 / 仓库 / 首次维护者回复 三层下钻
```

---

## 1. 项目目标与业务问题

### 项目名称

```text
GitHub 开源项目 Issue 生命周期与维护负载异常诊断
```

### 业务问题

1. 哪些仓库在某些周出现 Issue 新增量上升、关闭量下降或积压增加？
2. 哪些仓库 / 标签类型的 Issue 关闭变慢？
3. 异常主要集中在 Bug、Feature、Documentation、Question 还是其他类别？
4. 首次维护者回复是否与 Issue 关闭时长存在显著关联？
5. 如何将异常周拆解为具体仓库、标签和交互行为，为 Issue 分流和维护资源安排提供建议？

### 项目边界

- 仅分析**公开 GitHub Issue 元数据**。
- GitHub Issue API 会混入 Pull Request；必须过滤带 `pull_request` 字段的记录。
- 不保存评论正文，只保存评论时间和作者身份等元数据。
- 不把统计关联写成因果结论。
- 不做实时生产告警、自动定时任务、NLP 评论文本分类或复杂预测模型。

---

## 2. 技术栈

### 必须使用

```text
Python 3.11+
GitHub REST API
requests 或 httpx
python-dotenv
tenacity
pandas
NumPy
SQLite + SQLAlchemy
SQL（CTE、窗口函数、条件聚合）
SciPy / statsmodels
Streamlit
Plotly
pytest
Git
```

### 可选，不是今天 MVP 必须项

```text
MySQL 8 + Docker Compose
Tableau
GitHub GraphQL API
release / milestone 数据
线性回归
自动化更新
```

---

## 3. 数据采集设计

### 3.1 环境变量

创建 `.env.example`：

```env
GITHUB_TOKEN=your_github_personal_access_token
START_DATE=2024-01-01T00:00:00Z
END_DATE=2025-12-31T23:59:59Z
```

要求：

- `.env` 必须加入 `.gitignore`。
- 不得把 Token 写进代码、README 或 Git 历史。
- 代码应在未配置 Token 时给出清楚报错，而不是静默失败。

### 3.2 抓取字段

#### repositories

```text
repo_full_name
repo_owner
repo_name
language
fetched_at
```

#### issues

```text
repo_full_name
issue_number
issue_id
title
state
created_at
closed_at
comments_count
author_association
is_pull_request
```

#### issue_labels

```text
repo_full_name
issue_number
label_name
label_group
```

#### issue_comments（只保存元数据）

```text
repo_full_name
issue_number
comment_id
created_at
author_association
```

### 3.3 抓取规则

1. 使用 GitHub REST API 获取 Issue。
2. 只保留创建时间落在时间范围内的 Issue。
3. 过滤任何包含 `pull_request` 字段的记录。
4. 分页抓取；每页最多 100 条。
5. 使用指数退避重试，处理网络波动、403/429 限流、5xx。
6. 保存原始 JSON 到 `data/raw/`，方便复现。
7. 对每个 Issue 拉取评论元数据；不要拉取或展示评论正文。
8. 记录抓取日志：仓库、抓取数量、过滤 PR 数量、失败请求数、时间范围。

---

## 4. 标签标准化

不同仓库的标签命名不同，因此必须建立映射，而不是直接把原始标签混在一起。

| 原始标签关键词（忽略大小写） | 规范类别 |
|---|---|
| `bug`, `defect`, `type/bug` | Bug |
| `feature`, `enhancement`, `proposal` | Feature |
| `doc`, `documentation`, `docs` | Documentation |
| `question`, `support`, `help wanted` | Question |
| 其他 / 无标签 | Other |

规则：

- 一条 Issue 若有多个标签，优先级为 `Bug > Feature > Documentation > Question > Other`。
- 保留原始标签，另生成 `label_group`。
- 在 README 中说明标签映射可能造成跨仓库比较偏差。

---

## 5. 指标体系

所有核心指标按**周**、**仓库**、**标签类别**计算。

### 5.1 流入与关闭

```text
created_count = 当周创建 Issue 数
closed_count = 当周关闭 Issue 数
net_flow = created_count - closed_count
backlog_count = 截止周末仍未关闭的 Issue 数
```

### 5.2 生命周期

```text
close_hours = closed_at - created_at
```

需要输出：

```text
P50 关闭时长
P90 关闭时长
平均关闭时长（仅作辅助）
超过 14 天关闭的占比
超过 30 天仍未关闭的长期积压占比
```

### 5.3 首次维护者回复

维护侧身份默认包括：

```text
OWNER
MEMBER
COLLABORATOR
```

定义：

```text
first_maintainer_response_hours
= 第一条维护者评论时间 - Issue 创建时间
```

衍生字段：

```text
has_maintainer_response
has_response_within_48h
```

注意：

- 没有维护者评论的 Issue 保持缺失值，不要硬填 0。
- 只有在 Issue 创建后发生的维护者评论才算首次回复。

### 5.4 长期积压

```text
long_backlog = 当前仍未关闭且 issue_age_days > 30
```

---

## 6. 数据质量检查

必须实现并在 README / 结果中展示检查结果：

```text
1. Issue 主键（repo_full_name + issue_number）唯一
2. 不包含 Pull Request
3. created_at、closed_at 均统一为 UTC
4. close_hours 不允许为负
5. 标签缺失率
6. 评论元数据缺失率
7. 每个仓库、每个月的 Issue 数量
8. 抓取失败 / 重试次数
```

如果 API 数据不足、某仓库标签过少或抓取失败，必须记录并在结果中说明；不能伪造或补造数据。

---

## 7. SQL 分析要求

### 建表文件

`sql/create_tables.sql`

至少包含：

```sql
repositories
issues
issue_labels
issue_comments
```

### 分析文件

`sql/analysis_queries.sql`

至少实现以下查询：

1. 每周每仓库的新建量、关闭量、净流入量。
2. 每周每仓库的累计 Backlog。
3. 每个仓库 / 标签类别的 P50、P90 关闭时长。
4. 每个仓库 / 标签类别的长期积压 Issue 数和占比。
5. 有 / 无维护者首响的关闭时长比较。
6. 异常周按仓库、标签类别拆分的贡献表。
7. 每个仓库中关闭时长最长的 Top 20 Issue（只展示 issue number、创建时间、关闭时间、标签类别、时长；不需要正文）。

尽量使用：

```text
CTE
窗口函数
CASE WHEN
条件聚合
日期截断
```

---

## 8. 异常检测设计

### 8.1 监控指标

对每个仓库的以下周度指标检测异常：

```text
created_count
backlog_count
p90_close_hours
median_first_maintainer_response_hours
```

### 8.2 方法

使用滚动窗口 Robust Z-score：

```text
baseline = 过去 8 周（不含当前周）的中位数
MAD = 过去 8 周（不含当前周）指标的中位数绝对偏差
robust_z = 0.6745 * (current_value - baseline) / MAD
```

判定：

```text
abs(robust_z) >= 3.5 -> 异常
```

实现细节：

- 当 MAD 为 0 或样本不足 8 周时，标记为 `insufficient_history`，不要强行判异常。
- 对关闭时长和首响时长可以先做 `log1p`，降低极端长尾影响。
- 输出 `results/tables/anomaly_weeks.csv`。

---

## 9. 异常下钻与关联因素分析

对于每个异常周，输出以下下钻表：

### 9.1 Backlog 异常

```text
按仓库拆分
按标签类别拆分
当周新增量 vs 过去 8 周基线
当周关闭量 vs 过去 8 周基线
净流入变化
```

### 9.2 P90 关闭时长异常

```text
按标签类别比较 P50 / P90 关闭时长
按是否有维护者首响比较
按评论数区间（0、1–3、4+）比较
```

### 9.3 输出口径

每个异常都必须生成一句**基于数据的描述**，例如：

```text
“2025-W18 中，仓库 A 的 Backlog 超过滚动基线；
增量主要来自 Bug 类 Issue 的创建量增加，同时 Bug 类关闭量低于基线。”
```

不要写：

```text
“某发布版本导致 Bug 增加”
“维护者资源不足导致积压”
```

除非数据只支持“关联 / 集中于 / 同期出现”，不能写成确定因果。

---

## 10. 统计分析（今天完成基础版）

### 必须完成

1. 关闭时长分布图（对数坐标或 `log1p` 处理）。
2. Bug / Feature / Documentation / Question 的关闭时长比较。
3. 有维护者首响 vs 无维护者首响的关闭时长比较。
4. 输出 p-value、样本量、效应方向和说明。

### 推荐方法

```text
多组比较：Kruskal-Wallis
两组比较：Mann-Whitney U
```

原因：Issue 关闭时长通常明显右偏，非参数检验更稳。

### 可选

```text
OLS 回归：
log1p(close_hours)
~ label_group + comments_count + has_maintainer_response + repository
```

若加入回归，必须输出残差检查图，并明确说明其为关联分析。

---

## 11. Dashboard（今日 MVP：Streamlit）

创建 `dashboard/app.py`，至少包含四个页面或标签页：

### Overview

```text
仓库筛选器
时间范围筛选器
新增量、关闭量、Backlog、P50/P90 关闭时长 KPI
周度流入 / 关闭 / 积压趋势图
```

### Anomaly Monitor

```text
异常周表
指标趋势图
异常点标记
异常说明文本
```

### Drill-down

```text
仓库、标签、时间筛选
标签类别堆叠图
关闭时长箱线图
评论数区间对比
```

### Issue Lifecycle

```text
关闭时长分布
首响时长分布
长期积压 Issue 列表
```

要求：

- 图表使用 Plotly。
- 所有筛选器必须实际生效。
- 读取 `data/processed/` 或 SQLite，不要在页面加载时重新抓 API。
- Streamlit 页面必须能本地运行，并保留至少 2 张截图在 `results/figures/`。

---

## 12. 推荐项目结构

```text
github-issue-analytics/
├── data/
│   ├── raw/
│   └── processed/
├── src/
│   ├── config.py
│   ├── fetch_github_data.py
│   ├── normalize_data.py
│   ├── build_database.py
│   ├── build_metrics.py
│   ├── detect_anomalies.py
│   ├── drilldown_analysis.py
│   └── statistical_tests.py
├── sql/
│   ├── create_tables.sql
│   └── analysis_queries.sql
├── dashboard/
│   └── app.py
├── notebooks/
│   └── eda_and_statistics.ipynb
├── results/
│   ├── figures/
│   └── tables/
├── tests/
│   ├── test_normalize_data.py
│   ├── test_metrics.py
│   └── test_anomaly_detection.py
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
└── run_pipeline.py
```

---

## 13. 今日执行顺序

### 第一步：初始化与采集

```text
创建仓库结构
创建 GitHub Token
配置 .env
抓取 3 个仓库 2024–2025 的 Issue、标签、评论元数据
保存 raw JSON
```

### 第二步：清洗与数据库

```text
过滤 PR
统一 UTC 时间
标签标准化
计算首次维护者回复
写入 SQLite
运行数据质量检查
```

### 第三步：指标、异常与统计

```text
按周聚合
生成 Backlog 和 P50/P90
执行 Robust Z-score
输出异常周和下钻表
执行基础统计检验
```

### 第四步：展示与文档

```text
完成 Streamlit 页面
导出 CSV 和图片
更新 README
补 requirements.txt
运行 pytest
截图并检查项目可复现性
```

---

## 14. 验收标准

今天结束前必须满足：

```text
[ ] python run_pipeline.py 可从原始数据生成处理数据、指标与结果表
[ ] streamlit run dashboard/app.py 可打开 Dashboard
[ ] 至少抓取并分析 2 个仓库；3 个为目标
[ ] 已过滤 Pull Request
[ ] 有 SQLite 数据库与 SQL 脚本
[ ] 有周度新增 / 关闭 / Backlog 指标
[ ] 有 P50/P90 关闭时长
[ ] 有至少一种异常检测结果
[ ] 有按仓库和标签的异常下钻表
[ ] 有统计检验结果
[ ] README 写明数据来源、方法、限制与运行方式
[ ] Token 没有被提交到 Git
[ ] README 和简历不包含虚构数字或未运行的功能
```

### 可放到第二阶段的内容

```text
[ ] MySQL / Docker Compose
[ ] Tableau Dashboard
[ ] 版本发布窗口分析
[ ] 重开率
[ ] 自动更新
[ ] 回归与残差分析
[ ] 更完整的数据质量告警
```

---

## 15. README 必须包含的章节

```text
Project Goal
Business Questions
Data Source and Scope
Data Model
Metric Definitions
Data Quality Checks
Anomaly Detection Method
Drill-down Method
Statistical Tests
Dashboard
Key Findings
Limitations
How to Run
Project Structure
Resume Highlights
```

### README 限制说明

必须明确：

```text
- 数据来自公开 GitHub API。
- GitHub Issue 标签存在跨仓库命名不一致问题。
- 首次维护者回复由 author_association 近似识别，可能不完全等同于实际维护者。
- 异常下钻识别的是统计关联和贡献来源，不构成因果证明。
- 仅分析指定时间范围和指定仓库，不代表所有开源项目。
```

---

## 16. 给 Codex 的执行指令

```text
请严格按照本 README/实施说明完成 github-issue-analytics 项目的 MVP。

先阅读整个文档，然后：
1. 先创建完整目录结构、requirements.txt、.env.example、.gitignore 和 README 骨架。
2. 采用 Python + GitHub REST API + SQLite + pandas + SciPy/statsmodels + Streamlit + Plotly。
3. 默认分析仓库为：
   - spring-projects/spring-boot
   - mybatis/mybatis-3
   - apache/dubbo
   默认时间范围为 2024-01-01 至 2025-12-31。
4. 所有 GitHub Token 仅从 .env 读取；不得提交 Token。
5. Issues API 返回的 Pull Request 必须过滤。
6. 原始评论正文不要保存；只保存评论时间和 author_association 等元数据。
7. 先实现可运行 MVP：抓取、清洗、SQLite、SQL、周度指标、Robust Z-score、标签/仓库下钻、基础统计检验和 Streamlit。
8. 不要伪造任何数据、指标或结论；当 API 拉取失败或数据不足时，要记录失败原因并给出可操作报错。
9. 每个关键计算写清楚函数注释和类型提示；关键逻辑至少写 pytest。
10. 最后执行项目，生成 results/tables 和 results/figures，更新 README 的运行命令与方法说明。
11. 在最终回复中列出：新增/修改文件、运行命令、已完成能力、未完成能力、需要我手动提供的 GitHub Token。
```

---

## 17. 完成后可用的简历描述（仅在项目实际跑通后使用）

```latex
\entry
{GitHub 开源项目 Issue 生命周期与维护负载异常诊断}
{美国伊利诺伊州香槟}
{github.com/noko33/github-issue-analytics}
{2026年06月 -- 2026年07月}

\begin{tightitem}
\item[\textbullet] 基于 GitHub REST API 抓取多个 Java 开源仓库的 Issue、标签与评论元数据，构建周度新增量、关闭量、积压量、P50/P90 关闭时长和首次维护者回复时长等研发效能指标。
\item[\textbullet] 使用 SQL 与 Python 完成 Issue、标签和评论数据关联及指标聚合，按仓库、Issue 类型和评论密度拆解长期积压与关闭变慢的异常贡献来源。
\item[\textbullet] 基于滚动中位数与 Robust Z-score 检测周度积压和关闭时长异常，并结合非参数检验比较不同 Issue 类型及回复行为下的生命周期差异。
\item[\textbullet] 使用 Streamlit 构建维护效率 Dashboard，展示 Issue 流入/关闭趋势、响应 SLA、长期积压分布和异常下钻结果，为 Issue 分流与维护资源安排提供参考。
\end{tightitem}
```
