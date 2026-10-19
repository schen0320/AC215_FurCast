# 数据来源

## 结论

- 流水线（`run_data_pipeline.py` 及之后所有阶段）**不联网**，只读本地文件。
- 原始数据是 Austin 开放数据平台（Socrata）上的 4 个数据集，导出为 JSON，放在 `RAW_DATA_DIR`（默认 `./raw`）。
- 获取数据有两种方式：团队数据包，或运行 `fetch_public.py` 下载。**只有 `fetch_public.py` 需要联网。**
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

用这份数据跑出的结果可以与 `reference/metrics_validation_baseline_v1.json` 对比（差异 < 1e-9）。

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
