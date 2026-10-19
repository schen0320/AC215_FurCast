# 数据来源

## 结论

- 流水线（`run_data_pipeline.py` 及之后所有阶段）**不联网**，只读本地文件。
- 原始数据是 Austin 开放数据平台（Socrata）上的 4 个数据集，导出为 JSON，默认放在项目根目录的 `raw/`；`run_data_pipeline.py --data-root` 可指定其他目录。
- 获取数据有两种方式：团队数据包，或运行 `fetch_public.py` 下载。**只有 `fetch_public.py` 需要联网。**
- shelter-facing 业务输出和评估指标是基于这些 Austin 数据及模型曲线派生的，不是新增的外部数据源；产物写入项目根目录的 `results/product_v1/`。
- `raw/` 和 `results/` 都在 `.gitignore` 中，**不进 git、不进镜像**，运行时挂载。

## 需要的文件

放在 `raw/`（或 `--data-root` 指定的目录）下，文件名固定：

| 文件 | 大小 | 行数 | 用途 |
|---|---|---|---|
| `pyqf-r2dc.json` | 约 7.6 MB | 18,518 | current 时期 intakes，CS-Cox 使用 |
| `gsvs-ypi7.json` | 约 7.1 MB | 18,501 | current 时期 outcomes，CS-Cox 使用 |
| `wter-evkm.json` | 约 60 MB | 173,812 | legacy 时期 intakes，流水线会处理，训练不用 |
| `9t4d-g238.json` | 约 51 MB | 173,775 | legacy 时期 outcomes，同上 |

大小和行数是当前 `raw/` 下文件的实测值。

缺少 `pyqf-r2dc.json` 或 `gsvs-ypi7.json` 时，`run_data_pipeline.py` 以非 0 状态退出；缺少 legacy 两个文件时只在 `run_status.json` 里记为 `missing_input`。

## 方式 A：团队数据包（推荐）

数据包里的 `raw/` 目录已包含上面 4 个文件（以及 `oxford_annotations.tar.gz`，Austin 流水线不用）。解压到仓库外；运行数据处理时，将数据目录放到项目根的 `raw/`，或用 `run_data_pipeline.py --data-root /path/to/FurCast_Data_Starter/raw` 指定它。若数据包也含有冻结的 `results/austin_current_competing/`，可直接用于训练与评估。

用这份数据跑出的 at-intake 基线评估结果可以与 `reference/metrics_validation_baseline_v1.json` 对比（差异 < 1e-9）；该 reference 不包含下文的 product_v1 业务输出。

## 派生的业务输出与指标

业务输出沿用同一批 Austin intakes/outcomes，经本地数据处理、模型训练和评估生成；无需新增数据下载或联网。`scripts/run_product_v1.py` 读取已处理的 `results/austin_current_competing/`，不是直接读取原始 JSON。该目录可由原始 JSON 经 `run_data_pipeline.py` 生成，也可从团队授权数据包取得。默认项目根目录由 `FURCAST_ROOT` 决定。

```bash
uv run python scripts/run_product_v1.py
```

产物写入 `results/product_v1/`，包括：

| 产物 | 内容 |
|---|---|
| `models/M1.joblib` | CS-Cox（主模型）；由 `scripts/train_baselines.py` 训练 |
| `models/B0b.joblib` | intake type × sex-unknown lookup baseline |
| `models/ridge_days.joblib`、`models/ridge_complete_followup.joblib` | adopted-only Ridge 对照模型，不是 dashboard 分层所用模型 |
| `predictions/`、`curves/` | 验证集预测及业务输出评估使用的曲线；不是可直接用于新动物预测的模型文件 |
| `validation_landmark_outputs.csv` | 验证集逐 episode 的未来 30 天 adoption、other-exit、仍在 shelter 概率，剩余停留时间中位数及分层 |
| `landmark_metrics.csv`、`validation_landmark_metrics.csv` | 不同 landmark 的预测评估指标 |
| `tier_calibration.csv` | attention / moderate / soon 分层的校准结果 |
| `snapshot_tiers.csv` | 每周 shelter snapshot 的分层及回顾性结果 |
| `window_support.csv`、`early_exit_hazard.csv`、`decisions.json` | 支持度和早期退出检查，以及 dashboard 分层边界的记录 |
| `sample_predictions.csv` | 由下文 `scripts/predict_sample.py` 生成的 5 行演示输入/输出 |

Population-average baseline 是由训练集即时计算的参考曲线，不单独保存为 `.joblib`。模型文件由训练脚本生成；`results/` 和 `*.joblib` 都在 `.gitignore` 中，所以模型不会随 Git checkout 提供。当前仓库也没有配置模型制品库或发布下载步骤，不能假设其他成员/容器能自动取得现成模型。

**其他成员如何取得模型：**

1. **自行重训（当前可复现路径）**：从团队授权数据包取得冻结的 `results/austin_current_competing/`（见 [RUNBOOK.md](RUNBOOK.md)），放到项目根目录的 `results/austin_current_competing/`，然后在仓库根目录运行：
   ```bash
   uv sync --frozen
   uv run python scripts/train_baselines.py
   ```
   训练脚本读取 train/validation 数据并生成 `results/product_v1/models/`。模型文件只在本地/容器挂载卷中生成，不会自动上传或进入 Git。
2. **复用同一份已训练模型**：可以将结果目录归档为 ZIP，再发布到团队授权的共享存储或模型制品库；接收方解压时保留目录结构。打包范围取决于用途：

   | 用途 | ZIP 内容（相对于仓库根目录） | 是否够用 |
   |---|---|---|
   | 查看已生成报告/结果，或只取出 `.joblib` | `results/product_v1/` | 足够查看已有产物；不足以重跑评估脚本或完整训练 |
   | 用已训练模型重跑当前评估/快照脚本 | `results/product_v1/` + `results/austin_current_competing/` | 足够提供模型、曲线、预测及评估所需标签/特征；仍需镜像中的代码、依赖和配置 |
   | 从冻结预处理结果重新训练 | `results/austin_current_competing/` | 足够运行训练（并可运行需要预处理器的 EDA）；`product_v1` 会由训练/评估步骤重新生成 |
   | 从原始数据完整重建 | `raw/` 中所需 Austin JSON（完整 `run_data_pipeline.py` 流程用四个文件） | 输入数据之外还需镜像中的代码、依赖和配置；流水线生成 `results/` |

   `results/austin_current_competing/` 包含训练/验证/测试矩阵、标签、特征资料及训练拟合的预处理器；不要只分享 `models/` 就假定能运行现有评估流程。若要对新动物在线推理，当前项目没有独立的服务/单条记录预处理入口，上述 ZIP 都不能单独构成可运行的推理服务。

   ZIP 应放在仓库外，并只通过团队批准的共享位置分发；不要提交到 Git 或烘焙进镜像。共享时记录代码 commit、原始数据快照/哈希、`configs/product_v1.yaml`、Python/依赖版本，并提供文件校验值。`.joblib` 只从可信来源加载。当前仓库未指定共享位置，因此在团队建立发布流程前，其他成员应按第 1 种方式自行重训。

容器演示用的小样本预测（默认从验证集选取 5 个在指定 landmark 仍处于风险集的 episode）：

```bash
uv run python scripts/predict_sample.py --sample-size 5 --days-in-shelter 14
```

脚本读取 `results/austin_current_competing/` 中的拟合预处理器、验证集 intake 特征和标签（标签仅用于确定 landmark 风险集，不进入模型特征），加载 `results/product_v1/models/M1.joblib`，然后在完整验证风险集上计算 cohort-relative tier，只把确定性的 5 行样本写到 `results/product_v1/sample_predictions.csv`。CSV 包含输入特征、`p_adopt_next30`、`p_other_next30`、`p_still_next30`、`median_remaining` 和 `tier`，可作为小样本输入→输出 artifact。指定输出路径可用 `--output PATH`。这是验证集演示，不是对任意新动物的在线推理入口。

这些是从模型曲线与现有 intake/outcome 标签计算出的派生指标，并非 Austin 平台直接提供的业务 KPI。分层和“long stay”等定义是当前业务规则/代理变量；weekly snapshot 是回顾性评估，不代表线上实时表现。指标定义、假设和解释见 [furcast_baseline_report.md](furcast_baseline_report.md)。

下载最新快照会改变派生结果；不能将其视为原有冻结实验，也不能与基线 reference 文件直接比较。要复现实验或比较 product_v1 指标，应使用相同原始数据快照（核对 `manifest.json` 中的 sha256）、配置和代码版本。

## 方式 B：从网上下载

```bash
uv run python fetch_public.py --out /path/to/snapshots/2026-10-15
```

将该快照作为 `run_data_pipeline.py --data-root /path/to/snapshots/2026-10-15` 的输入；脚本通过命令行参数指定下载目录。

- 数据来自 Austin 开放数据平台的 Socrata API，**无需 API key**：
  - 数据：`https://data.austintexas.gov/resource/<id>.json`（`<id>` 为上表文件名）
  - 元数据：`https://data.austintexas.gov/api/views/<id>.json`
- 脚本依次下载 4 个数据集，每个数据集用一次请求取回全部行（总共约 126 MB），单次请求超时 55 秒。
- 脚本会校验行数、前后两次元数据的 `rowsUpdatedAt` 是否一致；如果下载过程中数据被更新或被截断就报错退出，需要换一个新目录重试。
- 输出目录必须是**新的**（已存在会拒绝），下载结果除 4 个 JSON 外还有 `*_metadata.json` 和 `manifest.json`（含 sha256、行数、下载时间），可直接作为 `--data-root` 的值。
- 下载的是**当前最新**数据，行数和内容会变化。用它跑出的指标**不能**再与 `reference/` 对比，也不是同一个实验；需要对比时先比较 `manifest.json` 里的 sha256 和行数。

## 容器化

- 联网：只有 `fetch_public.py` 需要访问 `data.austintexas.gov`（HTTPS）。流水线各阶段、训练、评估、测试都不需要网络。
- 缓存：不要在每次启动容器时下载。建议单独做一个"下载"步骤，把结果写到持久卷，之后各阶段只读挂载该卷，并通过 `run_data_pipeline.py --data-root <挂载路径>` 指定数据目录。已存在的快照目录不会被 `fetch_public.py` 覆盖，所以重复运行需要换新目录名。
- 挂载：
  - 项目根目录下的 `raw/`：只读（若使用原始数据）。
  - 项目根目录下的 `results/`：可写；完整重建流水线时，输出目录必须不存在或为空（见 `RUNBOOK.md`）。
- 模型生命周期：训练容器运行 `uv run python scripts/run_product_v1.py` 后，模型只写入挂载的 `results/product_v1/models/`，不会自动分享。可以把 `results/product_v1/` 与 `results/austin_current_competing/` 一起 ZIP 到授权共享存储，供其他容器复用模型并重跑评估；若只需重跑训练，也可只提供 `austin_current_competing/`。需保留这些相对路径并挂载到项目根目录下的 `results/`。若要从头重建数据处理阶段，则还要提供原始 JSON 目录，并通过 `--data-root` 指定。所有容器还需要镜像中的项目代码、匹配依赖和 `configs/product_v1.yaml`。`.joblib` 是 Python 序列化产物，只加载可信来源的文件，并保持 Python、依赖版本和项目模型代码兼容。`uv run python scripts/predict_sample.py` 可在验证集上生成 5 行演示 CSV，但不是对任意新动物的在线推理服务。
- 镜像里不放任何数据文件，也不要 `COPY raw results` 进镜像；这两个目录已被 `.gitignore` 排除，`.dockerignore` 里也应排除。
