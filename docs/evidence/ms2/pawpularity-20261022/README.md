# Pawpularity MS2 验证报告

供文浩及 AC215 Group 17 组员审阅。数据版本为 `pawpularity-v1-2026-10-16`。2026 年 10 月 22 日（Asia/Shanghai），真实 Pawpularity 数据的 GCS/DVC 恢复、分阶段 Docker 预处理、新 baseline 训练、新模型 CLI 预测与网页上传均已验证通过。此目录仅复用既有证据，本次整理没有重新训练、预测或下载数据。

## 版本 运行命令和退出状态

目标分支基线为 `b6fe964cd8dfe2a98bef585fe07500fca7bf0442`（PR #9 已由另一个会话合并）。PR #10 的两处获批修复依次为预处理临时 ZIP 同盘写入和 API 预测等待上限 90→300 秒。业务代码、共享 Compose、DVC 指针均不在本次证据提交的改动范围内。

| 阶段 | 对应运行源码 commit | 实际结果 |
|---|---|---|
| 原始数据预处理 | `60f08b2eecb16a865a675e2e90990f9afdbf9440` | 容器实际退出 0，无 OOM |
| 新 baseline 训练 | `60f08b2eecb16a865a675e2e90990f9afdbf9440` | 容器实际退出 0，无 OOM |
| 新模型 CLI 预测 | `60f08b2eecb16a865a675e2e90990f9afdbf9440` | 容器实际退出 0，106.657598333 秒 |
| 修复版 API 和网页 | `24ba0ea5550c6136423bb7dba0bc4e8f99f940ad` | `docker run -d` 启动退出 0；采证时服务器仍 Running，终止退出码不适用；真实 POST 返回 200 |

镜像不包含 Git 历史；运行 commit 由对应源码、锁文件 SHA256 与 Git blob 比对确认。训练和 CLI 镜像原构建输入来自较早快照，但训练代码和锁文件与上述 commit 字节一致。训练产物内 `git_base_commit` 为 null，外部核对记录提供其源码归属。`60f08b2..24ba0ea` 唯一差异是获批 API 等待上限，预处理、训练、数据版本和依赖不变。

以下为实际容器内命令。已记录的宿主机启动参数、镜像 digest、只读模型挂载与退出记录见 [runtime-verification.json](runtime-verification.json) 和 [model-verification.json](model-verification.json)。宿主机个人路径仅替换为 `<FURCAST_HANDOFF_ROOT>`；容器路径和命令参数保留。日志时间戳保留原始 UTC（加 8 小时即上海时间）。

```bash
# preprocess
python container_prepare.py --archive /raw/pawpularity.zip --reference /reference --output /outputs/bundle
# train
python pawpularity_baseline.py train --bundle /outputs/bundle --output /outputs/model --threads 4 --workers 0
# predict newly trained model using one real raw training photo
python pawpularity_baseline.py predict --artifacts /outputs/model --image /inputs/raw-training-0007de18844b0dbbb5e1f607da0606e0.jpg --threads 2
# API process CMD; published on localhost:8083 for the isolated verification
python src/api-service/server.py --host 0.0.0.0 --port 8080
```

成功日志分别为 [预处理](logs/preprocessing-success.log)、[训练](logs/training-success.log)、[新模型预测](logs/prediction-success.log)、[API 和真实上传](logs/api-success.log)。摘录保留原行，删选和脱敏说明及原日志 SHA256 随日志或对应 JSON 记录。

## GCS DVC 和数据校验

使用既有 `gs://ac215-furcast/pawpularity` remote 与原 DVC 指针，实际 `dvc push` 后，在独立 consumer 中从空 cache 起点通过 GCS 恢复；未复制本地 payload 或 cache 来冒充下载。四个 target 的 SHA256、DVC MD5、大小及数量均匹配，合计 31 个逻辑文件路径、1,308,871,775 bytes（含重复的 reference 副本）。

| DVC target | 文件数 | bytes |
|---|---:|---:|
| `raw/pawpularity.zip.dvc` | 1 | 1,030,728,211 |
| `results/pawpularity/delivery.dvc` | 20 | 208,030,764 |
| `results/pawpularity/reference.dvc` | 2 | 23,751,444 |
| `results/pawpularity/experiments/baseline_v1.dvc` | 8 | 46,361,356 |

processed consumer 从空 cache 开始；TLS 失败后的成功重试复用了该 consumer 此前从 GCS 得到的 9 个对象。raw 的成功重试从 0 个缓存文件开始。网络重试与退出码完整区分，没有把失败或中断尝试记为成功。本次整理仅再次本地校验已有文件，未重复网络传输。详情及成功日志见 [gcs-verification.json](gcs-verification.json)、[gcs-success.log](logs/gcs-success.log)。

预处理保持 9,912 条有标签数据、2,101 条隔离、7,811 条保留；train/validation/test 为 4,689/1,562/1,560。8 份 CSV、7,811 张 prepared 图片及整个 ZIP 与冻结交付字节一致，ZIP SHA256 为 `5fe966d538969f897c31a6098f552810db6f58434be5fb5869fc1682afdfe923`。

## 新训练结果和模型位置

本次真实容器新训练使用 frozen EfficientNet-B0、train-only StandardScaler 和 Ridge；validation RMSE 为 **19.14807802050714**，constant baseline RMSE 为 **21.3150185711158**。这次新运行复现了历史值；encoder 未微调，validation 用于既定参数选择。特征尺寸 train 4689×1280、validation 1562×1280，ID 和模型产物哈希均通过核对。

新模型只保存在本地：`<FURCAST_HANDOFF_ROOT>/runtime-ms2-fixed-20261021T1945Z/pawpularity/model`。Docker 输出卷 `furcast-ms2-approved-fix-outputs-20261021t194142z-a12986` 中对应 `/model`，推理挂载为 `/outputs/model`。它未覆盖 GCS/DVC 中恢复的历史 baseline_v1 指针。新模型文件如下，**文件本体不在 GitHub**：

| 文件 | bytes | SHA256 |
|---|---:|---|
| `encoder.pt` | 16322419 | `d3b2c639702cd6e2169f32c1b3eed4143aea274d0669d1d487aa270d50c79e6b` |
| `features.npz` | 29777880 | `4f363a327b70adbe9cde594416d00a5de48138f15b2816782e0684b2fa9cc52e` |
| `head.npz` | 31722 | `c7f5025524146adac64cba15eab3c1e6aba37a20a92433282752ed2696968297` |
| `metrics.json` | 5202 | `9a85bd69745a70458697ec1687a4d9ef076c94b9047eb6e703b25c3865b510c1` |
| `validation_predictions.csv` | 221298 | `8d5539462ece118f322af41f83c55e7026677f61283f074d9c72e786c722faef` |

## 新模型预测和真实网页上传

同一真实 raw training 照片的 Docker CLI 预测为 **41.17948804694**，退出 0。独立修复版网页通过原生文件选择器上传该照片并点击一次评估，后端唯一 POST 于 `2026-10-21T21:19:18.803160035Z` 返回 **HTTP 200**，页面显示 **41.2/100**，与 CLI 四舍五入到一位小数一致。HTTP 原始数值响应体未单独抓取，41.17948804694 是 CLI 原始结果；网页证据是实际显示的 41.2。分数表示 photo/profile engagement，不是 adoption probability。

![真实网页上传成功](web-success.jpg)

截图原始字节保持不变，仅含项目页面、匿名训练照片预览和分数，无个人资料或 EXIF/XMP/GPS 元数据。原始样本图片本体未上传。模型、输入及新旧源码在推理前后哈希不变；没有残留预测子进程。原 8080 服务和旧失败证据保留，修复版采证使用独立 8083 端口。

## 旧失败版本和未覆盖范围

| 旧版本 | 原结果 | 保留的脱敏摘录 |
|---|---|---|
| 预处理 `223dab75725bb3b2488a7de2d42943c97d801291` | 退出 1；`/tmp` 到输出挂载的 rename 触发 EXDEV | [legacy-preprocessing-223dab7-exdev.log](logs/legacy-preprocessing-223dab7-exdev.log) |
| 原 API 90 秒配置，运行源码 `60f08b2eecb16a865a675e2e90990f9afdbf9440` | 真实网页 POST 返回 504，未显示分数 | [legacy-api-60f08b2-timeout.log](logs/legacy-api-60f08b2-timeout.log) |

旧 GitHub 证据目录和本地完整失败日志均保留未改；本目录新增的版本化摘录用于对照修复结果。以下范围未认证：

- 未评分 held-out test；此次训练只提取 train 和 validation 特征。
- 默认在线构建的 `bash scripts/run_ms2.sh` 一键入口尚未验证。已通过的是使用锁定依赖的离线预构建镜像和经校验 VM 数据卷的分阶段容器流程。
- 本报告只覆盖 Pawpularity 四个 target，不认证最新版 Adoption 或其他组员模块。

## 上传范围和本地保留文件

本目录只上传报告、精简脱敏 JSON、必要日志摘录、文件校验清单和成功网页截图。`SHA256SUMS.txt` 校验本目录发布文件（不包括它自身）。原始/预处理数据 ZIP、reference 数据、完整模型与特征、逐行验证预测 CSV、凭据、ADC 文件及环境变量未上传。

完整未裁剪原始运行日志、原始交接索引和所有历史失败截图仍仅保存在执行机器的 `<FURCAST_HANDOFF_ROOT>/reports`、`docker-diagnosis` 等目录；GitHub 仅含本目录标注的脱敏记录。正式课程提交和 PR 合并均未执行。
