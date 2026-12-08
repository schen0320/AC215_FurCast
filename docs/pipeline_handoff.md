> **MS5 更新（2026-12-08）：** 本文保留早期交接与实验记录；当前任务目录、五步 pipeline、冻结评估批次及不可覆盖 GCS 归档请以 [Austin MS5 workflow](../src/ml-workflow/austin_los/README.md) 为准。旧 W&B production 别名不等同于已核实的服务内存模型。

# Austin LOS 训练接入 Vertex AI Pipeline：交接文档

读者：负责 Vertex AI Pipeline（`furcast-austin-ml`）的组员。
来源：分支 `milestone3-gcpsetup`（训练代码到 `6331769`），以及 2026-11-10 在 Artifact Registry、Vertex AI、W&B、GCS 上实际查到的记录。
标了 **TODO** 的地方还需要确认；标了 **建议** 的地方由 pipeline 负责人决定。没有核实过的内容不会写在这里。

---

## 1. 一句话总结

pipeline 的训练步骤直接用我们的训练镜像 `austin-los-train`，入口是 `los-cox-train`。不需要改训练代码，只需要传参数。

你们现有的 `train-existing` 步骤已经是这样做的：它提交一个 Vertex CustomJob，参数和环境变量与 `scripts/submit_vertex_job.py` 相同。接入时需要改的是：镜像 digest、数据路径（用已发布的快照，见第 4 节）和模型参数。

---

## 2. 镜像

| 用途 | tag | 引用（**pipeline 请用 digest，固定版本**） |
|---|---|---|
| **pipeline 使用的版本** | `6331769` | `us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-los-train@sha256:d779bcfedbb0a10dacc61354a0d002f39d0d36c94ba2ce3b401c87d937ffd9b0` |
| 训练两个正式模型的版本（保留） | `b75cb47` | `...@sha256:556122ce1b6d1f2f7574d56035e04c63762647b2ab63956ce2f8f1687655fbfc` |
| pipeline 目前用的（换掉以后再删） | `d3edbba` | `...@sha256:3490d74bfcbf1fc1501353c4ee03475b647ccf98302ab78bb6926061bd97b9ac` |

查询方式：

```bash
gcloud artifacts docker images describe \
  us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-los-train:6331769 \
  --format='value(image_summary.digest)'
```

### 正式模型用 b75cb47 训练；pipeline 用 6331769，训练逻辑相同

两个正式模型（`jdimt3hz`、`dgc7360k`）是用 **b75cb47** 训练的，这个记录不变。

**6331769** 相对 b75cb47 只多了 `WANDB_EXTRA_TAGS`，用来给 pipeline 的 run 加 tag，见第 8 节。具体来说，`src/` 下只改了两处：
- `tracking.py`：tag 列表的拼接方式；
- `scripts/submit_vertex_job.py`：增加了 `--legacy-min-year` 透传。这是提交 job 的脚本，容器里训练时不会调用。

这两处都不涉及数据读取、模型和评估，所以训练结果相同。全部 128 个测试都通过了。

### d3edbba 和 b75cb47 及之后版本的差异

以下改动在 b75cb47 里就已经有了，6331769 也包含：

- **cox 路径修复：** 在 combined 数据上，cox 的 other 原因模型原来会退化，现在会自动分段重拟合。另外加了 `fail_on_degenerate_cause` 检查；
- **新增 `legacy_min_year` 参数；**
- **新增考虑删失的 RMST 校准指标；**
- **模型目录多了 `preprocessor.joblib`**，`schema.json` 里也加了 SHA256。

### 镜像里有什么、没有什么

以下是拉取 b75cb47 镜像后实际检查的结果。6331769 用的是同一个 Dockerfile，只多了上面两处代码改动。

- **有：**
  - Python 3.12，以及用 `uv sync --locked --no-dev` 安装的训练环境（`los_cox`、`los_cox_data`、lightgbm、scikit-survival、wandb、gcsfs 等）；
  - libgomp1；
  - `configs/`：`cox_cs.yaml`、`km_baseline.yaml`、`lgbm.yaml`、`product_v1.yaml`；
  - `splits/`：`val_ids_v1.csv`、`test_ids_v1.csv`，只包含冻结的 episode_id。
- **环境：**
  - `ENTRYPOINT ["los-cox-train"]`；
  - `WORKDIR /app/src/model-training/austin_los`；
  - `ENV GIT_SHA=<完整 commit>`；
  - `HOME=/tmp`、`WANDB_DIR=/tmp`。
- **没有：**
  - 任何数据文件：没有 `.npz`、`labels_*.csv`、`intake_features.csv`；
  - 任何模型或 preprocessor 文件：`.venv` 之外没有 `.joblib`；
  - 任何密钥：没有 credentials、`.env`、`.netrc`，也没有 W&B key。
  - 镜像里唯一一个名字带 KEY 的环境变量是 `GPG_KEY`。它来自 python 官方基础镜像，是 Python 发布签名公钥的 ID，不是密钥。
- **dev 依赖不在镜像里：** pytest、dvc、google-cloud-aiplatform 都只在 dev 依赖组，镜像里没有。所以镜像不能用来提交 Vertex job，只能用来跑训练。

---

## 3. 调用方式（容器参数）

### 3.1 `los-cox-train` 的全部参数

以下以 `scripts/train.py` 里的 `parse_args` 为准：

| 参数 | 必填 | 默认值 | 含义 |
|---|---|---|---|
| `--model` | 是 | — | `cox_cs` / `km_baseline` / `lgbm`，也就是 `los_cox.models.MODEL_REGISTRY` 的 key |
| `--config` | 是 | — | YAML 配置文件，本地路径或 `gs://`。相对路径先按容器工作目录 `/app/src/model-training/austin_los` 解析，所以写 `configs/lgbm.yaml` 即可 |
| `--data-uri` | 是 | — | 数据目录，`gs://` 或本地路径，里面是 `X_*.npz`、`labels_*.csv` 等文件，见第 4 节 |
| `--output-uri` | 是 | — | 输出根目录。实际写到 `{output-uri}/{model}/{run_id}/`，见第 7 节 |
| `--seed` | 否 | `42` | 随机种子。正式 run 都用的默认值 42 |
| `--run-name` | 否 | 无 | W&B run 的显示名。**注意：输出目录名用的是 W&B run ID，不是 run-name** |
| `--no-wandb` | 否 | 关 | 不连 W&B。这时 `run_id` 固定为 `local`，输出写到 `.../{model}/local/`，同一个 output-uri 下会被覆盖。**pipeline 不要用这个参数** |
| `--eval-test` | 否 | 关 | 额外加载并评估 TEST 集。**pipeline 不要用**；不加这个参数时，test 文件根本不会下载 |
| `--legacy-min-year` | 否 | 无（用 config 里的 `legacy_min_year`） | 去掉 train 里早于这一年入所的 legacy 行。写年份，例如 `2020`，或者 `null` 表示全部保留。val、test 和 current 行都不受影响。对 current_competing 数据没有作用，因为里面没有 legacy 行 |

### 3.2 环境变量

| 变量 | 是否需要 | 说明 |
|---|---|---|
| `PROJECT_ID` | 需要 | `ac215-508611`，用于从 Secret Manager 读 W&B key |
| `WANDB_SECRET_NAME` | 需要 | `wandb-api-key`。容器会读 `projects/$PROJECT_ID/secrets/$WANDB_SECRET_NAME/versions/latest` |
| `WANDB_ENTITY` | 需要 | `furcast215` |
| `WANDB_PROJECT` | 需要 | `furcast215` |
| `WANDB_EXTRA_TAGS` | pipeline 需要设置 | 设成 `pipeline,furcast-austin-ml`，见第 8 节。6331769 及之后的镜像才支持 |
| `WANDB_API_KEY` | **不要传** | 设置了它会优先于 Secret Manager。不要把 key 放进 pipeline 参数或 job spec |
| `CLOUD_ML_JOB_ID` | 不用设置 | Vertex 会自动注入，训练会把它记成 W&B config 里的 `vertex_job_id` |

`REGION` 在容器里用不到，只有提交 job 的那一端需要。

### 3.3 运行身份和机器

- **Service account：** `furcast-ml@ac215-508611.iam.gserviceaccount.com`。
  - 它需要能读 `gs://ac215-furcast/processed/...`、写模型目录、读取 secret `wandb-api-key`。
  - 如果 pipeline 组件要在里面再提交 CustomJob（就像你们现在的 `train-existing`），它还需要有 act as 自己的权限。我查到它在自己身上已经有 `roles/iam.serviceAccountUser`。
- **机器：** `n1-standard-4` 就够了，所有正式 run 用的都是它。
- **在 combined_competing/v1 上的实际耗时**（来自 Vertex CustomJob 记录，从 `start_time` 到 `end_time`，不含开始前约 3 分钟的排队和开机）：

| 模型 | W&B run | Vertex job | 运行时长 | W&B 记录的 `_runtime` |
|---|---|---|---|---|
| cox_cs | `viy10xh7` | `716160653869449216` | 5.1 分钟 | 277 秒 |
| lgbm（legacy ≥ 2020） | `dgc7360k` | `3906960989861445632` | 0.5 分钟 | 9 秒 |
| km_baseline | `exngho7q` | `2254051141052530688` | 0.5 分钟 | 6 秒 |

作为参考，cox_cs 在 current_competing/v1 上（`jdimt3hz`）用了 2.0 分钟。

---

## 4. 数据

| 数据 | 路径 | 特征维度 | 用途 |
|---|---|---|---|
| combined_competing/v1（正式） | `gs://ac215-furcast/processed/austin_los/combined_competing/v1/` | 90 | lgbm 正式模型 |
| current_competing/v1 | `gs://ac215-furcast/processed/austin_los/current_competing/v1/` | 86 | cox_cs 正式模型、km_baseline |

- **目录内容：** 每个目录都有 `X_{train,validation,test}.npz`、`labels_{train,validation,test}.csv`、`labels_and_splits.csv`、`intake_features.csv`、`feature_names.json`、`train_fitted_preprocessor.joblib`、`audit.json` 和 `manifest.json`。训练会用 `manifest.json` 核对它实际读取的每个文件的 md5。
- **val 和 test 是冻结的：**
  - 名单在 repo 的 `src/model-training/austin_los/splits/val_ids_v1.csv`（5,755 条，md5 `5daef46b7cea071dc7a5d673c692458b`）和 `test_ids_v1.csv`（3,440 条，md5 `cb7c94c42dcbd29355ba16cc108e26e8`）里，镜像里也有一份；
  - combined v1 的 val 和 test 与 current v1 完全相同，legacy 数据只加在 train 里；
  - 两份数据的 `data_version` 都是 `v1`，训练时会检查 val 的 episode_id 是否和 `val_ids_v1.csv` 逐行一致。
- **训练默认不读 test：** test 的三个文件（`X_test.npz`、`labels_test.csv`、`labels_and_splits.csv`）连下载都不会下载。
- **pipeline 不要自己切分数据。** 切分点是固定日期，定义在 `furcast_data.CURRENT_CUTOFFS` 里，由上游的数据处理负责。
- **数据版本由负责数据的组员用 DVC 管理。** 发布脚本是 `scripts/publish_processed.sh`，同一个版本号不会被覆盖。pipeline 只读发布出来的路径。

### 4.1 建议：Austin 的正式训练跳过 collector 和 processor

**建议**（最终由 pipeline 负责人决定）：Austin 的正式训练**跳过 `data-collector` 和 `data-processor`，直接读已发布的数据快照**，也就是上表中的两个路径。

理由如下。你们现有的 `furcast-austin-ml` 在 13:11 和 13:44 两次运行里（见第 9 节），都先跑了 collector 和 processor，重新生成数据再训练。以成功的那次 `austin-79cc99fb…` 为例：

- **指标不可比：** 重新生成的数据，val 只有 **5,745** 条，冻结的 v1 val 是 **5,755** 条。前者是后者的子集，少了 10 条，所以这次运行的指标和正式模型不可比。
- **数据版本不可追溯：** 它的 `data_version` 是 `pipeline-2c879423864d8a8a`，不对应任何 DVC 版本。因为不是 `v1`，训练也不会拿它去和冻结名单核对。

如果 collector 和 processor 是为了展示数据更新流程，可以**保留成一条单独的可选分支，但不连接正式的训练**。

---

## 5. 正式配置

下表和 W&B 里带 `production` 别名的模型完全一致；km_baseline 是用来对比的 baseline。

**pipeline 必须接入的只有 `cox_cs` 和 `lgbm` 两个模型；`km_baseline` 是可选的**，只在需要和 baseline 对比时才跑，它也不设质量门槛。

| 目标 | 模型 | 数据 | legacy_min_year | 对应的正式 run（b75cb47 训练） | W&B artifact |
|---|---|---|---|---|---|
| ① 剩余 LOS | `cox_cs` | current_competing/v1 | 不适用（该数据没有 legacy 行；config 里是 `null`） | `cox_cs-v1-vertex`（`jdimt3hz`） | `austin_los-cox_cs:production`（v9） |
| ② 30 天内被领养的概率 | `lgbm` | combined_competing/v1 | `2020`（config 里已经是 2020） | `lgbm-combined-v1-legacy2020-vertex`（`dgc7360k`） | `austin_los-lgbm:production`（v3） |
| baseline | `km_baseline` | current_competing/v1 | 不适用 | `km-v1-vertex`（`y8eveyni`） | — |

两个正式 run 都用 `--seed 42`、`--output-uri gs://ac215-furcast/models/austin_los`。

### 容器 args 示例

`<OUT>` 是 pipeline 的输出根目录，`<RUN>` 是 pipeline 的运行 ID。

```text
# ① cox_cs
--model cox_cs --config configs/cox_cs.yaml
--data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1
--output-uri <OUT>/models --run-name <RUN>-cox_cs --seed 42

# ② lgbm
--model lgbm --config configs/lgbm.yaml
--data-uri gs://ac215-furcast/processed/austin_los/combined_competing/v1
--output-uri <OUT>/models --run-name <RUN>-lgbm --seed 42 --legacy-min-year 2020

# baseline km_baseline（可选）
--model km_baseline --config configs/km_baseline.yaml
--data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1
--output-uri <OUT>/models --run-name <RUN>-km_baseline --seed 42
```

lgbm 的 config 里已经是 2020，`--legacy-min-year 2020` 写出来只是为了让参数一目了然，结果相同。

环境变量统一设置为：`PROJECT_ID=ac215-508611`、`WANDB_ENTITY=furcast215`、`WANDB_PROJECT=furcast215`、`WANDB_SECRET_NAME=wandb-api-key`、`WANDB_EXTRA_TAGS=pipeline,furcast-austin-ml`。

---

## 6. Pipeline 设计（对照 MS3 Objective 3）

### 6.1 DAG

```text
                        ┌─> train_cox  (cox_cs, current_competing/v1) ─────────────> evaluate_cox ─┐
validate_data ──────────┤                                                                          ├─> promote（可选，默认关闭）
                        └─> train_lgbm (lgbm, combined_competing/v1, legacy >= 2020) ─> evaluate_lgbm ─┘
```

- `train_cox` 和 `train_lgbm` **并行**运行；
- 每个 evaluate 只依赖它自己那个模型的训练；
- `promote` 要等两个 evaluate 都通过，并且 `promote=True` 时才运行。

### 6.2 每个步骤对应 rubric 的哪一项

| 步骤 | rubric 项 | 做什么 |
|---|---|---|
| `validate_data` | data preprocessing | 校验已发布的数据快照（只读不写），见 6.3 |
| `train_cox` / `train_lgbm` | training | 用训练镜像提交 Vertex CustomJob，运行 `los-cox-train` |
| `evaluate_cox` / `evaluate_lgbm` | evaluation | 读取 `metrics.json`，检查 7.3 节的质量门槛，不达标就让 pipeline 失败 |
| `promote`（可选） | evaluation 之后的模型发布 | 两个 evaluate 都通过后，把 W&B 的 `production` 别名挪到新的 artifact 上 |

### 6.3 `validate_data` 的具体检查

对两个 data_uri 分别做以下检查，每一项都只读，不会改动数据：

1. **`manifest.json` 存在**，并且 `data_version == "v1"`。
2. **split 名单和 git 一致：**
   - **val：** 读取 `labels_validation.csv` 的 `episode_id` 列，按导出名单时的格式（`episode_id` 表头加每行一个 ID）算 md5，必须等于 git 里 `splits/val_ids_v1.csv` 的 md5 `5daef46b7cea071dc7a5d673c692458b`。两份数据我都实际算过，结果都一致。
   - **test：**
     - 如果 manifest 里有 `split_ids`（combined v1 有），其中 `test_ids_v1.csv` 的 md5 必须等于 git 里的 `cb7c94c42dcbd29355ba16cc108e26e8`，`val_ids_v1.csv` 也要核对。
     - current v1 的 manifest 是在加 `split_ids` 之前发布的，没有这一项。对它只核对 `labels_test.csv` 的 GCS md5 是否等于 manifest 里记录的值，也就是下一条。git 里的 `test_ids_v1.csv` 本来就是从这个文件导出的，所以这样就足以证明 test 没有变化，而且**不用读取 test 的内容**。
3. **文件完整性：** manifest `files` 里记录的每个文件，都要和 GCS 对象元数据里的 md5（`md5Hash`）一致。这一步不用下载文件。
4. **特征维度：** `feature_names.json` 的长度，current v1 是 **86**，combined v1 是 **90**。

**为什么 pipeline 不在这一步做特征预处理：** 特征预处理由数据负责人通过 DVC 完成，并发布成固定快照，pipeline 只读这些快照。这样做是为了**冻结 val/test**，并保证每个模型都能追溯到一个确定的数据版本：W&B config 里记录了 `data_version`、`data_md5`、`split_ids_md5`。所以 rubric 里 data preprocessing 这一项，在 pipeline 中体现为对预处理产物的校验。

### 6.4 `promote`（默认关闭）

两个 evaluate 都通过以后，`promote` 用 W&B API 找到这次运行的 W&B run，给它产出的 model artifact（`austin_los-cox_cs`、`austin_los-lgbm`）加上 `production` 别名。在 W&B 里，同一个 artifact collection 内的别名是唯一的，所以加上之后，别名会从原来的版本挪到新的版本上。

**默认关闭（`promote=False`）的原因：**
- 当前的 `production` 指向正式模型 v9 / v3，API 正是按这个别名加载的。
- 质量门槛的作用只是拦住坏掉的模型，**不能说明新模型比现有的更好**。
- cox 的 alpha 和 lgbm 的 early stopping 都是在 val 上选的，val 分数偏乐观。

所以更换正式模型应该由人看过对比后决定，再手动打开 `promote`，而不是让每次 pipeline 运行都自动替换。

---

## 7. 输出

### 7.1 目录结构

```text
{output-uri}/{model}/{run_id}/        # run_id = W&B run ID（加了 --no-wandb 时是 "local"）
├── model.joblib          # 训练好的模型（los_cox.models.* 对象）；加载需要安装 los_cox 包
├── preprocessor.joblib   # 训练时用的 preprocessor，是数据目录里 train_fitted_preprocessor.joblib 的副本
├── schema.json           # 输入约定：feature_names、feature_names_sha256、preprocessor 的 sha256 和加载方式等
├── metrics.json          # 评估指标，见下
└── config.yaml           # 完整配置：超参数、data_uri、data_md5、split_ids_md5、git_sha、run_id、legacy 行数等
```

这 5 个文件会同时作为 W&B 的 `model` 类型 artifact（`austin_los-<model>`）上传。训练成功后，日志最后一行是 `[train] saved to <路径>`。d3edbba 镜像只输出前 4 个文件，没有 `preprocessor.joblib`。

### 7.2 `metrics.json`

格式：

```json
{"val": {"<指标名>": <float>, ...}}
```

只有加了 `--eval-test` 才会出现顶层的 `"test"`。所有值都是 float，值为 NaN 的指标会被省略。

| 指标名 | 哪些模型有 | 含义 |
|---|---|---|
| `d0/brier_adopt_30d`、`d30/brier_adopt_30d` | 全部 | 第 d 天还在收容所的动物，之后 30 天内被领养的 IPCW Brier，越低越好 |
| `d0/bss_adopt_30d`、`d30/bss_adopt_30d` | 全部 | 相对 train Aalen-Johansen baseline 的 Brier skill，越高越好，km_baseline 恒为 0 |
| `d0/auc_adopt_30d`、`d30/auc_adopt_30d` | 全部 | IPCW AUC |
| `d0/c_index_adopt_30d`、`d30/c_index_adopt_30d` | 全部 | IPCW C-index |
| `d0/citl_adopt_30d`、`d30/citl_adopt_30d` | 全部 | 平均预测值减实际值，越接近 0 越好 |
| `d0/n`、`d30/n`、`d0/n_adopt_30d`、`d30/n_adopt_30d`、`n`、`n_adopt` | 全部 | 样本数 |
| `ipcw_floor_triggered` | 全部 | 1.0 表示 IPCW 权重触发了下限，这时的指标不可靠 |
| `brier_{30,60,90}`、`bss_{30,60,90}`、`ibs_adopt_0_90`、`c_index`、`c_index_robust`、`citl_90`、`auc_at_30d`、`mean_p_adopt_90` | cox_cs、km_baseline | 从入所开始算的曲线指标（lgbm 没有曲线，所以不输出） |
| `rmst_calib_bias_180`、`mean_pred_rmst_180`、`d30/rmst_calib_bias_180`、`d30/mean_pred_rmst_180` | cox_cs、km_baseline | 考虑删失的 LOS 校准：预测的平均 RMST 减 KM RMST，单位是天 |
| `rmst_mae_180`、`rmst_n_180` | cox_cs、km_baseline | 只在观察到结局的动物上计算，会偏向预测偏短的模型，**不建议用作质量门槛** |

### 7.3 质量门槛（给 evaluate 步骤用）

门槛的目的是**拦住坏掉的模型**，比如退化、数据读错、训练失败，**不是拦住稍微变差的模型**。所以阈值定在"明显好于 baseline"的水平，不贴着 val 分数设。

不贴着 val 分数设的原因有两个：
1. val 分数本来就偏乐观，因为 cox 的 alpha 和 lgbm 的 early stopping 都是在 val 上选的。
2. 在 train 内部做时间验证时，lgbm 的 d0 AUC 只有 0.76 左右。

| 模型 | 检查 | 阈值 | 依据：km_baseline / train 内部时间验证 / val（正式 run） |
|---|---|---|---|
| 全部 | 训练进程的退出码 | `== 0` | cox 的原因模型退化时，`fail_on_degenerate_cause: true` 会保证非 0 退出，见 7.4 |
| 全部 | `ipcw_floor_triggered` | `== 0` | 正式 run 都是 0。等于 1 说明 IPCW 权重触发了下限，指标不可靠 |
| 全部 | `d0/n` | `== 5755` | 确认用的是冻结的 v1 val |
| lgbm | `d0/auc_adopt_30d` | `>= 0.70` | 0.50 / 0.760–0.767 / 0.814 |
| lgbm | `d0/bss_adopt_30d` | `> 0.10` | 0 / 0.171–0.182 / 0.256 |
| lgbm | `abs(d0/citl_adopt_30d)` | `<= 0.08` | −0.013 / — / −0.039。用来拦住整体概率明显偏移的模型 |
| cox_cs | `d0/auc_adopt_30d` | `>= 0.62` | 0.50 / 0.673–0.688 / 0.695 |
| cox_cs | `bss_90` | `> 0.05` | 0 / 0.137–0.163（这里不可靠，见下） / 0.163 |
| cox_cs | `abs(rmst_calib_bias_180)` | `<= 12`（天） | v1 val 上 km_baseline 是 +6.55，cox v1 是 +5.63，cox combined 是 +9.08 |
| km_baseline | — | 不设门槛，只用来对比 | — |

说明：
- **内部时间验证**的做法：用 current train 里 2025-10-01 及以后入所的动物做验证集，其余的做训练集，详见模块 README 的 "How the year was chosen" 一节。表里的范围是各个候选 `legacy_min_year` 的结果。
- 内部验证集的随访只有 92 天，所以 cox 的 `bss_90` 在那里不可靠。这也是它的门槛定得比较宽（`> 0.05`）的原因。
- 内部验证时没有记录 lgbm 的 `citl`，所以这一格是 "—"。
- `rmst_calib_bias_180` 的门槛也定得比较宽，因为已知 v1 val 上存在约 +5～6 天的系统性高估，见模块 README 的 "Known issue"。
- **这些阈值只针对 v1 数据**（combined_competing/v1 和 current_competing/v1，val 是冻结的 5,755 条）。**换了数据版本以后，需要重新评估这些阈值**，包括 `d0/n` 的期望值。

### 7.4 退出码

| 情况 | 退出码 |
|---|---|
| 成功（输出写完，W&B run 结束） | `0` |
| 参数错误，例如 `--model` 不在 choices 里，或缺少必填参数 | `2`（argparse） |
| 运行时出错，都是未捕获的异常 | `1` |

会导致退出码 1 的情况包括：
- **cox 原因模型退化：** 某个原因模型选中的系数全部为 0，并且 `fail_on_degenerate_cause: true`（正式的 `cox_cs.yaml` 就是 true），抛出 `RuntimeError`；
- **cox 路径太短：** 分段重拟合之后路径仍然少于 20 个 alpha；
- **数据文件和 manifest 不一致**，或 val 和冻结名单不一致；
- **preprocessor 的输出列和 `feature_names.json` 不一致；**
- **读不到 GCS 文件或 Secret Manager。**

**pipeline 应该把所有非 0 退出都当作失败。** 用 `aiplatform.CustomJob.run(sync=True)` 提交时，容器非 0 退出会让 job 变成 FAILED，`run()` 会抛出异常，KFP 步骤也就跟着失败。

---

## 8. W&B

- **记录位置：** pipeline 触发的 run 都记在 `furcast215/furcast215`。
- **自动加的 tag：** `austin_los`、`<model>`、`vertex`（检测到 `CLOUD_ML_JOB_ID` 时，否则是 `local`），以及 `alpha_on_val`（cox_cs）或 `hparams_on_val`（lgbm）。
- **config 里的关键字段：** `git_sha`、`vertex_job_id`、`data_uri`、`data_version`、`data_md5`、`data_manifest`、`split_ids_md5`、`legacy_min_year`、全部超参数，以及 `metric_notes`。

### 给 pipeline 的 run 加 tag：设置 `WANDB_EXTRA_TAGS=pipeline,furcast-austin-ml`

- **为什么不能用 `WANDB_TAGS`：** 训练代码会显式传入 `tags` 和 `job_type="train"`，这时 W&B 会**忽略** `WANDB_TAGS` 和 `WANDB_JOB_TYPE` 这两个环境变量。这一点我用 W&B 离线模式实际测过。
- **用法：** 设置 `WANDB_EXTRA_TAGS`（逗号分隔）。
  - 它会追加到 tag 列表后面，保持顺序、自动去重；单个 tag 超过 64 个字符会直接报错。
  - 这是 commit `6331769` 加的，带测试。**6331769 镜像（第 2 节的 digest）支持；b75cb47 和 d3edbba 会忽略这个变量，不会报错。**
- **验证：** 我用 6331769 镜像在本地 docker 里跑了一次 km_baseline，开着 W&B，设置了 `WANDB_EXTRA_TAGS=pipeline`。run 的 tag 是 `['austin_los', 'km_baseline', 'local', 'pipeline']`，`git_sha=6331769`。这个测试 run 和它的 model artifact 已经删掉了。
- **run-name：** 建议 `--run-name` 带上 pipeline 运行 ID 和模型名，例如 `<RUN>-lgbm`，方便在 W&B 和 Vertex 之间对照。你们现在的 `train-existing` 用 pipeline 运行 ID 作为 run-name，两个模型放进同一次运行时会重名。

---

## 9. 已知事项

### 已有的 pipeline 训练记录

全部都用 d3edbba 镜像（`sha256:3490d74b…`），模型是 cox_cs，`n1-standard-4`，service account 是 `furcast-ml`。

| 时间（UTC / 美东） | 运行 ID | 训练 CustomJob | 数据 | 结果 |
|---|---|---|---|---|
| 2026-11-10 05:08 / 00:08 | `austin-7b2ed3d574634bd3a2f50bd10432b46c` | `5888174565363810304`（`austin-cox_cs`） | 已发布的 `current_competing/v1` | **成功，正常的测试运行** |
| 13:11 / 08:11 | `austin-b62ec77a2e544b5da571116f8e62c197`（`furcast-austin-ml`） | `3194635784736997376` | pipeline 自己的 processor 生成 | 失败（见下） |
| 13:44 / 08:44 | `austin-79cc99fbcdb94b8a905f3a30eae1efce`（`furcast-austin-ml`） | `1542377671445446656` | pipeline 自己的 processor 生成，val 是 5,745 条 | 成功，W&B run `7mqdxqtj` |

- **美东 00:08 那次**，用 `gcloud ai custom-jobs describe 5888174565363810304 --region=us-central1 --project=ac215-508611` 核实过：
  - 创建 `2026-11-10T05:08:20Z`，运行 05:11:21 → 05:13:22，状态 `JOB_STATE_SUCCEEDED`；
  - 镜像是 d3edbba 的 digest；
  - args 是 `--model cox_cs --config configs/cox_cs.yaml --data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1 --output-uri gs://ac215-furcast/austin/pipeline-runs/austin-7b2ed3d574634bd3a2f50bd10432b46c/models --run-name austin-7b2ed3d574634bd3a2f50bd10432b46c --seed 42`；
  - 输出在 `.../models/cox_cs/qv4f6yjf/`，有 4 个文件，它的 31 个 val 指标和正式 cox v1（`jdimt3hz`）**完全一致**（差异为 0）；
  - 它不在 `furcast-austin-ml` 的 Vertex PipelineJob 记录里，所以是**由另一次 pipeline 或手动测试提交的**。
- **13:11 那次失败的原因：** 训练步骤提交 CustomJob 时报错 `You do not have permission to act as service_account: furcast-ml@...`。现在 `furcast-ml` 在自己身上已经有 `roles/iam.serviceAccountUser`，13:44 那次就成功了。
- **镜像去留：** d3edbba 暂时保留，等 pipeline 换成 6331769 以后再删。b75cb47 是正式模型的训练版本，一直保留。
- **你们的 pipeline 代码不在 repo 里。** 我搜过所有远程分支，没有找到 KFP 或 pipeline 代码。第 10 节的示例是根据 Vertex 记录里的 pipeline spec（训练组件 `train_existing`，kfp 2.18.0，google-cloud-aiplatform 1.165.1）写的。
- **有问题请联系 Muxin。**

---

## 10. KFP 示例（kfp v2）

> **这是示例，需要按你们现有的 pipeline 代码调整。** 它实现的是第 6 节的 DAG：
> - 训练步骤沿用你们现有 `train_existing` 的写法：用一个 Python 组件提交 Vertex CustomJob，等它跑完；
> - evaluate 不达标，或者任何一步抛出异常，整个 pipeline 都会失败；
> - `promote` 默认关闭。

```python
from typing import NamedTuple

from kfp import dsl

TRAIN_IMAGE = ('us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-los-train'
               '@sha256:d779bcfedbb0a10dacc61354a0d002f39d0d36c94ba2ce3b401c87d937ffd9b0')  # 6331769
CURRENT_V1 = 'gs://ac215-furcast/processed/austin_los/current_competing/v1'
COMBINED_V1 = 'gs://ac215-furcast/processed/austin_los/combined_competing/v1'
VAL_IDS_MD5 = '5daef46b7cea071dc7a5d673c692458b'     # git: src/model-training/austin_los/splits/val_ids_v1.csv
TEST_IDS_MD5 = 'cb7c94c42dcbd29355ba16cc108e26e8'    # git: src/model-training/austin_los/splits/test_ids_v1.csv


@dsl.component(base_image='python:3.12-slim', packages_to_install=['google-cloud-storage', 'pandas'])
def validate_data(cox_data_uri: str, lgbm_data_uri: str, val_ids_md5: str, test_ids_md5: str,
                  cox_n_features: int = 86, lgbm_n_features: int = 90,
                  expected_version: str = 'v1') -> NamedTuple('Outputs', [('cox_data_uri', str), ('lgbm_data_uri', str)]):
    """Read-only checks of the published snapshots (section 6.3); never rewrites data."""
    import base64
    import hashlib
    import io
    import json
    from collections import namedtuple
    import pandas as pd
    from google.cloud import storage
    client = storage.Client()

    def check(data_uri, n_features):
        bucket_name, prefix = data_uri.removeprefix('gs://').rstrip('/').split('/', 1)
        bucket = client.bucket(bucket_name)
        problems = []
        manifest_blob = bucket.blob(f'{prefix}/manifest.json')
        if not manifest_blob.exists():
            return [f'{data_uri}: manifest.json missing']
        manifest = json.loads(manifest_blob.download_as_text())
        if manifest.get('data_version') != expected_version:
            problems.append(f"data_version {manifest.get('data_version')} != {expected_version}")
        # val: episode_id list rebuilt in the export format must match git splits/val_ids_v1.csv
        val = pd.read_csv(io.BytesIO(bucket.blob(f'{prefix}/labels_validation.csv').download_as_bytes()),
                          usecols=['episode_id'])
        if hashlib.md5(val.to_csv(index=False).encode()).hexdigest() != val_ids_md5:
            problems.append('validation episode_ids differ from git splits/val_ids_v1.csv')
        # test (and val again) via manifest split_ids when present; test content is never read
        split_ids = {k.rsplit('/', 1)[-1]: v['md5'] for k, v in (manifest.get('split_ids') or {}).items()}
        for name, expected in (('val_ids_v1.csv', val_ids_md5), ('test_ids_v1.csv', test_ids_md5)):
            if split_ids and split_ids.get(name) != expected:
                problems.append(f'manifest split_ids {name} != git md5')
        # integrity of every file (incl. labels_test.csv) via GCS md5 metadata, no download
        for name, info in manifest['files'].items():
            blob = bucket.get_blob(f'{prefix}/{name}')
            if blob is None or base64.b64decode(blob.md5_hash).hex() != info['md5']:
                problems.append(f'{name} missing or md5 differs from manifest')
        n = len(json.loads(bucket.blob(f'{prefix}/feature_names.json').download_as_text()))
        if n != n_features:
            problems.append(f'{n} features != {n_features}')
        return [f'{data_uri}: {p}' for p in problems]

    problems = check(cox_data_uri, cox_n_features) + check(lgbm_data_uri, lgbm_n_features)
    if problems:
        raise RuntimeError(f'data validation failed: {problems}')
    return namedtuple('Outputs', ['cox_data_uri', 'lgbm_data_uri'])(cox_data_uri, lgbm_data_uri)


@dsl.component(base_image='python:3.12-slim', packages_to_install=['google-cloud-aiplatform==1.165.1'])
def train_austin(project: str, region: str, service_account: str, image: str, model: str, config: str,
                 data_uri: str, output_uri: str, run_name: str, legacy_min_year: str = '',
                 seed: int = 42, machine_type: str = 'n1-standard-4',
                 wandb_entity: str = 'furcast215', wandb_project: str = 'furcast215',
                 wandb_secret: str = 'wandb-api-key',
                 wandb_extra_tags: str = 'pipeline,furcast-austin-ml') -> str:
    """Runs los-cox-train in a Vertex CustomJob; returns the prefix that holds {model}/{run_id}/."""
    from google.cloud import aiplatform
    aiplatform.init(project=project, location=region, staging_bucket=output_uri + '/staging')
    args = ['--model', model, '--config', config, '--data-uri', data_uri,
            '--output-uri', output_uri + '/models', '--run-name', run_name, '--seed', str(seed)]
    if legacy_min_year:
        args += ['--legacy-min-year', legacy_min_year]
    env = {'PROJECT_ID': project, 'WANDB_ENTITY': wandb_entity, 'WANDB_PROJECT': wandb_project,
           'WANDB_SECRET_NAME': wandb_secret,            # no W&B key here: it is read from Secret Manager
           'WANDB_EXTRA_TAGS': wandb_extra_tags}
    job = aiplatform.CustomJob(
        display_name=f'austin-{model}',
        worker_pool_specs=[{'machine_spec': {'machine_type': machine_type}, 'replica_count': 1,
                            'container_spec': {'image_uri': image, 'args': args,
                                               'env': [{'name': k, 'value': v} for k, v in env.items()]}}],
        labels={'project': 'furcast', 'task': 'austin_los', 'model': model.replace('_', '-')},
    )
    job.run(service_account=service_account, sync=True)   # raises if los-cox-train exits non-zero
    return f'{output_uri}/models/{model}'


@dsl.component(base_image='python:3.12-slim', packages_to_install=['google-cloud-storage'])
def evaluate_gate(model_prefix: str, model: str) -> str:
    """Reads metrics.json of the single run under model_prefix; fails the pipeline on a broken model."""
    import json
    from google.cloud import storage
    bucket_name, prefix = model_prefix.removeprefix('gs://').split('/', 1)
    blobs = [b for b in storage.Client().list_blobs(bucket_name, prefix=prefix.rstrip('/') + '/')
             if b.name.endswith('/metrics.json')]
    if len(blobs) != 1:
        raise RuntimeError(f'expected exactly one metrics.json under {model_prefix}, found {len(blobs)}')
    val = json.loads(blobs[0].download_as_text())['val']
    # "Block broken models" gates (section 7.3); re-evaluate them for a new data version.
    checks = [('ipcw_floor_triggered', '==', 0.0), ('d0/n', '==', 5755.0)] + {
        'lgbm': [('d0/auc_adopt_30d', '>=', 0.70), ('d0/bss_adopt_30d', '>', 0.10),
                 ('abs:d0/citl_adopt_30d', '<=', 0.08)],
        'cox_cs': [('d0/auc_adopt_30d', '>=', 0.62), ('bss_90', '>', 0.05),
                   ('abs:rmst_calib_bias_180', '<=', 12.0)],
    }.get(model, [])
    ops = {'>=': lambda a, b: a >= b, '>': lambda a, b: a > b, '<=': lambda a, b: a <= b,
           '==': lambda a, b: a == b}
    failed = []
    for key, op, threshold in checks:
        name = key.removeprefix('abs:')
        if name not in val:
            failed.append(f'{name} missing')
            continue
        value = abs(val[name]) if key.startswith('abs:') else val[name]
        if not ops[op](value, threshold):
            failed.append(f'{key}={value:.4f} not {op} {threshold}')
    if failed:
        raise RuntimeError(f'{model} failed the quality gate: {failed}')
    return f'gs://{bucket_name}/{blobs[0].name}'


@dsl.component(base_image='python:3.12-slim', packages_to_install=['wandb', 'google-cloud-secret-manager'])
def promote_production(cox_metrics: str, lgbm_metrics: str, project: str,
                       wandb_entity: str = 'furcast215', wandb_project: str = 'furcast215',
                       wandb_secret: str = 'wandb-api-key') -> str:
    """Moves the W&B 'production' alias to the model artifacts of the two runs that passed evaluation."""
    import os
    import wandb
    from google.cloud import secretmanager
    name = f'projects/{project}/secrets/{wandb_secret}/versions/latest'
    os.environ['WANDB_API_KEY'] = secretmanager.SecretManagerServiceClient().access_secret_version(
        name=name).payload.data.decode().strip()
    api = wandb.Api()
    promoted = []
    for metrics_path in (cox_metrics, lgbm_metrics):
        run_id = metrics_path.rstrip('/').split('/')[-2]          # .../{model}/{run_id}/metrics.json
        run = api.run(f'{wandb_entity}/{wandb_project}/{run_id}')
        artifacts = [a for a in run.logged_artifacts() if a.type == 'model']
        if len(artifacts) != 1:
            raise RuntimeError(f'run {run_id}: expected one model artifact, found {len(artifacts)}')
        artifact = artifacts[0]
        if 'production' not in artifact.aliases:
            artifact.aliases.append('production')               # aliases are unique per collection
            artifact.save()
        promoted.append(artifact.name)
    return ','.join(promoted)


@dsl.pipeline(name='furcast-austin-ml')
def austin_pipeline(project: str = 'ac215-508611', region: str = 'us-central1',
                    service_account: str = 'furcast-ml@ac215-508611.iam.gserviceaccount.com',
                    cox_data_uri: str = CURRENT_V1, lgbm_data_uri: str = COMBINED_V1,
                    output_uri: str = 'gs://ac215-furcast/austin/pipeline-runs/manual',
                    run_id: str = 'manual', promote: bool = False):
    data = validate_data(cox_data_uri=cox_data_uri, lgbm_data_uri=lgbm_data_uri,
                         val_ids_md5=VAL_IDS_MD5, test_ids_md5=TEST_IDS_MD5).set_display_name('validate_data')
    common = dict(project=project, region=region, service_account=service_account, image=TRAIN_IMAGE,
                  output_uri=output_uri)
    cox = train_austin(model='cox_cs', config='configs/cox_cs.yaml', data_uri=data.outputs['cox_data_uri'],
                       run_name=f'{run_id}-cox_cs', **common).set_display_name('train_cox')
    lgbm = train_austin(model='lgbm', config='configs/lgbm.yaml', data_uri=data.outputs['lgbm_data_uri'],
                        run_name=f'{run_id}-lgbm', legacy_min_year='2020', **common).set_display_name('train_lgbm')
    cox_eval = evaluate_gate(model_prefix=cox.output, model='cox_cs').set_display_name('evaluate_cox')
    lgbm_eval = evaluate_gate(model_prefix=lgbm.output, model='lgbm').set_display_name('evaluate_lgbm')
    with dsl.If(promote == True):  # noqa: E712  (KFP condition expression)
        promote_production(cox_metrics=cox_eval.output, lgbm_metrics=lgbm_eval.output,
                           project=project).set_display_name('promote')
```

### 10.1 编译和提交

在已经安装 `kfp==2.18.0` 和 `google-cloud-aiplatform` 的环境里运行：

```python
import uuid

from google.cloud import aiplatform
from kfp import compiler

compiler.Compiler().compile(austin_pipeline, 'austin_pipeline.json')

run_id = f'austin-{uuid.uuid4().hex}'                        # same naming as the existing runs
output_uri = f'gs://ac215-furcast/austin/pipeline-runs/{run_id}'
aiplatform.init(project='ac215-508611', location='us-central1')
job = aiplatform.PipelineJob(
    display_name='furcast-austin-ml',
    template_path='austin_pipeline.json',
    job_id=run_id,
    pipeline_root=f'{output_uri}/pipeline',
    parameter_values={'output_uri': output_uri, 'run_id': run_id, 'promote': False},
)
job.submit(service_account='furcast-ml@ac215-508611.iam.gserviceaccount.com')
print(job.resource_name)
```

### 10.2 说明

- **`run_name` 的拼接：** `f'{run_id}-cox_cs'` 在 kfp 2.18.0 里会编译成参数占位符拼接（`{{$.inputs.parameters['pipelinechannel--run_id']}}-cox_cs`）。
- **evaluate 只认一个 metrics.json：** 每次 pipeline 运行都应该有独立的 `output_uri`，这样 `{output_uri}/models/{model}/` 下只会有一个 run 目录。如果重试导致出现两个，evaluate 会直接报错，不会随便挑一个。
- **km_baseline（可选）：** 加一个 `train_austin(model='km_baseline', config='configs/km_baseline.yaml', data_uri=data.outputs['cox_data_uri'], ...)` 即可，不需要 evaluate。
- **另一种写法：** 也可以用 `@dsl.container_component` 让 pipeline 的 worker 直接跑 `los-cox-train` 镜像，这样就不用再套一层 CustomJob。但那样 service account 和机器类型要在 pipeline 层面设置，和你们现有的写法不一样，所以这里没有采用。
- **验证情况：**
  - 示例已用 `kfp==2.18.0`（和你们 pipeline spec 里的版本相同）编译通过，DAG 和第 6 节一致；`aiplatform.PipelineJob(...)` 也能正常构造，只是没有调用 `submit()`。
  - 我在本地用真实数据直接调用了 `validate_data` 和 `evaluate_gate` 的函数体，都是只读操作：两份 v1 数据都通过了校验，两个正式模型（`jdimt3hz`、`dgc7360k`）都通过了门槛。
  - 反向检查也确认过：
    - 把两个 data_uri 对调，`validate_data` 会因为特征维度不符而报错；
    - 把 km_baseline 的结果当成 lgbm 去检查，`evaluate_gate` 会报 AUC 和 BSS 不达标。
  - `promote_production` **没有运行过**，因为它会改动正式的别名。
  - 整个 pipeline **没有在 Vertex 上实际运行过**。
- **TODO（pipeline 负责人）：** 接入时请按你们自己的 pipeline 代码调整，然后按第 11 节验证。

---

## 11. 接入以后怎么验证

1. 用正式配置跑一次 pipeline：第 10.1 节的命令，`promote=False`。
2. 把 pipeline 产出的两个 `metrics.json`，和正式 run 的 val 指标逐项对比：

```python
import json
import subprocess

def val_metrics(uri):
    return json.loads(subprocess.check_output(['gsutil', 'cat', uri]))['val']

pairs = {  # pipeline output  ->  production run
    'gs://ac215-furcast/austin/pipeline-runs/<RUN>/models/cox_cs/<WANDB_RUN_ID>/metrics.json':
        'gs://ac215-furcast/models/austin_los/cox_cs/jdimt3hz/metrics.json',
    'gs://ac215-furcast/austin/pipeline-runs/<RUN>/models/lgbm/<WANDB_RUN_ID>/metrics.json':
        'gs://ac215-furcast/models/austin_los/lgbm/dgc7360k/metrics.json',
}
for new, ref in pairs.items():
    a, b = val_metrics(new), val_metrics(ref)
    assert set(a) == set(b), set(a) ^ set(b)
    print(new.split('/models/')[1], 'max |diff| =', max(abs(a[k] - b[k]) for k in b))
```

**判断标准：** key 完全相同，差异在浮点误差范围内，就说明接对了。参考数据：
- 同一份代码和数据，本地和 Vertex 之间的差异：cox combined 最大 8e-6，lgbm 最大 7e-10；
- 6331769 和 b75cb47 的训练逻辑相同；
- 美东 00:08 那次 pipeline 的 cox 和正式 cox v1 完全一致。

如果差异明显，最常见的原因有：
- 镜像 digest 不对；
- `--data-uri` 指向了别的数据；
- lgbm 的 `legacy_min_year` 没有生效（可以看 W&B config 里的 `legacy_min_year` 和 `train_rows_legacy_kept`，应该是 2020 和 55,667）。

---

## 12. pipeline 负责人需要为 README Part 3 提供的东西

1. **运行 pipeline 的命令：** 编译和提交 pipeline 的完整命令或脚本，也就是第 10.1 节按你们代码调整后的版本。
2. **参数说明：** pipeline 的每个参数（`cox_data_uri`、`lgbm_data_uri`、`output_uri`、`run_id`、`promote` 等）各是什么意思，默认值是什么。
3. **截图：** Vertex AI → Pipelines 页面上，这次运行的 DAG **全部变绿**的截图。要能看到 validate_data、train_cox、train_lgbm、evaluate_cox、evaluate_lgbm 这几个步骤。
4. **W&B 链接：** 这次运行对应的 W&B run 链接，cox_cs 和 lgbm 各一个。它们的 tag 里应该有 `pipeline` 和 `furcast-austin-ml`。
