# FurCast 容器化工作说明

逐项新增文件清单见 [Containerization 分支文件清单](CONTAINERIZATION_CHANGE_LIST_ZH.md)。

记录日期：2026 年 10 月 19 日。本文依据当前本地代码和已保存的实际运行记录，说明本次容器化接入完成了什么，以及尚未完成的部分。

**目前四个团队模型已接入独立 Docker 环境，可以用一条命令运行。真实数据训练、已有模型复用和评估均有执行记录。Adoption 从原始表格重新生成特征矩阵的无图片流程尚未接通；全新 clone 复现和 GitHub 提交整理也尚未完成。**

## GCP 验证更新（2026-10-19，美东）

四模块已在一台新的 Debian 13／x86_64 Compute Engine 实例完成从 GitHub clone、镜像构建、首次训练到保存模型复用的验证。训练和复用各七个服务全部退出码为 0，10 个保存模型及配套产物哈希相同。原生 Linux 输出权限和 PyTorch 数字 UID 缓存问题已修复并推送到 `containerization` 分支；测试代码提交为 `4389aafa52a741cbff603586cf076ddad3ca1caf`。

以下原始总结中的“全新 clone 尚未验证”现已由这次验证补齐，其他未完成项仍保留。详情见 [GCP 验证报告](../reports/gcp_container_validation.md) 和 [云端运行说明](GCP_CONTAINER_RUNBOOK_ZH.md)。

## 1. 本次工作的范围

接入团队已有的模型和预处理代码，编写 Dockerfiles、Compose、运行适配器、模型复用逻辑和验证文档。四个模型的算法、训练方案和历史权重来自团队分支；不能把已有模型开发成果计为本次新增的容器化工作。

| 模块 | 来源分支 | 容器使用的实现 |
|---|---|---|
| Breed identification | `breed-identification` | Oxford 37 类 EfficientNet-B3，加载已交付权重 |
| Adoption | `adoption_prediction` | 表格 Logistic Regression，预测 AdoptionSpeed 属于 3 或 4 的慢领养风险 |
| Austin | `aurfu-LOS-predict` | lookup、CS-Cox、Ridge 等原有停留时间／竞争风险 baseline |
| Pawpularity | `model/pawpularity-photo-baseline` | 冻结 EfficientNet-B0 编码器＋StandardScaler＋Ridge |

来源的完整提交哈希记录在 [team_sources.json](../team_sources.json)。[sync_team_sources.py](../scripts/sync_team_sources.py) 从固定 Git 提交导出代码到被忽略的 `team_components/`，不切换当前分支。这个方式是接入固定快照，并非已合并或推送所有模型分支。

早期另外创建的轻量参考 baseline 仍保留在 `compose.reference.yaml`，但不属于现在默认的团队四模型入口；其指标不代表团队正式模型。

## 2. 已完成的容器基础设施

| 工作 | 实现及作用 |
|---|---|
| 四个模型独立镜像 | 位于 [containers/team/](../containers/team/)，隔离不同模型的依赖和模块名 |
| 锁定 Python 环境 | 使用各组件的 `pyproject.toml`／`uv.lock`，Docker 构建时通过 uv 安装；Breed 额外提供 CPU wheel 锁定环境 |
| 编排模型阶段 | [compose.yaml](../compose.yaml) 定义训练、评估和可选 API／预测服务；Austin 的评估等待训练成功 |
| 编排预处理检查 | [compose.preprocessing.yaml](../compose.preprocessing.yaml) 定义 Breed 原始图片恢复校验、Adoption 已处理数据校验及现有完整原始数据处理入口 |
| 一键启动 | [run_containers.sh](../scripts/run_containers.sh) 调用 [run_team_containers.sh](../scripts/run_team_containers.sh)，串联数据准备、构建、运行和退出码检查 |
| 数据与镜像分离 | 模型运行使用挂载的数据和输出目录；原始业务数据不打包进镜像。Breed 交付权重和小型外部评估照片随其代码快照进入镜像；Pawpularity 官方预训练权重在构建时缓存 |
| 运行时隔离 | 批处理服务禁用网络、根文件系统只读，使用临时目录和明确的可写输出挂载；本地 API 单独开放端口 |
| 版本记录 | 固定源代码 commit，并在运行清单／组件产物中记录数据、模型哈希、参数和指标 |
| 结果留存 | 每次运行使用独立输出目录，保存构建日志、容器日志、退出状态和各模块结果；失败退出，不把启动成功当作任务完成 |

构建镜像、首次获取源代码或权重可能需要网络；已准备好输入后的批处理运行使用离线容器。

## 3. 四个模块分别完成了什么

### Breed identification

- 配置独立 CPU 镜像，保留团队 B3 模型结构、权重和图片变换。
- 验证原始 Oxford 压缩包哈希，恢复冻结清单中的 7,321 张有效图片。
- 用原分支审计代码逐张核对图片哈希、解码、类别和划分；使用固定的 2,922／730／3,669 个训练／验证／测试样本，不重新随机划分。
- 验证三个划分的图片变换均生成有效的 `3×300×300` 张量，并各选一张图片调用已保存模型。
- 接入原分支外部照片评估：95 张照片、86 张计分，Top-1 88.37%、Top-3 97.67%。
- 容器内验证上传页面、健康检查和真实图片 API 请求。

**范围：** 原始图片处理步骤主要是恢复、冻结清单审计和模型变换验证；没有重新执行一套独立的清洗决策，也没有重新训练 B3 或重跑全部 Oxford 测试集。Oxford 历史成绩须引用原分支记录。

### Adoption

- 配置独立镜像，接入原分支训练和测试评估入口。
- 使用与模型原始快照一致的九个输入文件，验证 SHA-256、矩阵形状、标签和分组隔离。
- 在容器中实际复现训练，比较 prior baseline 和不同 C 的 Logistic Regression，再进行冻结测试评估。
- 实现已训练模型复制、复用和重新评估；测试 AP 约 0.6000、ROC-AUC 约 0.6142。这些数值只描述对应冻结快照。

**重要澄清：** 当前模型是纯表格模型，使用物种、品种、性别、颜色、体型、毛长、州和年龄等字段，不读取照片。

本地 `starter/raw/petfinder_adoption/` 已有原始训练表（14,993 行）、官方测试表（3,972 行）和类别映射。`starter/results/` 已有图片审计清单、重复检测结果、冻结划分及特征矩阵。因此，不能将现状描述为“缺少原始 CSV”或“训练必须提供照片”。

**尚未完成：** 当前默认预处理服务只校验现有特征矩阵，报告记录 `mode: prepared`、`raw_rebuilt: false`。现有完整原始处理入口将图片审计和照片导出绑定在一起，仍要求原始图片；还需支持“原始 CSV＋冻结图片审计／重复检测结果 → 只做表格预处理 → 新矩阵 → 训练／评估”。这条无图片重建流程尚未实际跑通。复用的图片审计必须作为有版本的输入记录，且新矩阵需要核对原模型的数据契约，不能直接修改哈希绕过检查。

### Austin

- 配置原分支依赖环境，包括 Linux ARM 生存分析依赖构建所需编译工具。
- 实际运行冻结原始 JSON → 清洗和事件配对 → 特征／竞争风险标签 → EDA／训练 → 评估。
- 使用 Compose 保证预处理成功后才运行 EDA 和训练，训练完成后才运行评估。
- 首次真实训练及随后保存模型复用均通过；原分支四个 baseline 产物有哈希验证记录。
- CS-Cox 对应验证集 90 天 Brier 约 0.212459，Brier skill score 约 0.163194。

**范围：** 复用模式会复制已保存的预处理产物和模型，不会每次重新清洗或拟合。该分支的可选 landmark／snapshot 分析不属于默认入口。

### Pawpularity

- 配置独立 CPU 镜像，构建时缓存官方预训练编码器权重，运行时无需下载。
- 在容器中从真实原始 ZIP 重建处理包，使用冻结的跨来源指纹输入；产生 7,811 张处理后照片，划分为 4,689／1,562／1,560。
- 重建的照片 ZIP 和四个模型输入文件与原分支预期哈希一致。
- 修复临时文件与输出挂载跨文件系统时的原子重命名问题，保留原处理算法。
- 实际运行原模型训练，验证集 RMSE 约 19.1481、MAE 约 14.0669，选择 Ridge alpha=10000。
- 完成保存模型校验、模型复用和单张照片离线推理；复用时不重新拟合。

**范围：** 验证集用于超参数选择，保留测试集没有评分。输出是照片／资料受欢迎程度分数，不是领养概率。Pawpularity 尚未接入网页。

## 4. 如何运行，是否会重新训练

从仓库根目录、Docker Desktop 已启动且数据准备好的情况下执行：

```bash
bash scripts/run_containers.sh
```

一次命令覆盖四个模块，不等于只有四个容器。Austin 含多个阶段，默认模型流程有七个服务，另有预处理检查。不同模块可以并行，有依赖的阶段按顺序执行。

| 模块 | 默认模型行为 |
|---|---|
| Breed | 始终加载交付的 B3 权重，不重新训练 |
| Adoption、Austin | `TEAM_MODE=auto`：源提交与输入哈希匹配已有成功记录时复用，否则训练 |
| Pawpularity | 独立解析数据包与模型缓存；找到有效保存模型时复用，否则训练；使用它自己的版本校验 |

仅打开 Docker Desktop 不会触发训练。运行脚本时，即便复用模型，仍可能执行审计、预测和评估。默认复用已存在的 Pawpularity 处理包，不会每次重新处理原始 ZIP。

强制训练 Adoption、Austin 和 Pawpularity：

```bash
TEAM_MODE=train PAWPULARITY_MODE=train bash scripts/run_containers.sh
```

Breed 仍加载已有权重。数据准备、独立运行和预测命令分别见 [团队运行说明](TEAM_CONTAINERS.md)、[Pawpularity 说明](PAWPULARITY_CONTAINERS.md) 和 [预处理说明](ADOPTION_BREED_PREPROCESSING.md)。历史文档中的缺失数据描述以本文上述澄清为准。

## 5. 实际验证和证据

最近一次完整集成验证为 `preprocess-integration-001`：Breed 原始图片校验与 Adoption 现有数据校验通过，后续七个模型流程服务全部退出码为 0。本次使用已保存模型，没有重新训练；初次真实训练有单独运行记录。

| 证据 | 文件 |
|---|---|
| 最近一次模型流程状态 | [container-status.txt](../artifacts/preprocess-integration-001/container-status.txt) |
| 最近一次模型流程日志 | [containers.log](../artifacts/preprocess-integration-001/containers.log) |
| 最近一次预处理记录 | [预处理输出目录](../artifacts/preprocess-integration-001-preprocessing/) |
| Breed／Adoption／Austin 初次训练及复用验证 | [team_container_validation.md](../reports/team_container_validation.md) |
| Pawpularity 原始重建、训练、复用及预测验证 | [pawpularity_container_validation.md](../reports/pawpularity_container_validation.md) |
| Breed／Adoption 预处理执行记录 | [adoption_breed_preprocessing_validation.md](../reports/adoption_breed_preprocessing_validation.md) |
| Breed API 样例 | [team_api_example.json](../reports/team_api_example.json) |
| Pawpularity 预测样例 | [pawpularity_prediction_example.json](../reports/pawpularity_prediction_example.json) |

已有容器测试记录包括 Adoption 17 项、Breed 12 项、Austin 48 项通过（另 2 项真实输出检查因测试容器未挂数据而跳过），以及 Pawpularity 4 项数据守卫测试通过。Compose 配置、Shell 语法、Python 编译和 Git 空白检查也有通过记录。这些是已保存的验证结果，本次编写文档没有重新训练或重新执行全部测试。

`artifacts/` 被 Git 忽略，上表对应运行目录只能在当前本机直接访问；其他机器需要按说明重新生成。适合提交的摘要、日志及小型样例保存在 `reports/`，提交前仍需确认它们被纳入 Git。

## 6. 尚未完成的容器交付工作

1. 接通并实际验证 Adoption 的无图片表格重建流程：输入原始 CSV 和冻结审计结果，禁用照片导出，核对新特征矩阵，再串联训练／评估。
2. 从全新 clone 验证源提交获取、数据准备、镜像构建和一键运行；目前验证针对本机已有数据和缓存。
3. 统一历史文档与当前状态，补全数据获取及放置说明、结果查看入口和运行截图。
4. 整理并提交 Docker、Compose、脚本、锁文件和报告到交付分支。编写本文时仍在本地 `main`，许多新增文件尚未被 Git 跟踪；本次没有执行 commit、分支合并或 push。

四模块统一网页、应用设计稿与展示材料属于后续应用／提交工作；当前网页演示覆盖 Breed，不应描述为四模块统一应用已经完成。
