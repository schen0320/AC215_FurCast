# Breed Identification（Oxford-IIIT Pet）

本模块识别 Oxford-IIIT Pet 中的 37 个猫狗品种。当前正式权重是
`artifacts/oxford_b3_v1/best_model.pth`，使用 ImageNet 预训练的
EfficientNet-B3，冻结视觉骨干并用 Oxford 训练 37 类分类头。Stanford Dogs
是单独实验，没有混入这个模型。

## 数据和结果

团队清单 `image_splits.csv` 有 7,349 行，其中 28 行因跨集合重复候选被排除。
实际使用 7,321 张：训练 2,922、验证 730、测试 3,669。每个集合都有 37 类。
清单内每个有效图片均可读取；代码会拒绝重复 ID、跨集合文件/像素哈希或缺类。
原始 Oxford 图片由团队数据包提供，不重复存入本仓库；固定清单现已随模块
放在 `data/oxford/image_splits.csv`，每张图片的哈希可用于核对实际数据。

| 模型 | 验证 Top-1 | 测试 Top-1 | 测试 Top-3 | 测试 Macro F1 |
|---|---:|---:|---:|---:|
| B0 corrected baseline | 94.66% | 92.53% | 99.37% | 92.40% |
| B3 corrected（交付模型） | 96.85% | 93.84% | 99.32% | 93.80% |

B3 在测试集答对 3,443/3,669 张；真实品种落在前三名的有
3,644/3,669 张。它只覆盖 Oxford 的 37 个品种，不能保证对混血动物、
未知品种或收容所现场照片有相同准确率。产品界面允许工作人员确认或修改，
并在 Top-1 低于 65% 或 Top-1 与 Top-2 差距小于 20 个百分点时显示
`Possibly mixed breed / uncertain`。这只是人工复核规则，不是混血血统鉴定。

每轮权重按验证集 Top-1 选取。开发过程中也曾查看同一测试集来比较 B0、B3
及微调候选，所以以上测试数值是真实的开发基准，**不是从未查看过的最终盲测**。
后续新模型应只使用训练/验证数据调参，并另找独立照片作最终验证。

2026-10-18 已重新用当前代码计算全部 3,669 张测试图，上表 B3 指标完全复现。
逐图预测、混淆矩阵、226 个错误及案例图在 `reports/oxford_recheck_20261018/`。
B0 基线的原始配置、训练记录、评估摘要在 `artifacts/baseline_b0_evidence/`；
该目录是历史证据，不是用于产品的第二个模型。

外部 Commons 照片已保存在 `data/external_commons_v1/`：95 张保留，排除 9 张后
计分 86 张、覆盖 37 类。最新结果 **Top-1 88.37%（76/86）、Top-3 97.67%（84/86）、
Macro F1 87.55%**。原来 87 张的统计重复计入一张 Russian Blue，现已修正。
全部照片来源、许可、排除原因及逐图结果均保留；这是小规模便利抽样，不代表真实收容所总体效果。
见 [外部照片报告](reports/external_commons_v1/REPORT_ZH.md)。

## 环境

从仓库根目录运行以下命令。品种模块的依赖在本目录的 `pyproject.toml`
与 `uv.lock`（支持 Python 3.12–3.13），根目录的 `requirements.txt` 属于团队数据管线。

```powershell
uv sync --project .\breed_identification --frozen
uv run --project .\breed_identification python -m unittest discover -s tests/breed_identification -v
```

在本机已有可用环境时，也可以直接使用其 `python.exe`。CPU 可以预测；
训练 B3 建议使用 GPU。依赖版本和权重哈希在
`artifacts/oxford_b3_v1/provenance.json` 中。

不要把某位成员电脑上的绝对路径写进代码或提交的配置。原始图片位置由
`OXFORD_IMAGE_ROOT` 提供，训练缓存由 `TORCH_CACHE_DIR` 提供，容器运行时分别映射为
`/data/oxford` 与 `/cache/torch`。输出统一写入调用者指定的新目录。

## 预测一张照片

双击仓库根目录的 `run_breed_predictor.cmd`，粘贴照片路径；也可以把照片拖到
`predict_photo.bat` 上。两个入口都调用同一个 B3 模型。模型默认在仓库的
`breed_identification/artifacts/oxford_b3_v1/best_model.pth`；若放在别处，
可设置环境变量 `BREED_MODEL_PATH`。

```powershell
uv run --project .\breed_identification python -m breed_identification.predict `
  --image ".\sample_inputs\pet.jpg" `
  --checkpoint ".\breed_identification\artifacts\oxford_b3_v1\best_model.pth" `
  --json
```

后端服务应在启动时创建一次预测器，随后对每张上传照片调用同一个对象：

```python
from PIL import Image
from breed_identification.predict import BreedPredictor

predictor = BreedPredictor("breed_identification/artifacts/oxford_b3_v1/best_model.pth")
result = predictor.predict_image(Image.open(uploaded_file.file), top_k=3)
```

返回 `model_name`、`model_version`、`dataset_version`、`assessment` 及按概率排序的
`predictions`，每项包含 `breed` 与 0～1 的 `probability`。`assessment` 包含
`is_uncertain`、`requires_human_review`、触发原因、Top-1 margin 和规则版本。
同时返回 `model_sha256`；分数是未经校准的 softmax 输出，不是血统鉴定概率。
本模块同时提供最小 FastAPI 接口。后端可直接复用，也可以将 `BreedPredictor`
接入团队现有服务：

```powershell
uv run --project .\breed_identification uvicorn breed_identification.api:app --host 127.0.0.1 --port 8000
```

`POST /predict-breed` 接收 `multipart/form-data` 的 `file` 字段，支持 JPEG/PNG，
上限 8 MB、2,000 万像素；返回上面的 JSON。无效图片返回 400，过大返回 413，
文件类型错误返回 415。`GET /health` 返回模型版本。前端只需调用接口，
不需要模型文件或训练代码。

**不想输入命令：双击根目录 `run_breed_demo.cmd`，等服务启动后在浏览器打开
http://127.0.0.1:8000，选择照片并点 `Analyze breed`。窗口要保持打开，Ctrl+C 停止服务。**
`GET /` 是参考团队 `FE-AC215` 视觉语言重新制作的英文上传页面，包含 New Intake、
Estimated Attributes、Top 3 和人工混血确认状态；它不是团队最终前端。
团队前端和服务不在同一个来源时，由后端同学配置同源代理或明确的 CORS 白名单。

后端同学接收 `src/model-deploy/breed_identification/` 中的 `predict.py`、`api.py`、
`static/` 与相应依赖，并从 `breed_identification/artifacts/oxford_b3_v1/` 加载模型；
数据处理和训练代码分别在 `src/data-processor/breed_identification/` 与
`src/model-training/breed_identification/`。模块级 Python 环境仍见
`breed_identification/pyproject.toml` 和 `uv.lock`。
前端同学接收接口路径/上传字段/JSON 示例，示例见 `reports/verification_20261018/real_api_examples.json`。
不要向浏览器发送模型权重，也不要把候选第一名写成已经确认的真实品种。

## 复现训练和评估

准备团队数据包中的 Oxford 图片与清单，并从仓库根目录运行。训练输出目录
请使用新目录；训练程序默认拒绝覆盖已有的 `best_model.pth`。

```powershell
$manifest = ".\breed_identification\data\oxford\image_splits.csv"
$images = $env:OXFORD_IMAGE_ROOT
$model = ".\breed_identification\artifacts\oxford_b3_v1\best_model.pth"
$output = ".\artifacts\breed-local-run"
$torchCache = $env:TORCH_CACHE_DIR

uv run --project .\breed_identification python -m breed_identification.smoke_test `
  --manifest $manifest --image-root $images --model efficientnet_b3

uv run --project .\breed_identification python -m breed_identification.train `
  --manifest $manifest --image-root $images --output-dir "$output\training" `
  --torch-cache $torchCache `
  --model efficientnet_b3 --epochs 5 --batch-size 8 --learning-rate 0.001

uv run --project .\breed_identification python -m breed_identification.evaluate `
  --manifest $manifest --image-root $images --checkpoint $model `
  --output-dir "$output\evaluation" --batch-size 8

uv run --project .\breed_identification python -m breed_identification.error_analysis `
  --manifest $manifest --image-root $images --checkpoint $model `
  --output-dir "$output\evaluation"
```

`evaluate.py` 保存测试指标、37 类报告、混淆矩阵及逐图预测 CSV。
`error_analysis.py` 读取同一份逐图预测，输出 226 个误判、
高频混淆组合和错误案例图片；它会检查模型与数据清单哈希是否匹配。

### 一条命令运行完整本地训练流程

```powershell
uv run --project .\breed_identification python -m breed_identification.pipeline `
  --image-root $env:OXFORD_IMAGE_ROOT --torch-cache $env:TORCH_CACHE_DIR `
  --output-dir ".\artifacts\breed-pipeline-run" --model efficientnet_b3 --epochs 5 --batch-size 8
```

流程是固定清单校验 → 7,321 张实际图片哈希与解码检查 → 训练集增强/验证集固定预处理
→ 按验证集选权重 → 测试集评估 → 错误分析。不会把测试集用于梯度训练或每轮选权重。
加 `--smoke` 只跑两个训练批次和一个验证批次来检查代码，不计算最终测试成绩；
这种临时权重不是交付模型。该路径已本地实测，日志在 `reports/training_smoke_20261018/`。
当前代码尚未重新跑完整五轮训练；正式交付仍是已经训练并重新评估的 B3 权重。

### 一条命令重跑外部照片

```powershell
uv run --project .\breed_identification python -m breed_identification.external_evaluate `
  --output-dir .\breed_identification\outputs\external_replay
```

此流程无需重新下载数据或调用 LLM：验证照片和清单哈希 → EXIF 旋转/RGB/缩放标准化
→ 从像素真实预测 → 读取标签计分 → 输出报告。为了保留历史证据，重复运行时应选新的输出目录。
标签和文件名不会传入神经网络。单元测试里的假模型只验证接口错误处理；真实模型的
接口/网页实测证据另存在 `reports/verification_20261018/`。

## 交付与版本

`artifacts/oxford_b3_v1/` 包含模型权重、类别映射、训练记录和汇总评估证据。
逐图预测 CSV 和错误案例图片已包含在 `reports/oxford_recheck_20261018/`，
外部照片和报告也在本模块；`.gitignore` 已为这些明确交付项添加例外。
不确定性规则及其描述性检查在 `reports/uncertainty_policy_20261021.json`。
唯一要用于产品预测的权重是这里的 `best_model.pth`；旧目录
`oxford_b3_head` 和微调候选不应接入前后端。数据包里的
`image_splits.csv` SHA-256 和模型 SHA-256 都在 `provenance.json`，
可用于核对团队拿到的是同一版本。

