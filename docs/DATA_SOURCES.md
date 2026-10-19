# 数据来源

## 结论

- 流水线（`run_data_pipeline.py` 及之后所有阶段）**不联网**，只读本地文件。
- 原始数据是 Austin 开放数据平台（Socrata）上的 4 个数据集，导出为 JSON，放在 `RAW_DATA_DIR`（默认 `./raw`）。
- 获取数据有两种方式：团队数据包，或运行 `fetch_public.py` 下载。**只有 `fetch_public.py` 需要联网。**
- shelter-facing 业务输出和评估指标是基于这些 Austin 数据及模型曲线派生的，不是新增的外部数据源；产物写入 `RESULTS_DIR/product_v1/`。
- `raw/` 和 `results/` 都在 `.gitignore` 中，**不进 git、不进镜像**，运行时挂载。

## 需要的文件

放在 `RAW_DATA_DIR` 下，文件名固定：

| 文件 | 大小 | 行数 | 用途 |
|---|---|---|---|
| `pyqf-r2dc.json` | 约 7.6 MB | 18,518 | current 时期 intakes，CS-Cox 使用 |
| `gsvs-ypi7.json` | 约 7.1 MB | 18,501 | current 时期 outcomes，CS-Cox 使用 |
| `wter-evkm.json` | 约 60 MB | 173,812 | legacy 时期 intakes，流水线会处理，训练不用 |
| `9t4d-g238.json` | 约 51 MB | 173,775 | legacy 时期 outcomes，同上 |

大小和行数是当前 `raw/` 下文件的实测值。

缺少 `pyqf-r2dc.json` 或 `gsvs-ypi7.json` 时，`run_data_pipeline.py` 以非 0 状态退出；缺少 legacy 两个文件时只在 `run_status.json` 里记为 `missing_input`。

## 方式 A：团队数据包（推荐）

数据包里的 `raw/` 目录已包含上面 4 个文件（以及 `oxford_annotations.tar.gz`，Austin 流水线不用）。解压到仓库外，然后：

```bash
export RAW_DATA_DIR=/path/to/FurCast_Data_Starter/raw
```

用这份数据跑出的 at-intake 基线评估结果可以与 `reference/metrics_validation_baseline_v1.json` 对比（差异 < 1e-9）；该 reference 不包含下文的 product_v1 业务输出。

## 派生的业务输出与指标

业务输出沿用同一批 Austin intakes/outcomes，经本地数据处理、模型训练和评估生成；无需新增数据下载或联网。准备好 `AUSTIN_DATA_DIR` 后运行：

```bash
uv run python scripts/run_product_v1.py
```

产物写入 `RESULTS_DIR/product_v1/`，包括：

| 产物 | 内容 |
|---|---|
| `validation_landmark_outputs.csv` | 验证集逐 episode 的未来 30 天 adoption、other-exit、仍在 shelter 概率，剩余停留时间中位数及分层 |
| `landmark_metrics.csv`、`validation_landmark_metrics.csv` | 不同 landmark 的预测评估指标 |
| `tier_calibration.csv` | attention / moderate / soon 分层的校准结果 |
| `snapshot_tiers.csv` | 每周 shelter snapshot 的分层及回顾性结果 |
| `window_support.csv`、`early_exit_hazard.csv`、`decisions.json` | 支持度和早期退出检查，以及 dashboard 分层边界的记录 |

这些是从模型曲线与现有 intake/outcome 标签计算出的派生指标，并非 Austin 平台直接提供的业务 KPI。分层和“long stay”等定义是当前业务规则/代理变量；weekly snapshot 是回顾性评估，不代表线上实时表现。指标定义、假设和解释见 [furcast_baseline_report.md](furcast_baseline_report.md)。

下载最新快照会改变派生结果；不能将其视为原有冻结实验，也不能与基线 reference 文件直接比较。要复现实验或比较 product_v1 指标，应使用相同原始数据快照（核对 `manifest.json` 中的 sha256）、配置和代码版本。

## 方式 B：从网上下载

```bash
uv run python fetch_public.py --out /path/to/snapshots/2026-10-15
export RAW_DATA_DIR=/path/to/snapshots/2026-10-15
```

- 数据来自 Austin 开放数据平台的 Socrata API，**无需 API key**：
  - 数据：`https://data.austintexas.gov/resource/<id>.json`（`<id>` 为上表文件名）
  - 元数据：`https://data.austintexas.gov/api/views/<id>.json`
- 脚本依次下载 4 个数据集，每个数据集用一次请求取回全部行（总共约 126 MB），单次请求超时 55 秒。
- 脚本会校验行数、前后两次元数据的 `rowsUpdatedAt` 是否一致；如果下载过程中数据被更新或被截断就报错退出，需要换一个新目录重试。
- 输出目录必须是**新的**（已存在会拒绝），下载结果除 4 个 JSON 外还有 `*_metadata.json` 和 `manifest.json`（含 sha256、行数、下载时间），放在 `RAW_DATA_DIR` 里不影响流水线。
- 下载的是**当前最新**数据，行数和内容会变化。用它跑出的指标**不能**再与 `reference/` 对比，也不是同一个实验；需要对比时先比较 `manifest.json` 里的 sha256 和行数。

## 容器化

- 联网：只有 `fetch_public.py` 需要访问 `data.austintexas.gov`（HTTPS）。流水线各阶段、训练、评估、测试都不需要网络。
- 缓存：不要在每次启动容器时下载。建议单独做一个"下载"步骤，把结果写到持久卷（例如挂载为 `RAW_DATA_DIR`），之后各阶段只读挂载这个卷。已存在的快照目录不会被 `fetch_public.py` 覆盖，所以重复运行需要换新目录名。
- 挂载：
  - `RAW_DATA_DIR`：只读。
  - `RESULTS_DIR`：可写；`run_data_pipeline.py` 要求它不存在或为空（见 `RUNBOOK.md`）。
- 镜像里不放任何数据文件，也不要 `COPY raw results` 进镜像；这两个目录已被 `.gitignore` 排除，`.dockerignore` 里也应排除。
