# Adoption Prediction：本地处理后数据 → 训练 → 评估

只完成训练侧的三件事：**把 notebook 训练逻辑整理成 Python 组件、明确输入校验和输出、用 uv + Docker 提供一条命令运行**。数据收集、清洗、编码和划分由其他组件完成。本组件直接消费其结果。

## 1. 先理解现在到底在预测什么

一条 PetFinder 档案有动物属性，也有历史领养结果 `AdoptionSpeed`。我们把历史结果转成二分类答案：

```python
y = labels["AdoptionSpeed"].isin([3, 4]).astype(int)
```

例如 `AdoptionSpeed=2` 得到 `y=0`，`AdoptionSpeed=3` 得到 `y=1`。`1` 表示较慢领养组，不表示确切的等待天数。

模型主要输出 **慢领养概率分数**，例如 `p_slow=0.78`。可以按分数排序，让工作人员先看最高的 20%；也可以另设阈值转成 `predicted_slow=0/1`。这些分数尚未经过独立的概率校准实验，因此“0.78”是模型估计，不是已证实的个体发生频率。

当前模型是 **Logistic Regression（逻辑回归）**，由 scikit-learn 提供算法实现，再使用项目自己的训练数据学出权重。不是下载一个已经会预测动物领养的预训练模型。它适合现有标准化、独热编码后的稀疏矩阵，CPU 足够。

## 2. 数据在什么位置、哪些参与训练

本机完整路径：

```text
/Volumes/APFS/APDS215-Project/AC215-furcast/
  Data_ingestion_and_preprocessing/
    FurCast_Data_Starter/results/petfinder_adoption/
```

| 文件 | 当前大小/作用 | 本组件如何使用 |
|---|---|---|
| `X_train.npz` | 6,931 行 × 290 列特征 | 学习模型权重 |
| `labels_train.csv` | 同顺序的训练档案和答案 | 产生训练答案 `y_train` |
| `X_validation.npz` | 2,311 行 × 290 列特征 | 给未参与权重学习的档案打分 |
| `labels_validation.csv` | 同顺序的验证答案 | 比较模型、计算指标、选择阈值 |
| `X_test.npz` | 2,311 行 × 290 列特征 | 只校验文件哈希，暂不加载矩阵 |
| `labels_test.csv` | 保留测试集信息 | 只读分组/行号等元数据，检查集合隔离，不计算测试指标 |
| `feature_names.json` | 290 个列名及其顺序 | 解释和检查特征维度 |
| `feature_policy.json` | 使用/排除字段的约定 | 记录模型允许用什么信息 |
| `audit.json` | 之前预处理的审计记录 | 检查形状、记录原划分方法 |

当前特征源于 11 个字段：`Type`、`Breed1`、`Breed2`、`Gender`、`Color1/2/3`、`MaturitySize`、`FurLength`、`State`、`Age`。包括狗和猫；`cat__` 表示 categorical（类别特征），不是只包含猫。

一行矩阵就是“一条档案的数字表示”，290 列就是它的 290 个特征。实际载入的是稀疏矩阵，不需要先展开成普通大表：

```python
X_train = load_npz(data_dir / "X_train.npz").tocsr()
# X_train.shape == (6931, 290)
```

`X_train` 里不加入 `AdoptionSpeed`、`PetID` 或 `RescuerID`。答案单独在 `y_train`，ID 只用于检查、对应档案。

这里不再调用 `preprocessor.fit()` 或 `transform()`，因为组员已经做完。重复 fit、重新划分数据，会改变之前的实验条件。现有划分约为 60%/20%/20%，并按救助者及图文关联组隔离；这次保持原样。

## 3. 第一步：把训练过程变成可直接执行的代码

对应源码：[`train.py`](../src/model-training/adoption_training/train.py)、[`metrics.py`](../src/model-training/adoption_training/metrics.py)。

程序做四个实验：

| 实验 | 做什么 | 为什么需要 |
|---|---|---|
| Dummy prior | 每条档案都输出训练集慢领养比例，约 0.487 | 检查模型是否比“完全不看特征”更好 |
| Logistic C=0.1 | 较强正则化 | 限制过度依赖个别特征 |
| Logistic C=1 | 较弱于 0.1 的限制 | 比较模型复杂度 |
| Logistic C=10 | 三者中最弱的限制 | 检查增加自由度是否有帮助 |

核心代码等价于：

```python
model = LogisticRegression(
    C=0.1,
    solver="lbfgs",
    max_iter=2000,
    tol=1e-6,
    random_state=215,
)
model.fit(X_train, y_train)
p_slow = model.predict_proba(X_validation)[:, 1]
```

- `fit`：给模型 6,931 条档案的特征与答案，学习各特征的权重。
- `solver`：调整权重用的优化算法；`max_iter` 是最多优化次数；`tol` 是停止标准。
- `predict_proba`：用学好的权重预测 2,311 条验证档案。此时不把验证答案输入模型。
- `[:, 1]`：取类别 1 的概率。正式代码会先通过 `model.classes_` 找到类别 1 对应的列。
- 训练慢领养比例约 49%，本轮不做类别加权或重采样。
- 如果达到限制仍未收敛，程序报错，避免把不完整训练当成功。

接下来才拿预测和验证答案比较。程序按 **验证 AP 最大**选模型；另外按验证 F1 选择一个分类阈值。AP 和排序指标使用概率，不需要先变成 0/1。

这一步是“小规模调参实验”，不是最终测试。最终保留测试集还没用来评分。

## 4. 第二步：定义输入与检查，明确组员交接边界

对应源码：[`data.py`](../src/model-training/adoption_training/data.py)、[`snapshot.json`](../src/model-training/adoption_training/snapshot.json)。

开始训练前会检查：

1. 九个文件是否存在，SHA-256 是否符合当前冻结的数据版本。
2. 特征维度是否和列名、审计信息一致，特征是否包含 NaN/无穷值。
3. 标签行数和矩阵行数是否一致，`matrix_row` 是否严格是 `0,1,2,...`。
4. `AdoptionSpeed` 是否合法，已有二分类标签是否与它一致。
5. `PetID`、`RescuerID`、`split_group`、`duplicate_component` 是否跨集合重复。

例如矩阵第 0 行是动物 A，但标签第 0 行被换成动物 B，会给模型错误答案。这就是为什么必须保证行顺序一致。哈希还会发现文件被改动；但如果上游发布的新版本本身就错误，单靠哈希不能证明数据正确，上游仍需保留自己的预处理和泄漏检查。

对数据组件的交接要求：交付上述九个文件及版本信息，保留同一套 train-fitted preprocessing 和固定列顺序。将来换新版数据，需要一起更新审核过的 manifest；不能只为绕过报错而改哈希。

这不是重做 preprocessing，而是训练程序接收数据前的接口检查。

## 5. 第三步：用 Docker 和 uv 一条命令运行

按模板的 `src/model-training/` 组织：

```text
AC215-furcast/
├── Makefile
├── docker-compose.yml
├── scripts/run_adoption_container.py
├── src/model-training/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── README.md
│   ├── adoption_training/
│   │   ├── __main__.py
│   │   ├── train.py
│   │   ├── data.py
│   │   ├── metrics.py
│   │   ├── reporting.py
│   │   └── snapshot.json
│   └── tests/test_training.py
└── outputs/adoption_training/  # Generated locally; ignored by Git
```

各文件的目的：`pyproject.toml` 声明依赖，`uv.lock` 锁定实际版本和包哈希，`Dockerfile` 固定 Python/uv 基础镜像并安装依赖，Compose 提供镜像构建与可选目录挂载配置，Makefile 给出简短命令。`run_adoption_container.py` 负责把处理后文件复制到临时容器并把训练结果取回。

### 推荐：运行容器版

先启动 Docker Desktop，在 VS Code 打开本项目的 Terminal，运行（启动脚本使用本机已有的 Python 3 标准库，无需额外安装 Python 包）：

```bash
cd /Volumes/APFS/APDS215-Project/AC215-furcast
make adoption-train
```

第一次会下载基础镜像和 Python 依赖；后续通常使用缓存。不需要 Colab、GPU、Google 登录、GCS 或 Vertex AI。

这条命令依次执行：

```text
构建训练镜像
  → 将九个现有数据文件原样复制到本次容器 /data
  → 校验文件/行号/分组
  → 训练 Dummy 和三个 Logistic
  → 用验证集选模型、选择阈值、计算指标
  → 将 /outputs 中的结果复制回宿主机 outputs/adoption_training/<本次运行目录>/
  → 删除本次临时容器
```

输入数据不复制进镜像，宿主机输入文件保持原样。运行时只是传递已处理文件，并不重新采集或预处理；模型和报告导出后留在本机。每次运行新建一个 UTC 时间命名的目录，额外的 `container_execution.json` 记录镜像 ID 和容器退出码。

本机 Docker Desktop 对 `/Volumes/APFS/...` 的直接绑定挂载报错 `not a directory`，所以默认命令采用文件复制方案，避免依赖 Docker 的宿主机目录共享配置。若另一台机器已经能正常共享目录，也可以运行 `make adoption-train-bind`；该方式把输入目录只读挂载，输出目录可写挂载。两种入口使用同一个模型代码和环境。

运行自动化检查：

```bash
make adoption-test
```

测试使用很小的人工数据，检查软件行为。它和真正数据上测得的 AP 等性能指标是两种不同的验证。

如果数据以后搬到另一处：

```bash
make adoption-train \
  ADOPTION_DATA_DIR="/absolute/path/to/petfinder_adoption" \
  ADOPTION_OUTPUT_DIR="/absolute/path/to/training-results"
```

用绝对路径，输出目录放在输入目录之外。目录内容仍需符合冻结版本。

### 可选：直接在本机 Python 运行

机器需要 uv 和 Python 3.12。本机已具备运行条件：

```bash
make adoption-train-local
make adoption-test-local
```

uv 会在 `src/model-training/.venv` 建独立环境，读取同一份锁文件。编辑代码后可以先用它快速验证，再用 Docker 验证正式运行环境。

## 6. 运行后先看哪几个文件

在 VS Code 文件树打开 `outputs/adoption_training/`，选择新产生的 `petfinder_<UTC时间>/`。

| 阅读顺序 | 文件 | 能回答什么 |
|---|---|---|
| 1 | `training.log` | 是否完成，过程中每个模型表现如何 |
| 2 | `run_manifest.json` | `status` 是否为 `succeeded`；用了哪版数据、代码、依赖和参数 |
| 3 | `experiment_report.md` | 实验结论和下一步理由，可用于汇报 |
| 4 | `validation_experiments.csv` | 四个实验的横向比较；这里 F1 默认阈值是 0.5 |
| 5 | `validation_selected.json` | 最终选择的模型和调过阈值后的指标 |
| 6 | `validation_predictions.csv` | 每条验证档案的真实标签、概率、0/1 输出 |
| 7 | `validation_diagnostics.png` | PR 曲线、概率校准情况、不同工作量下的召回 |
| 8 | `baseline_model.joblib` | 已学好的模型，可重新加载并预测同格式矩阵 |

`.joblib` 包含模型权重、阈值、特征名和数据快照 ID；它不包含负责把原始 JSON/CSV 转成特征的预处理器。以后做 API 时还需要接入组员交付的同版 `train_fitted_preprocessor.joblib`，且预测阶段只 `transform`，不能重新 fit。

## 7. 用一个输入 → 输出例子理解结果

真实验证集第 0 行是一个 290 维的档案向量。当前模型给出约：

```text
输入：X_validation[0]，形状 (1, 290)
真实答案：AdoptionSpeed=2 → y_true=0
模型输出：P(slow_track=1) ≈ 0.402
若阈值为 0.5：predicted_slow=0
若使用验证 F1 选出的约 0.324：predicted_slow=1
```

模型概率没变，改变的是“多少分算需要标记”的规则。在后一种规则下，这条档案是误报；模型不可能每条都对，所以要统计很多档案上的整体指标。

已记录的基线结果选中 `C=0.1`，AP 约 0.6169。按概率从高到低选择前 20%：

```text
验证档案总数 = 2,311
工作人员最多查看 = ceil(2,311 × 20%) = 463
名单中真实慢领养 = 317
验证集中全部真实慢领养 = 1,125

Precision@20% = 317 / 463 = 68.47%
Recall@20%    = 317 / 1125 = 28.18%
```

意思是：“查看 463 条，可以找到全部 1,125 条慢领养档案中的 317 条。”剩余 808 条慢领养档案没有进入这份短名单。因此现在模型能提高名单命中率，但覆盖率仍有限。

最大 F1 阈值约 0.324 会标记约 90% 的验证档案，并不适合作为只允许查看 20% 的名单。**限制工作量用 top-20% 排名；0/1 分类阈值是另一项决策。**

## 8. 对 Milestone 2 有什么帮助，后面如何衔接

本次实现训练侧的可复现环境、Dockerfile、uv 配置与锁文件、单命令入口、数据版本校验、基线模型、真实实验日志和下一步说明。这对应课程要求的 baseline training 和 early experiments，

后续按依赖关系继续即可：

1. **数据组接入**：他们输出符合约定的版本化目录；训练服务继续消费该目录。
2. **改进模型**：在相同数据、划分、字段约定下比较 CatBoost；这样才能分清提升来自模型还是换了数据。
3. **确定评估规则**：确定工作人员能查看的比例及最终模型，再对保留测试集做最终评估。现在验证集已经用于选择，不能当完全独立的最终成绩。
4. **GCS / Vertex AI**：将相同的数据文件和版本 manifest 放到 GCS，由工作流下载/挂载到组件输入目录，再调用这个训练容器。当前 CLI 不直接读取 `gs://`，云端访问与编排尚未实现。
5. **最终预测服务**：原始新档案 → 同版预处理器 transform → 模型概率 → 按工作量排序 → UI 展示。

其中 collect、preprocess、部署和 UI 都可以由对应组员独立完成，训练侧的输入输出接口已经明确。
