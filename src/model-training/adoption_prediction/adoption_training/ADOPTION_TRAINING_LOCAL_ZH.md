> Historical teammate notes. Paths below predate the stage/model migration. For current commands use `src/model-training/adoption_prediction/README.md`.

# Adoption Prediction：训练、调用与评估

当前已完成基线训练、模型调用和独立 test 评估。本组件直接使用组员交付的处理后数据；数据采集和预处理由其他组件负责。

```text
处理后数据 → 用 train 学习权重 → 用 validation 选模型和阈值
                                      ↓
                                保存最佳模型
                                      ↓
                         调用预测 / 在 test 上评估
```

以下命令均从项目根目录运行：

```bash
cd /Volumes/APFS/APDS215-Project/AC215-furcast
```

## 1. 任务与输入数据

目标是预测档案属于慢领养组的概率 `P(slow_track=1)`：

- `AdoptionSpeed ∈ {0,1,2}` → `slow_track=0`。
- `AdoptionSpeed ∈ {3,4}` → `slow_track=1`。

例如 `AdoptionSpeed=2` 对应答案 `0`。模型预测的是类别概率，不是精确的等待天数；概率尚未经过独立校准实验。

默认数据目录（相对于项目根目录）：

```text
Data_ingestion_and_preprocessing/FurCast_Data_Starter/results/petfinder_adoption/
```

训练入口需要九个文件：

| 文件 | 内容与用途 |
|---|---|
| `X_train.npz`、`labels_train.csv` | 6,931 条特征及答案，用于学习权重 |
| `X_validation.npz`、`labels_validation.csv` | 2,311 条，用于比较候选模型和选择阈值 |
| `X_test.npz`、`labels_test.csv` | 2,311 条，方案冻结后用于独立评分 |
| `feature_names.json` | 290 个特征列的名称与顺序 |
| `feature_policy.json` | 允许使用和排除的原始字段 |
| `audit.json` | 预处理审计与固定划分信息 |

矩阵的一行对应一条档案，290 列来自 11 个原始字段：`Type`、`Breed1`、`Breed2`、`Gender`、`Color1/2/3`、`MaturitySize`、`FurLength`、`State`、`Age`。数据包含狗和猫；列名前的 `cat__` 表示类别特征，不是只包含猫。答案单独存放，`PetID`、`RescuerID` 不作为预测特征。

已有预处理器只在 train 上拟合；本组件保持约 60%/20%/20% 的分组划分，不重复标准化、编码或重新划分。训练时只检查 test 的文件哈希和分组元数据，不使用其特征与答案评分。

加载前由 [`data.py`](data.py) 检查文件哈希、矩阵与标签行序、合法标签、有限数值及跨集合分组隔离。例如矩阵第 0 行是动物 A，标签第 0 行也必须是 A。哈希版本定义见 [`snapshot.json`](snapshot.json)；更换数据版本时应与数据组确认并更新约定，不能只为绕过报错修改哈希。

## 2. 训练如何进行

当前使用 **Logistic Regression（逻辑回归）**：scikit-learn 提供算法，我们用自己的数据学习权重。它能直接使用现有稀疏矩阵，CPU 即可训练。

[`train.py`](train.py) 比较四个候选：

| 候选 | 用途 | 实际验证 AP |
|---|---|---:|
| Dummy prior | 每条档案都输出训练慢领养比例，约 0.487，作为无特征参考 | 0.4868 |
| Logistic C=0.1 | 三者中正则化最强，限制权重过大 | **0.6169** |
| Logistic C=1 | 较弱的正则化 | 0.6100 |
| Logistic C=10 | 三者中正则化最弱 | 0.5949 |

训练流程：

1. **学习权重**：`model.fit(X_train, y_train)` 根据训练特征和答案调整权重。
2. **生成验证概率**：`predict_proba(X_validation)` 给验证档案打分，不把验证答案输入模型。
3. **比较候选**：与验证答案比较，按 AP 最大选择模型，当前选中 `C=0.1`。
4. **选择分类阈值**：在 validation 上选择 F1 最大的阈值，当前约为 `0.323809`。这一步不改变模型权重。

固定参数为 `solver=lbfgs`、`max_iter=2000`、`tol=1e-6`、seed 215，分别控制优化算法、最多迭代次数、收敛标准和随机性。训练正类比例约 49%，本轮不做类别加权或重采样；未收敛会报错。

指标实现见 [`metrics.py`](metrics.py)。开发中使用 validation 做选择；test 的作用是评估冻结方案，不能反复依据其成绩调参。

## 3. 如何运行训练

### Docker 入口

启动 Docker Desktop，然后运行：

```bash
make adoption-train
```

命令构建镜像，将九个处理后文件原样复制到临时容器，完成校验、训练、验证和结果导出，再删除临时容器。首次运行需要下载镜像和依赖；结果保存在新的 `outputs/adoption_training/petfinder_<UTC时间>/`，宿主机输入文件保持原样。

本机外置盘的 Docker 直接挂载曾失败，因此默认采用文件复制。已配置目录共享的机器可选用 `make adoption-train-bind`。

### 本机 Python 入口

安装 uv 和 Python 3.12 后运行：

```bash
make adoption-train-local
```

uv 使用 `pyproject.toml`、`uv.lock` 在 `src/model-training/.venv` 建立独立环境。两种训练入口使用相同模型代码；Dockerfile 另固定容器中的 Python 和 uv 版本。

需要更换目录时，例如：

```bash
make adoption-train   ADOPTION_DATA_DIR="/absolute/path/to/petfinder_adoption"   ADOPTION_OUTPUT_DIR="/absolute/path/to/training-results"
```

使用绝对路径，输出目录放在输入目录之外。完整运行配置见 [组件 README](../README.md)。

## 4. 保存和调用模型

`baseline_model.joblib` 保存一个最佳模型，以及阈值、目标定义、特征名称和数据快照 ID。其余三个候选未单独序列化，但验证成绩与参数已记录；调用最佳模型不需要它们。

当前调用示例使用的文件：

```text
outputs/adoption_training/petfinder_20261018T192203259776Z/baseline_model.joblib
```

运行 [`predict_example.py`](../predict_example.py)：

```bash
uv run --locked --project src/model-training python src/model-training/predict_example.py
```

脚本加载模型，检查特征顺序，取验证矩阵的一行作为 `(1, 290)` 输入，输出慢领养概率，并按保存的阈值转成类别。它不重新训练，也不读取答案做评估。

实际输出：

```json
{
  "matrix_row": 0,
  "p_slow": 0.402,
  "threshold": 0.323809,
  "predicted_slow": 1
}
```

这条档案的概率约 40.2%，超过阈值，因此输出 `1`。它的真实答案是 `AdoptionSpeed=2 → 0`，所以这是一条误报；若阈值改成 0.5，就会输出 `0`。改变阈值只改变分类规则，不改变概率。

修改脚本里的 `ROW` 可选择其他档案，修改 `MODEL_PATH` 可选择其他已保存模型。输入必须保持相同预处理与特征顺序。模型文件不包含预处理器；预测原始新档案时，还需加载数据组提供的同版 `train_fitted_preprocessor.joblib`，先 `transform` 再预测，不能重新 fit。

## 5. 独立 test 评估与结果

评估由 [`evaluate_test.py`](evaluate_test.py) 完成：校验模型与数据版本，加载保存的模型和阈值，对 test 生成概率，再与真实答案比较。它不重新训练、不选择 C，也不搜索新阈值。

运行命令：

```bash
make adoption-evaluate-test   ADOPTION_RUN_DIR=outputs/adoption_training/petfinder_20261018T192203259776Z
```

该命令使用本机 uv。上述模型已于 **2026-10-18 完成评估**，可直接阅读结果；再次执行会提示结果已存在，不会覆盖。

| 指标 | 回答的问题 | Validation | Test |
|---|---|---:|---:|
| AP | 整体排序能否优先找出慢领养档案？ | 0.6169 | 0.6000 |
| Precision@20% | 前 20% 名单里多少确实慢领养？ | 68.47% | 66.31% |
| Recall@20% | 全部慢领养档案中覆盖了多少？ | 28.18% | 27.29% |
| ROC-AUC | 正负类区分能力如何？ | 0.6312 | 0.6142 |
| Brier | 概率误差多大？越低越好 | 0.2363 | 0.2404 |
| F1 | 保存阈值下的精确率与召回率平衡如何？ | 0.6608 | 0.6506 |

有限工作量场景优先看前三项。例如 test 有 2,311 条档案，其中 1,125 条真实慢领养：

```text
查看前 20% = ceil(2311 × 20%) = 463 条
名单中真实慢领养 = 307 条
Precision@20% = 307 / 463 = 66.31%
Recall@20%    = 307 / 1125 = 27.29%
```

也就是查看 463 条，找到 307 条慢领养档案，还有 818 条慢领养档案未进入名单。**前 20% 排名与分类阈值是两种决策**：当前阈值在 test 上会标记 2,115 条（91.52%），不适合直接作为只允许查看 20% 的名单。

Test 略低于 validation；两者包含不同分组，且 validation 参与过选择，仅凭差距不能确定错误原因。这里的 test 来自有标签数据内部划分，不是 Kaggle 官方无标签 test，也不代表未来收容所的表现。其最大关联组有 976 条（约 42.2%），后续估计不确定性需考虑分组。

## 6. 到哪里查看结果、如何检查代码

每次训练生成一个运行目录。建议先看报告，再根据需要打开明细：

| 位置（相对于运行目录） | 内容 |
|---|---|
| `experiment_report.md` | 训练实验结论与下一步理由 |
| `training.log`、`run_manifest.json` | 运行状态、数据/代码版本、依赖和参数 |
| `validation_experiments.csv` | 四个候选的成绩，其中 F1 使用阈值 0.5 |
| `validation_selected.json` | 最佳模型使用验证选定阈值后的指标 |
| `validation_predictions.csv`、`validation_confusion_matrix.csv` | 逐条验证预测和分类计数 |
| `validation_diagnostics.png` | PR、校准与工作量曲线 |
| `baseline_model.joblib`、`feature_names.json` | 已训练模型与输入列顺序 |
| `container_execution.json` | Docker 复制入口记录的镜像 ID 与退出码 |
| `test_evaluation/` 下的 `test_report.md`、`test_metrics.json` | 独立 test 报告与指标 |
| `test_evaluation/` 下的 `test_predictions.csv`、`test_confusion_matrix.csv` | 逐条 test 预测与分类计数 |
| `test_evaluation/evaluation_manifest.json` | 独立评估状态、冻结参数及模型/数据哈希 |

原训练记录中的 `test_evaluated=false` 描述训练当时的状态；后来的独立评估记录为 `true`。原模型和训练记录保留不变。

软件测试位于 [`tests/test_training.py`](../tests/test_training.py)，使用少量人工数据检查指标计算、数据对齐、分组隔离、模型保存以及 test 评估不能重新训练等规则。它与第 5 节的真实模型评分不同：

```bash
make adoption-test-local  # Run software tests locally
make adoption-test        # Alternatively, run them in Docker
```

## 7. 后续工作

当前已有训练环境、容器入口、数据版本检查、基线模型、调用示例和评估记录。后续可以：

- 与数据组保持版本化输入约定；在同一数据、划分和字段策略下比较 CatBoost。
- 将本次 test 成绩作为冻结基线，继续依据 train/validation 开发；后续比较需说明 test 的使用历史。
- 将同版文件放到 GCS，再由 Vertex AI 工作流调用组件；当前尚未实现 `gs://` 读取和云端编排。
- 接入预测服务：新档案 → 同版预处理器 → 模型概率 → 按工作量排序 → UI。

实验记录：[训练验证报告](../../../reports/adoption_training_component_2026-10-17.md)、[本次 test 报告](../../../reports/adoption_test_2026-10-18.md)。
