> 此文档描述之前新增的参考模型流程。团队分支实际模型的默认入口见 [TEAM_CONTAINERS.md](TEAM_CONTAINERS.md)。

# FurCast 容器运行说明

本次覆盖 Oxford、Stanford Dogs、PetFinder Adoption、Austin legacy/current，明确排除 Pawpularity。一个锁定的 CPU Python 环境镜像供预处理、五个 baseline 和推理容器复用；各任务是独立 Compose 服务，不需要重复维护相同 Dockerfile。每个容器都包含根目录的 pyproject.toml 与 uv.lock。

## 实现范围

仓库原先没有训练代码或已训练模型。因此新增的是可执行的**参考 baseline**，不代表其他成员的最终模型：

| 服务 | 模型 / 目标 |
|---|---|
| oxford / stanford | 确定性空间 RGB 和颜色直方图 + 标准化 + LogisticRegression；类别空间各自独立 |
| adoption | 既有 train-fitted 稀疏特征 + LogisticRegression，预测 AdoptionSpeed；报告 accuracy、balanced accuracy、macro-F1、MAE、QWK |
| austin-legacy | 既有特征 + LogisticRegression，预测 long_stay_30d |
| austin-current | 既有特征 + LogisticRegression，预测 all-exit LOS >30 天；仅保留能确定 30 天标签的记录 |

Austin current 中，event_type=0 且 time<=30 的记录无法确定标签，予以排除并报告数量；time>30 为长停留，30 天内观测到任意离院为非长停留。这不是 competing-risk 生存模型，也不是到领养时间预测；排除早期删失可能产生选择偏差。不要把本基线当作最终生存分析实现。

模型只在 train 拟合。validation/test 仅评估，不能根据 test 指标调参。breed 运行强制使用 joint_duplicate_split_guard.csv；仅训练各来源中仍被 joint guard 允许的图片，不合并类别。正式建模仍需人工重复候选与字段时点审查。

## 前置条件

- Docker Desktop / Docker Engine 已启动，Docker Compose v2+。
- 有权访问的真实数据包；代码不会从 Kaggle 自动下载，不把数据或密钥放入镜像。
- 从 AC215-furcast 目录运行以下命令。

## 路线 A：复用已经处理好的数据

在仓库之外准备以下目录；可以复制/整理团队交接产物，不要提交到 Git：

```text
/path/to/furcast-inputs/
├── oxford_images.tar.gz
└── prepared/
    ├── oxford/image_splits.csv
    ├── stanford_dogs/
    │   ├── image_splits.csv
    │   └── joint_duplicate_split_guard.csv
    ├── Stanford_Dogs_224_Preprocessed.zip
    ├── petfinder_adoption/
    │   ├── X_train.npz
    │   ├── labels_train.csv
    │   └── ... validation/test 同名文件
    ├── austin_legacy_arrays/    # 同样包含 X 和 labels 三个拆分
    └── austin_current_arrays/   # 必须是 export_competing_arrays.py 生成的新版标签
```

ZIP 需包含 image_splits.csv 的 prepared_member 指向的成员。历史包可能叫 Stanford_Dogs_224.zip；将对应文件复制为上述约定名称，不要随意更换其配套清单。Oxford 使用原始 tar.gz 的 archive_member。当前 Austin labels 必须含 time、event_type；legacy 必须含 long_stay_30d。所有 labels 必须有正确 matrix_row。

```bash
export DATA_ROOT=/absolute/path/to/furcast-inputs
export DATA_MODE=prepared
bash scripts/run_reference_containers.sh
```

这条命令构建镜像、执行输入检查、运行全部五个 baseline、检查每个退出码、保存日志。prepared 模式复用数据处理结果，不应宣称它重新执行了原始数据清洗。

## 路线 B：原始数据 → 容器预处理 → 五个 baseline

```text
/path/to/furcast-inputs/
├── raw/
│   ├── wter-evkm.json
│   ├── 9t4d-g238.json
│   ├── pyqf-r2dc.json
│   ├── gsvs-ypi7.json
│   └── oxford_annotations.tar.gz
├── oxford_images.tar.gz
├── stanford/
│   ├── images.tar
│   ├── annotation.tar
│   ├── lists.tar
│   └── download_manifest.json
└── petfinder/   # 官方完整解压目录，见 RUNBOOK.md
```

```bash
export DATA_ROOT=/absolute/path/to/furcast-inputs
export DATA_MODE=raw
bash scripts/run_reference_containers.sh
```

raw 模式使用已有 run_data_pipeline.py 的固定快照日期；请确保输入版本与实验设计一致。完整图片审计和跨来源近重复搜索需要较长时间及足够磁盘/内存。训练容器只在必需预处理阶段全部成功后启动，Pawpularity 缺失不会阻塞。缺少 Austin 任一组数据会阻止训练，不会把零阶段完成当作成功。

不要用 `--abort-on-container-exit`：预处理是正常结束的一次性任务，该参数会提前结束其他任务。脚本为每个任务单独检查退出码。

## 输出及复现

默认 artifacts/<RUN_ID>/ 下有：

- preflight.json：模式及数据目录。
- prepared/：raw 模式的新预处理产物。
- 各任务目录中的 model.joblib、metrics.json、run_config.json、predictions_validation.csv、predictions_test.csv。
- build.log、containers.log、container-status.txt：构建、运行和退出状态证据。

脚本自动生成唯一 RUN_ID；也可 `export RUN_ID=experiment-001`。每次运行必须用新 ID，避免覆盖。输出包含逐行信息与模型，不会加入 Git；提交时整理无敏感信息的汇总指标与日志。input_sha256 记录实际输入文件内容；旧数据包中的拟合预处理器也需与矩阵保持配套保存。

```bash
# 只构建和执行测试
export RUN_ID=tests
# DATA_ROOT 仍需指向一个存在的目录，测试本身不使用真实数据。
docker compose -f compose.reference.yaml build preprocessing
docker compose -f compose.reference.yaml run --rm tests

# 跑单项任务，会自动先完成 preprocessing
export RUN_ID=one-adoption-run
docker compose -f compose.reference.yaml up adoption
```

## 直接使用已有模型，不重新训练

本次新生成的 model.joblib 有版本化 bundle。把模型放在 DATA_ROOT/models/ 下：

```bash
export RUN_ID=predict-001
docker compose -f compose.reference.yaml run --rm inference python -m baselines.predict \
  --model /data/models/adoption.joblib \
  --matrix /data/prepared/petfinder_adoption/X_test.npz \
  --output /outputs/predict-001/predictions.json
```

breed 使用 `--image /data/example.jpg` 替代 --matrix。表格输入必须已经过训练时的同一预处理器；不能直接提供任意 CSV。品种输出为数据集原 class_id，名称需查对应清单。只加载可信团队模型，joblib 可以执行代码。

要对本次 bundle 重新评估而不训练：

```bash
docker compose -f compose.reference.yaml run --rm inference python -m baselines.run \
  --task adoption --data-dir /data/prepared/petfinder_adoption \
  --model /data/models/adoption.joblib --output-dir /outputs/re-evaluation-001
```

**其他组员的 .pt/.pth 或不同 joblib 不会自动兼容这个 bundle。** 接入已有模型需要其模型结构/加载代码、依赖、训练时预处理、标签映射和输入样例。保持原接口即可：在独立 Dockerfile 中增加对应依赖，在 Compose override 中覆盖该任务的 build/command，挂载模型和数据，无需统一训练接口。只有已知格式的模型才应由本推理入口加载。

## 验证状态与限制

见 reports/container_validation.md。合成集测试仅验证工程链路，不能证明真实数据已处理或模型效果。最终交付还需真实数据端到端日志、运行容器截图及团队实际 baseline 的集成验证。

实现参考：[uv Docker 文档](https://docs.astral.sh/uv/guides/integration/docker/)、[Compose 启动依赖](https://docs.docker.com/compose/how-tos/startup-order/)。

## 你提供的 Google Drive 交接包

已检查该文件夹的顶层文件和 starter ZIP 内容：starter 内的三个 joblib 都是 train_fitted_preprocessor，并没有预测模型。它的 austin_current_arrays 仍是旧版二元标签，不可直接传入本次 current 服务。提供了导入脚本从同一冻结快照重建新版标签。

先下载并解压 starter；将 Oxford 和 Stanford 的所有 .partNN 下载到同一目录，然后用仓库中的校验恢复脚本分别还原三个 ZIP：

```bash
uv sync --locked --python 3.11
uv run --locked python restore_drive_archives.py --parts-dir /path/to/parts --out /path/to/restored --archive Oxford_Pet_Images_Part_1.zip
uv run --locked python restore_drive_archives.py --parts-dir /path/to/parts --out /path/to/restored --archive Oxford_Pet_Images_Part_2.zip
uv run --locked python restore_drive_archives.py --parts-dir /path/to/parts --out /path/to/restored --archive Stanford_Dogs_224_Preprocessed.zip
uv run --locked python scripts/import_handoff.py \
  --starter-dir /path/to/FurCast_Data_Starter \
  --images-dir /path/to/restored \
  --out /path/to/new-furcast-inputs
export DATA_ROOT=/path/to/new-furcast-inputs
export DATA_MODE=prepared
bash scripts/run_reference_containers.sh
```

导入会复制所需既有结果、验证并恢复 Oxford 原图、复制 Stanford 图片包、重建 current Austin，不重新拟合历史 PetFinder/legacy 预处理。保留原包及校验信息。至少预留数 GB 磁盘空间。不要执行交接 ZIP 内的任意代码；上述脚本执行的是当前仓库版本。

合成流程复验（不需要真实数据）：

```bash
uv run --locked python scripts/make_smoke_data.py --out artifacts/new-smoke-inputs
export DATA_ROOT="$PWD/artifacts/new-smoke-inputs"
export DATA_MODE=prepared
bash scripts/run_reference_containers.sh
```

## 一条命令复用全部已训练参考模型

将本次生成的五个 bundle 放在 DATA_ROOT/models/，命名为 oxford.joblib、stanford.joblib、adoption.joblib、austin-legacy.joblib、austin-current.joblib：

```bash
export DATA_ROOT=/absolute/path/to/furcast-inputs
export DATA_MODE=prepared
export MODEL_MODE=reuse
bash scripts/run_reference_containers.sh
```

各服务加载模型进行 validation/test 评估，不调用 fit，也不会生成新的 model.joblib；run_config.json 记录源模型哈希。首次训练用 `export MODEL_MODE=train`。这项批量复用仅适用于本次 bundle 格式，其他成员模型仍需对应加载代码与依赖。

固定参考模型参数：LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000, random_state=215)，默认类别权重；StandardScaler(with_mean=False)。图片特征为 8×8 RGB + 三通道各 16 桶直方图，共 240 维。没有预训练权重、随机增广或超参数搜索。该模型较弱，尤其不能依据 Austin 的普通 accuracy 宣称有效识别慢离院样本，应同时查看 balanced accuracy、macro-F1。

脚本按 RUN_ID 创建隔离的 Compose 项目，避免不同运行相互重建容器。运行结束输出项目名；例如检查本次项目用 `docker compose -f compose.reference.yaml -p furcast-real-baselines-002 ps -a`。直接执行 docker compose -f compose.reference.yaml 命令时仍使用默认项目名。`.env.example` 可用于直接 Compose 命令；使用运行脚本时请显式 export DATA_ROOT、DATA_MODE、MODEL_MODE 和可选 ARTIFACT_ROOT，以使主机日志目录与容器挂载一致。

## 本机已经准备好的数据和模型

本次执行已将授权数据整理到仓库内被 Git 忽略的 `artifacts/team-inputs/`，五个真实数据参考模型位于其 models/ 子目录。从仓库根目录可以直接运行：

```bash
export DATA_ROOT="$PWD/artifacts/team-inputs"
export DATA_MODE=prepared
export MODEL_MODE=reuse
bash scripts/run_reference_containers.sh
```

完整首次训练证据在 `artifacts/real-baselines-002/`；汇总见 `reports/container_validation.md`。这些本机文件不随 git clone 分发，其他成员需要按前述步骤获取与导入授权数据。
