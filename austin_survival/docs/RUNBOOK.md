# Local preprocessing runbook

Run commands from the repository root with Python 3.12.15 and the environment installed by `uv sync` (full local install; the image installs only the base dependencies). Use new output paths for each run. Examples use POSIX line continuations; on PowerShell put a command on one line or use PowerShell continuation syntax. Never run Python with `-O`: the inherited image/split scripts contain correctness assertions.

## Existing data package

Extract the authorized starter ZIP outside the Git checkout. It provides:

- `raw/{wter-evkm,9t4d-g238,pyqf-r2dc,gsvs-ypi7}.json`: frozen Austin snapshots.
- `raw/oxford_annotations.tar.gz`: official Oxford annotations.
- `results/oxford/image_splits.csv`: frozen Oxford image audit/splits.
- `results/stanford_dogs/joint_duplicate_split_guard.csv`: joint breed-source fingerprints and guard.
- `results/petfinder_images/image_manifest.csv`: PetFinder image fingerprints.
- `results/petfinder_adoption/` and `results/austin_current_competing/`: aligned sparse matrices/labels and train-fitted transformers.

Only load serialized transformers from your trusted, verified team package. `reports/prior_run/` in Git contains aggregate reports and cannot substitute for row-level manifests.

## Restore source archives

```bash
uv run python restore_petfinder_archive.py --parts-dir /path/to/authorized_parts --out snapshots/petfinder.zip
uv run python -m zipfile -e snapshots/petfinder.zip snapshots/petfinder_original
uv run python restore_oxford_images.py --parts /path/to/authorized_parts --out snapshots/oxford_images.tar.gz
```

PetFinder expects the official extraction layout: `train/train.csv`, `test/test.csv`, `train_images/`, `test_images/`, `breed_labels.csv`, `color_labels.csv`, `state_labels.csv`. Optional metadata/sentiment directories are audited if present. Do not silently substitute another competition or image-expanded dataset.

## Rebuild Austin and Oxford annotation stages

```bash
uv run python run_data_pipeline.py \
  --data-root /path/to/FurCast_Data_Starter/raw \
  --reference-results /path/to/FurCast_Data_Starter/results \
  --out results_rebuild
```

The wrapper uses fixed prior-snapshot cutoffs. To specify different observation/split dates, use the explicit Austin entry point, then export train-fitted arrays:

```bash
uv run python furcast_data.py austin --era current \
  --intakes /path/to/pyqf-r2dc.json --outcomes /path/to/gsvs-ypi7.json \
  --cutoff 2026-10-11T19:00:00-05:00 \
  --out results_current
uv run python export_competing_arrays.py --input results_current --out results_current_competing
```

The current exporter creates the train/validation/test labels with competing-risk events and per-split censoring cutoffs, then fits preprocessing on train only. Do not pass legacy `--validation-start` or `--test-start` dates to the current label-building command. The dates above reproduce the prior run; do not present a refreshed snapshot as the same experiment without comparing source hashes and coverage.

Model training, EDA and evaluation are described in the next section (流水线阶段).

## 流水线阶段（Austin / CS-Cox）

所有命令在仓库根目录运行，先 `uv sync`。脚本不需要交互输入，失败时以非 0 状态退出，日志输出到 stdout/stderr，图表用 Agg 后端（无需显示环境）。

| 阶段 | 命令（`uv run ...`） | 输入 | 输出 | 依赖的前一阶段 | 大致耗时 |
|---|---|---|---|---|---|
| 数据处理 | `python run_data_pipeline.py`（内部依次调用 `furcast_data.py austin` 和 `export_competing_arrays.py`） | `raw/` | `results/austin_current/`、`results/austin_current_competing/`（另有 `austin_legacy/`、`austin_legacy_arrays/`、`run_status.json`） | — | 约 1 分钟（含 legacy） |
| EDA | `python baseline_eda.py` | `results/austin_current_competing/` | `results/product_v1/eda_*.csv\|json`、`results/product_v1/figures/eda_*.png` | 数据处理 | 约 10 秒 |
| 训练 | `python scripts/train_baselines.py` | `results/austin_current_competing/` | `results/product_v1/models/`、`predictions/`、`coef_tables/`、`train_log.json` | 数据处理 | 约 20 秒 |
| 评估 | `python scripts/run_eval.py` | `results/product_v1/predictions/`、`results/austin_current_competing/` 的标签 | `results/product_v1/metrics_validation.json`、`metrics_validation_table.md`、`figures/calibration_*`、`figures/cs_cox_representative_curves.svg` | 训练 | 约 2 秒 |
| 样本预测 | `python scripts/predict_sample.py` | `results/austin_current_competing/`、`results/product_v1/models/M1.joblib` | `results/product_v1/sample_predictions.csv`（默认 5 行） | 训练 | 数秒 |
| 测试 | `pytest` | 小型合成数据；若 `austin_current_competing/` 存在则额外跑 2 项真实输出检查 | — | —（可选依赖数据处理） | 约 3 秒 |

耗时为 Apple Silicon Mac、全新 clone 实测（依赖已缓存），仅供参考。依赖关系：EDA 和训练都只依赖数据处理，评估依赖训练。

示例（默认路径、全部阶段）：

```bash
uv sync
uv run python run_data_pipeline.py            # ./raw -> ./results
uv run python baseline_eda.py
uv run python scripts/train_baselines.py
uv run python scripts/run_eval.py
uv run python scripts/predict_sample.py       # 写 5 行样本输入/输出 CSV
uv run python scripts/compare_metrics.py       # 与 reference/ 对比，差异 >= 1e-9 则退出码 1
uv run pytest
```

注意：`run_data_pipeline.py` 的输出目录必须不存在或为空（保护已冻结的结果），所以要先跑它；重跑时使用新的空目录。`--data-root` 和 `--out` 是该脚本提供的命令行参数；其他阶段默认从项目根目录下的 `results/austin_current_competing/` 读取，因此若输出到了其他目录，需将生成的该子目录放到默认位置再运行后续阶段。数据处理阶段在缺少 `pyqf-r2dc.json` / `gsvs-ypi7.json` 或任一子进程失败时退出码非 0；图像类组件（Oxford/Stanford/PetFinder/Pawpularity）未提供输入时只在 `run_status.json` 里记为 `missing_input`，不影响退出码。

### 路径配置

| 设置 | 含义 | 默认值 |
|---|---|---|
| `FURCAST_ROOT` | 项目根目录；代码从这里解析 `raw/`、`results/` 和 `configs/` | 当前仓库根目录 |
| `run_data_pipeline.py --data-root` | 原始数据目录 | `<FURCAST_ROOT>/raw` |
| `run_data_pipeline.py --out` | 数据处理输出目录 | `<FURCAST_ROOT>/results` |

`RAW_DATA_DIR`、`RESULTS_DIR` 和 `AUSTIN_DATA_DIR` 不是当前代码读取的环境变量。`export_competing_arrays.py` 不带参数时读 `<FURCAST_ROOT>/results/austin_current`、写 `<FURCAST_ROOT>/results/austin_current_competing`。

### 数据来源

原始数据的文件名、获取方式和联网要求见 [DATA_SOURCES.md](DATA_SOURCES.md)。

### 如何验证跑对了

1. `results/austin_current_competing/audit.json` 的 `splits.<name>.n`：train 7,398 / validation 5,755 / test 3,440。
2. `results/product_v1/metrics_validation.json` 中 `models.M1`：`brier["90"]` = 0.212，`bss["90"]` = 0.163，`c_index.all.c_index` = 0.614；训练日志中选中的 alpha 为 0.00159（adopt）和 0.00222（other）。
3. `uv run python scripts/compare_metrics.py`：把新的 `metrics_validation.json` 与仓库中的 `reference/metrics_validation_baseline_v1.json` 逐项对比，差异必须 < 1e-9。
4. 随机种子：训练脚本用 42；EDA 里 lifelines 的 ties 抖动种子和数据划分（`furcast_data.py`）为 215，影响划分结果，不要改。

### 给写容器的同学的提示

- 一个镜像即可覆盖全部阶段，各阶段只是命令不同；工作目录设为仓库根目录。
- 安装依赖用 `uv sync --frozen --no-dev`（跑测试时去掉 `--no-dev`）。**注意**：`default-groups` 包含 `train`，所以该命令仍会安装 scikit-survival / lifelines / matplotlib（训练、EDA、评估需要）；如果以后只做推理镜像，用 `uv sync --frozen --no-default-groups`。
- 镜像里只放代码；将原始数据（若需要完整重建）挂载到项目根目录下的 `raw/`（只读），将训练/评估数据和产物挂载到 `results/`（可写），不需要设置 `MPLBACKEND`。
- 数据处理阶段不需要网络。
- compose 中依赖顺序：数据处理 → (EDA 和训练并行) → 评估等待训练完成；以退出码判断成败。
- `scripts/run_eval.py` 把 `cs_cox_representative_curves.svg` 写到 `results/product_v1/figures/`；若要更新 `docs/figures/` 里的报告图，需要手动复制。
- `train_fitted_preprocessor.joblib` 依赖项目内模块 `train_only_preprocessing`；反序列化时仓库根目录必须在 `sys.path` 上（从仓库根目运行即可）。

## Breed image stages

```bash
uv run python audit_oxford_images.py --images snapshots/oxford_images.tar.gz \
  --annotations /path/to/FurCast_Data_Starter/raw/oxford_annotations.tar.gz \
  --out results_oxford_new
uv run python fetch_stanford_dogs.py --out snapshots/stanford_new
uv run python prepare_stanford_dogs.py --raw snapshots/stanford_new \
  --oxford-manifest results_oxford_new/image_splits.csv \
  --out results_stanford_new --export-zip outputs/Stanford_Dogs_224.zip
```

Create the `outputs/` parent directory before direct image export commands. Stanford requires `images.tar`, `lists.tar`, `annotation.tar` and `download_manifest.json` as produced by its fetcher. Keep source taxonomies separate until reviewed. Use the newly generated joint guard for combined training, not just Oxford's earlier split file.

## PetFinder full pipeline using existing breed fingerprints

```bash
uv run python run_data_pipeline.py --skip-austin \
  --data-root /path/to/empty_or_source_data_directory \
  --reference-results /path/to/FurCast_Data_Starter/results \
  --petfinder-raw snapshots/petfinder_original \
  --out results_petfinder_new
```

This runs the image audit, cross-source candidate search and conservative listing preparation. If rebuilding breed images in the same wrapper invocation, additionally supply `--oxford-images` and `--stanford-raw`; it will use the new Stanford joint manifest. Missing required cross-source fingerprints are an error, never permission to skip leakage checks.

Results are under `results_petfinder_new/petfinder_adoption/`; the photo ZIP is beside that directory. Matrices contain only allowed features. For a baseline:

```python
from pathlib import Path
import pandas as pd
from scipy.sparse import load_npz

root = Path('/path/to/FurCast_Data_Starter/results/petfinder_adoption')
X = load_npz(root / 'X_train.npz')
labels = pd.read_csv(root / 'labels_train.csv')
assert len(labels) == X.shape[0]
assert labels['matrix_row'].tolist() == list(range(X.shape[0]))
y = labels['AdoptionSpeed'].astype(int)
```

Do not append every column from the labels/audit CSVs to X. The ID, split, target, duplicate group and outcome-review fields are not ordinary model features.

## Pawpularity — pending real input

After obtaining authorized real data, extract it to a directory containing `train.csv` and `train/{Id}.jpg`. Record archive hash and acquisition time, then:

```bash
uv run python run_data_pipeline.py --skip-austin \
  --data-root /path/to/empty_or_source_data_directory \
  --reference-results /path/to/FurCast_Data_Starter/results \
  --pawpularity-raw /path/to/pawpularity_original \
  --out results_pawpularity_new
```

Alternatively run only Pawpularity with explicit fingerprint inputs:

```bash
uv run python prepare_pawpularity.py --raw /path/to/pawpularity_original \
  --external-manifest /path/to/FurCast_Data_Starter/results/stanford_dogs/joint_duplicate_split_guard.csv \
  --external-manifest /path/to/FurCast_Data_Starter/results/petfinder_images/image_manifest.csv \
  --out results_pawpularity_direct --export-images outputs/Pawpularity_Photos_300.zip
```

Expected outputs include separate image inputs, target labels, auxiliary visual labels, duplicate candidates, review tables, audit and prepared photos. Missing inputs must not be replaced with test fixtures. Official synthetic example test data are excluded from modeling. The real command above has **not** been executed successfully in this handoff.

## Checks and run status

```bash
uv run pytest
uv run python -m unittest discover -v
uv run python -m compileall -q .
```

The suite covers episode pairing, future outcomes, transfer/adoption distinctions, unresolved episodes, group isolation, feature exclusions, image duplicate radius search, Pawpularity synthetic export/input checks and wrapper path dependencies. It does not certify model performance or eliminate unknown timestamp/identity risks.

The wrapper writes `run_status.json` after execution begins, including partial/failed stages. Input preflight failures exit before creating an output directory. With no data, it can produce a status report with zero completed stages; this is not a successful dataset build. Never infer acquisition from a zero exit code alone. Keep failed outputs for diagnosis and choose a new directory for retries.
