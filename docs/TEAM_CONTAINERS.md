# 团队实际 baseline：容器入口

默认 `bash scripts/run_containers.sh` 使用品种、Adoption、Austin 与 Pawpularity 实际分支。Pawpularity 的独立依赖、数据重建和运行说明见 [PAWPULARITY_CONTAINERS.md](PAWPULARITY_CONTAINERS.md)。不会切换当前分支或自动合并其他人的修改。`team_sources.json` 固定各来源的完整 commit；`scripts/sync_team_sources.py` 从本地 Git 对象导出到被忽略的 team_components/，每个模型在独立镜像中运行，避免模块名和依赖冲突。新 clone 需要先 `git fetch origin`，然后运行入口。

| 来源分支 | 实际任务 | 容器 |
|---|---|---|
| breed-identification | 原有 EfficientNet-B3 / Oxford 37 类；直接加载正式权重 | breed-evaluate、可选 breed-api |
| adoption_prediction | AdoptionSpeed∈{3,4} 的慢领养风险，原有四候选验证选择及冻结 test 评估 | adoption |
| aurfu-LOS-predict | competing risks、lookup、CS-Cox、Ridge 与完整随访 Ridge | austin-preprocessing → (austin-eda、austin-train) → austin-evaluate |

Stanford 的历史预处理结果保留，但这三个分支没有可接入的独立 Stanford 交付模型，默认不会用此前新增的参考模型冒充它。Austin 使用原有竞争风险实现，不再使用参考流程的 30 天二元分类近似。

## 本机一条命令

Docker Desktop 启动后，从仓库根目录执行：

```bash
bash scripts/run_containers.sh
```

本机默认读取：

- DATA_ROOT：`$PWD/artifacts/team-inputs`，包含 prepared/petfinder_adoption/ 的九个原始处理后文件。
- SOURCE_ROOT：`$PWD/artifacts/drive-handoff/starter`，包含 raw/pyqf-r2dc.json 和 raw/gsvs-ypi7.json。
- 输出：`artifacts/<自动生成的 RUN_ID>/`。

其他机器需要先按 [数据导入说明](CONTAINERS.md) 获取授权数据。也可以自己 export DATA_ROOT、SOURCE_ROOT、RUN_ID、TEAM_OUTPUT_ROOT。

`TEAM_MODE` 可选：

- `auto`（默认）：有同样代码提交和输入哈希的成功团队运行时复用，否则训练。
- `train`：按照原分支代码训练 Adoption 和 Austin；品种仍复用交付的 B3 权重。
- `reuse`：必须有本机匹配成功记录；复制保存模型和必要产物到新运行目录，重新评估，不调用训练。

```bash
TEAM_MODE=reuse bash scripts/run_containers.sh
TEAM_MODE=train bash scripts/run_containers.sh
```

成功运行的索引在 artifacts/team-latest.json。旧的 MODEL_MODE、DATA_MODE 只用于参考流程，不控制团队入口。Adoption/Austin 分支没有提交它们已训练的 joblib，因此本次首次运行从原代码复现训练，后续即可复用。若需使用其他机器上的旧权重，需连同原 run manifest、特征与数据版本记录一起交接，不能只提供一个不同格式的 joblib。

## 镜像与来源

- 品种：保留原代码和 B3 权重。容器专用 CPU lock 位于 containers/team/breed-env/，沿用分支模型/核心库版本，通过官方 PyTorch CPU index 避免下载 CUDA；没有修改模型结构、预处理或权重。
- Adoption：原 pyproject.toml / uv.lock，原训练与 test 评估模块。适配器只负责串联原入口、选择本次唯一输出目录。
- Austin：原 pyproject.toml / uv.lock，包含 train 依赖组。Linux ARM 需要构建 scikit-survival/ecos，因此镜像增加 build-essential。使用原分支代码从冻结快照重建特征，保证预处理器与训练环境一致。

每个容器都有对应 pyproject.toml 和 lock；Git 提交、原始输入哈希、依赖版本、模型哈希及结果分别保留在 team_sources.json、team_run.json 和各组件的原始 manifest 中。每次运行的 Compose 项目由 RUN_ID 隔离。

## 运行已有的上传页面/API

```bash
bash scripts/start_team_demo.sh
```

打开 http://127.0.0.1:8000，上传 JPEG/PNG。页面、API、模型均来自 breed-identification 分支。端口可通过 BREED_PORT 更改。默认只监听本机。模型是37类封闭分类，不支持任意未知/混血品种。

```bash
BREED_PORT=8001 bash scripts/start_team_demo.sh
# 停止服务
TEAM_OUTPUT_ROOT="$PWD/artifacts/team-demo" TEAM_MODELS_ROOT="$PWD/artifacts/team-demo" \
DATA_ROOT="$PWD/artifacts/team-inputs" SOURCE_ROOT="$PWD/artifacts/drive-handoff/starter" \
docker compose -p furcast-team-demo stop breed-api
```

## 验证与范围

Pawpularity 已完成真实原始数据重建、模型训练与容器复用验证，见 [照片模型验证报告](../reports/pawpularity_container_validation.md)。

见 [实际分支验证报告](../reports/team_container_validation.md)。品种默认重新评估原分支的95张外部照片（86张计分），不是重新计算整个 Oxford test，也没有重新训练 B3；完整 Oxford test 历史成绩应引用分支 provenance。原分支训练/完整评估命令仍能通过对应镜像运行。

本次跑通了 Austin 原始快照到模型评估，以及 Adoption 已处理输入到模型训练/评估。完整 Oxford/Stanford/PetFinder 原始数据获取与预处理仍由现有数据流程承担；不要把这一验证描述为全部来源从互联网下载到最终应用的完整执行。

旧参考模型入口：`bash scripts/run_reference_containers.sh`，配置为 compose.reference.yaml，结果见 reports/container_validation.md。那些较低的参考模型分数不代表团队实际模型。


Adoption/Breed preprocessing is now run before model stages by default. See [raw inputs, commands, and validation limits](ADOPTION_BREED_PREPROCESSING.md). Adoption currently validates prepared data; full raw verification requires the official dataset.


## Linux 输出目录权限

所有 shell 入口自动传入当前用户的 UID/GID，容器以相同数字身份写入挂载的输出目录。这样在原生 Linux 上也无需放宽目录权限或恢复 root capabilities。直接使用 Compose 时请先执行 `export FURCAST_UID="$(id -u)" FURCAST_GID="$(id -g)"`，并自行创建所需输出目录。
