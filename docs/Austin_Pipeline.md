# Austin GCP Pipeline：与课程一致的三阶段实现

## 本次实现与课程如何对应

当前主入口是 **`src/ml-workflow/austin_los/cli.py`**，完整 DAG 现在为：

```mermaid
flowchart LR
    A[Data Collector：公共 API 原始 JSON] --> B[Data Processor：标签、划分、特征数组]
    B --> C[Model Training：Vertex 训练、评估、W&B]
    C -. 后续加入 .-> D[Model Deploy]
```

这次已经替换先前“Data Validation → Training → Evaluation Collection”的主流程。
历史版本和旧证据保留供追溯，`src/ml-workflow/austin_los/gcp/cli.py` 转发到新入口。
新的完整流程中没有额外的指标汇总节点，也没有使用固定 v1 数组绕过预处理。

[课程参考](https://github.com/dlops-io/ml-workflow)的模式是组件分别运行，再用 KFP
串联。当前实现连命令形式也保持接近：

| 课程 | Austin 对应 |
|---|---|
| `src/data-collector`、`cli.py --search` | 同路径、同命令，下载 Austin 当前系统两张公共数据表 |
| `src/data-processor`、`cli.py --clean` | `src/data-processor/austin_los`、同命令，保留仓库的多模型目录结构 |
| `src/model-training`、`cli.py --train` | `src/model-training/austin_los`、同命令，提交既有 Vertex 训练镜像 |
| `src/ml-workflow/austin_los`、`cli.py --pipeline` | 同路径、同命令，编译 YAML 并提交一次 PipelineJob |
| `Model Deploy` | 后续加入；当前不部署服务 |

配置继续使用 `milestone3-gcpsetup` 同步来的 **`config/gcp.env`**。
本次没有切换分支或覆盖团队的训练代码。`milestone3-cloudrun` 是后续部署参考，
不因这次编排而合并部署分支；当前本地没有该分支引用，之前中断的 fetch 没有完成。

## 先理解四个概念

**容器**保存代码和依赖。比如 Processor 镜像包含 pandas、scikit-learn 和 Austin
预处理模块，能在笔记本 Docker 或 Vertex 执行相同命令。

**Component**定义一步的输入、执行命令和输出。Collector 的输出是 GCS 原始目录 URI，
不是把所有 JSON 内容塞进 Pipeline 参数。

**Pipeline**定义依赖：`processor.after(collector)` 表示采集成功才能开始预处理。
除执行顺序外，还显式传递输出：训练的数据输入来自 Processor 的 `data_uri`。

**PipelineJob**是一次完整运行，训练节点内部还会创建一个 **CustomJob** 执行模型计算。
因此“提交一次 Pipeline”与“内部创建训练作业”并不冲突。编译 YAML 本身不会启动云端作业。

## 每一步真正做了什么

1. **Data Collector** 调用现有 `fetch_public.py`，下载 `pyqf-r2dc`（intake）和
   `gsvs-ypi7`（outcome）。检查下载条数、前后更新时间，保存原始 JSON、元数据及 SHA256。
   `--search` 是与课程一致的命令名称，不表示搜索奶酪图片。
2. **Data Processor** 校验原始文件哈希，调用 `furcast_data austin` 和
   `export_competing_arrays`。生成 episode、删失/竞争事件标签、固定时间划分、
   仅用 train 拟合的特征矩阵，并发布文件哈希、split-ID 和原始数据来源清单。
3. **Model Training** 调用已经实现的 `los-cox-train`，加载本次 Processor 输出，
   训练 `km_baseline`、`cox_cs` 或 `lgbm`，记录 validation 指标和 W&B，保存模型。
   不传 `--eval-test`，不自动部署模型。

输出按运行隔离：

```text
gs://<bucket>/austin/workflow-runs/austin-<uuid>/
  raw/                         # 原始 JSON 与 manifest
  processed/                   # 本次新生成的数组、preprocessor、manifest
  models/<model>/<wandb-id>/    # model.joblib、metrics.json、config.yaml、schema.json
  pipeline/                    # Vertex Pipeline artifacts
  staging/                     # 训练提交暂存目录
```

现有目录禁止覆盖。写入前预留运行前缀，完成清单最后上传；失败重试请使用新运行 ID。
如果 API 在下载期间变化，采集失败并阻止后续阶段。两个公共表分别校验，不能把它当作
数据库的跨表原子快照。

## Part 0：准备一次

在**宿主机终端、仓库根目录**执行：

```bash
set -a
source config/gcp.env
set +a
gcloud auth login
gcloud auth application-default login
gcloud auth configure-docker "${REGION}-docker.pkg.dev"

# 手动逐步运行时，三个容器共用同一个 ID
export AUSTIN_RUN_ID="manual-$(date -u +%Y%m%dT%H%M%SZ)"

# 查看已发布训练镜像，选择与已验收代码对应的 digest
gcloud artifacts docker images list "$AR_REPO/austin-los-train" --include-tags
export AUSTIN_TRAINING_IMAGE="$AR_REPO/austin-los-train@sha256:替换为真实摘要"
```

`auth login` 供 gcloud 使用；ADC 供容器内 Python 使用。shell 脚本只读挂载 ADC 文件，
不将凭据放进镜像。W&B API key 继续由训练作业使用服务账号从 Secret Manager 读取。

完整 Pipeline 由服务账号提交子训练作业，因此该账号还需要对训练服务账号的
`iam.serviceAccounts.actAs` 权限。本项目两者都是 `furcast-ml`，由管理员在该账号上
给自身绑定 `roles/iam.serviceAccountUser`。实际修复命令见
[三阶段验证记录](evidence/ms3/austin_pipeline/THREE_STAGE_VERIFICATION.md)。
本机能够独立提交训练，不代表 Pipeline 服务账号也具有该权限。

不要在换容器时另开一个没有这些环境变量的终端；如需另开，请重新设置相同运行 ID 和镜像。
`docker-shell.sh` 自动加载团队配置，默认构建 linux/amd64，适用于 ARM Mac 到云端 CPU。

## Part 1：分别运行每个组件

以下每段从仓库根目录进入；`exit` 退出容器后，`cd` 回仓库根目录。

### 1. Data Collector

```bash
cd src/data-collector
sh docker-shell.sh
python cli.py --search
exit
cd ../..
```

输出：`$DATA_BUCKET/austin/manual-runs/$AUSTIN_RUN_ID/raw`。
也可显式使用 `python cli.py --search --output-uri gs://.../raw`。

### 2. Data Processor

```bash
cd src/data-processor/austin_los
sh docker-shell.sh
python cli.py --clean
exit
cd ../../..
```

默认读取上一步的 raw，输出同一运行目录下的 processed。显式参数示例：

```bash
python cli.py --clean --raw-uri gs://你的桶/某次运行/raw \
  --output-uri gs://你的桶/某次运行/processed
```

### 3. Model Training

```bash
cd src/model-training/austin_los
sh docker-shell.sh
python cli.py --train --model cox_cs
exit
cd ../../..
```

该 shell 是提交训练的控制环境，实际拟合仍在 Vertex CustomJob；与参考 Part 1
的 serverless training 一致。默认读取上一步 processed，可传 `--data-uri` 指定。
终端等待完成，`/workspace/austin-<uuid>.json` 保存状态及模型目录。

“独立运行”表示不需要 Pipeline 调度，不表示没有输入依赖。Processor 需要已经存在的 raw，
Training 需要已经存在的 processed。

## Part 2：发布数据组件镜像

在**宿主机、仓库根目录**执行：

```bash
export AUSTIN_COLLECTOR_IMAGE=$(sh src/data-collector/docker-build-push.sh)
export AUSTIN_PROCESSOR_IMAGE=$(sh src/data-processor/austin_los/docker-build-push.sh)
```

返回的是 Artifact Registry 的不可变 digest URI。发布失败时先看错误；不要把空字符串
当作成功的镜像地址。常见的 `anonymous token / 403` 是尚未执行前面的
`gcloud auth configure-docker`，不一定是训练服务账号权限问题。

已有训练镜像可复用；训练代码改变时用既有 `scripts/build_push.sh` 重新发布，再查询 digest。
正式提交证据应先提交源代码再构建，让 `GIT_SHA` 与代码匹配；开发中脏工作区会标为 `-dirty`。

## Part 3：用 Vertex Pipeline 自动串联

三个镜像环境变量已在宿主机设置后：

```bash
cd src/ml-workflow/austin_los
sh docker-shell.sh
python cli.py --pipeline --compile-only   # 可选，只编译
python cli.py --pipeline                  # 真正提交三阶段运行
```

切换模型只需：

```bash
python cli.py --pipeline --model lgbm
```

Workflow 容器编译 `/workspace/pipeline.yaml`，提交一个 PipelineJob，并自动创建新的
运行前缀。即使宿主机还设置了 Part 1 的 `AUSTIN_DATA_URI`，完整 Pipeline 也会忽略它，
使用 **当前 Processor 节点的输出**，避免误训练旧数据。

`--compile-only` 可不设镜像做结构演示，此时 YAML 中是 `compile-only` 占位镜像；
真正提交时必须提供三个有效 digest，CLI 会重新编译。云端作业读取 Artifact Registry，
看不到笔记本上未推送的镜像。

### 工作目录与日志

容器 `/workspace` 使用 Docker 命名卷 `furcast-austin-workflow`，退出后文件仍在，
也避免了外接卷无法 bind mount 的问题。在 workflow 容器内用 `ls /workspace` 查看。
在宿主机 `src/ml-workflow/austin_los` 目录导出编译文件：

```bash
sh docker-shell.sh cat /workspace/pipeline.yaml > /tmp/austin-pipeline.yaml
```

Pipeline 提交输出 Console URL；在 Vertex Pipelines 查看三个节点，在 Vertex Training
查看训练 CustomJob，节点或作业的 View logs 进入 Cloud Logging。
W&B 保留同一 run 的数据版本、配置、指标和模型 artifact。

如关闭了提交终端，可在 Workflow 容器中只读查询已有运行，避免重复提交：

```bash
python status.py --job-id austin-替换为实际运行ID
```

## 教学例子：为什么不能声称复现旧 v1

本次真实采集和预处理得到 7,399 条 train、5,745 条 validation、86 个特征。
旧 v1 是 7,398 / 5,755。虽然时间截点没改，公共 API 的历史记录可能更新，因此样本集合会变。
新的数据被标为 `pipeline-<hash>`，不会复用 `v1` 名称，也不能把新旧指标差异都解释成模型改善。

Processor 保留既有截点：train 截止 2026-01-01、validation 截止 2026-07-01、test 观察到
2026-10-11。它会生成 test 数组，但训练不读取 test 数组做调参或评估。校验/审计结果不等于
独立 test 成绩，也不保证模型适合生产部署。

现有 trainer 强制读取 manifest 的 `dvc_md5` 字段。新 Pipeline 为兼容该接口填入文件清单的
内容指纹，并明确记录 `fingerprint_source=pipeline-content-manifest-md5-not-dvc`；
这不是声称已创建新的 DVC 版本。原始 SHA256、processed 文件哈希和 split-ID 哈希同时保留。

## 模型与后续部署

- `km_baseline` 是总体 Aalen–Johansen 参照；`cox_cs` 是竞争风险 Cox；`lgbm` 预测给定
  landmark 后 30 天的领养概率。
- 例如动物观察到第 20 天仍在所而观察结束，不应直接标为“90 天内不领养”；它是删失样本。
- Brier 衡量概率误差，BSS 衡量相对基准改善，C-index/AUC 衡量排序；排序好不保证校准好。
- Cox/LGBM 使用 validation 选择参数，报告的 validation 指标不是独立 test 结果。

后续 `Model Deploy` 应读取本次 `models/<model>/<wandb-run>/` 和匹配的 processed
preprocessor，按照服务输入 schema 构建 Cloud Run 服务，然后用真实请求验收。
现阶段没有部署节点，不会创建常驻预测 Endpoint。

## 验证范围

- 单元/契约测试覆盖三节点 DAG、输出参数传递、采集变化检测、文件哈希、禁止覆盖、
  预处理失败阻断和 manifest 生成。
- Part 1 的 Collector、Processor、Training 均已独立运行成功。
- 完整 Pipeline 的三个节点已全部成功；实际运行、IAM 修复与产物见
  [三阶段验证记录](evidence/ms3/austin_pipeline/THREE_STAGE_VERIFICATION.md)。
- 旧 [Part 1 验证记录](evidence/ms3/austin_pipeline/PART1_VERIFICATION.md) 是先前固定 v1 工作流的证据，
  不作为新三阶段 Pipeline 的验收证据。

## 目录整理与复用 combined 数据

Austin 编排入口统一位于 `src/ml-workflow/austin_los/`，不再另设 `src/workflow`。
此目录中的 `cli.py`、`data.py`、`model.py` 分别负责命令/编排、数据组件、训练组件；
`Dockerfile`、`docker-shell.sh` 和公共 shell 脚本负责运行环境。
既有 `run_product_v1.py` 保留，`gcp/` 中历史实现仅供追溯。

`config/gcp.env` 新增：

```bash
AUSTIN_EXISTING_DATA_URI=gs://ac215-furcast/processed/austin_los/combined_competing/v1/
```

这是已经预处理好的训练数据，应接在 Model Training 的 `data_uri` 输入上，
不能交给期待原始 intake/outcome JSON 的 Data Processor。

从宿主机仓库根目录执行：

```bash
set -a
source config/gcp.env
set +a
export AUSTIN_TRAINING_IMAGE="$AR_REPO/austin-los-train@sha256:3490d74bfcbf1fc1501353c4ee03475b647ccf98302ab78bb6926061bd97b9ac"
cd src/ml-workflow/austin_los
sh docker-shell.sh
# 以下在容器内执行
python cli.py --pipeline --use-existing-data --compile-only
python cli.py --pipeline --use-existing-data
```

此模式只有一个训练节点，不需要采集/处理镜像。可用
`--data-uri gs://.../另一个版本` 显式覆盖配置路径。
普通 `python cli.py --pipeline` 仍是三阶段，使用 Processor 新生成的数据。
为了避免歧义，完整三阶段模式不接受显式 `--data-uri`；需要同时给出 `--use-existing-data`。

独立训练输入优先级为：显式 `--data-uri` > `AUSTIN_DATA_URI` > `AUSTIN_EXISTING_DATA_URI`。
`AUSTIN_RUN_ID` 会生成手动数据路径，因此要明确使用 combined 数据时，在训练容器中执行：

```bash
python cli.py --train --data-uri "$AUSTIN_EXISTING_DATA_URI"
```

目录迁移后应重新构建/发布数据组件镜像再运行完整三阶段；旧镜像中的代码不会自动更新。
之前三节点云端成功的证据仍属于迁移前镜像，不能当成这次 combined 数据运行的结果。
