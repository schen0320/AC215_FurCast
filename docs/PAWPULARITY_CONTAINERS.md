# Pawpularity photo baseline 容器

使用团队原始分支 `model/pawpularity-photo-baseline`，不重写模型。数据重建使用 `data/pawpularity-preprocessing`。两者完整提交都固定在 team_sources.json；当前工作分支不被切换或自动合并。

## 已接入的内容

- containers/team/pawpularity.Dockerfile：原 Python 3.12 / uv.lock / CPU PyTorch 2.8 环境。
- 构建阶段缓存官方 ImageNet B0 权重，运行阶段关闭网络。
- Compose 服务 pawpularity-preprocess、pawpularity、pawpularity-predict。
- 原始 ZIP → 校验原始数据/旧指纹哈希 → 预处理 → 固定照片 ZIP 哈希检查 → 原有训练 → 保存模型 → 重载验证。
- 全部模型的一键脚本默认包含 Pawpularity；没有匹配数据时明确失败，不会把跳过当作完成。
- 不读取模型留出 test 标签做训练或评分，仍只使用 train/validation。原始数据预处理会生成全部固定拆分。

## 本机默认入口

```bash
bash scripts/run_containers.sh
```

原有三个模型仍由 TEAM_MODE 控制。Pawpularity 独立使用 PAWPULARITY_MODE=auto/train/reuse，避免为了训练照片模型重复训练其他模型。

```bash
# 只运行 Pawpularity：首次训练 + 保存模型验证；以后自动复用。
bash scripts/run_pawpularity.sh

# 强制重新训练照片模型（使用新运行目录）
PAWPULARITY_MODE=train bash scripts/run_pawpularity.sh

# 只复用真实保存的照片模型，重新核验验证集预测；不会拟合 Ridge
PAWPULARITY_MODE=reuse bash scripts/run_pawpularity.sh

# 临时运行原先三个组件
INCLUDE_PAWPULARITY=0 bash scripts/run_containers.sh
```

每次生成独立 RUN_ID / 输出目录，不覆盖旧实验。全组件脚本为每个服务检查退出码；单模块脚本保留 Docker/训练日志，并通过 pipefail 传播失败。

## 数据输入

可以选择现有处理包，或从原始 ZIP 重建：

```bash
# 现有冻结处理包（解压后的目录）
export PAWPULARITY_BUNDLE=/absolute/path/FurCast_Pawpularity_Processed_v1
bash scripts/run_pawpularity.sh

# 原始 ZIP，搭配团队 starter 中已经核验过的跨来源图片指纹
export PAWPULARITY_RAW_ZIP=/absolute/path/petfinder-pawpularity-score.zip
export SOURCE_ROOT=/absolute/path/FurCast_Data_Starter
bash scripts/run_pawpularity.sh
```

没有显式 PAWPULARITY_BUNDLE 时，脚本首先使用 artifacts/pawpularity-data-latest.json；没有缓存且存在原始 ZIP 时自动调用 prepare_pawpularity_bundle.sh。

冻结契约：

- 原始 ZIP：SHA-256 `6b57735ba5e6041c79b73833fff267db54e425134efbab42728e3025c712153c`。
- breed 指纹：`d7c15280450783724119068e668574f65ad1884d1770181b2f0ff9d7b28ba30d`。
- PetFinder 指纹：`0dc2e76058f046d8b646c8e0e8f21f79d885554d41f34285e69c71443f6b25ff`。
- 照片 ZIP：`5fe966d538969f897c31a6098f552810db6f58434be5fb5869fc1682afdfe923`。

任何哈希不匹配都会停止，不修改分支常量绕过校验。原始 ZIP 在容器 tmpfs 中解压，减少宿主机重复文件；仍需足够 Docker 内存和磁盘保存镜像、原始输入和处理结果。处理包只读挂载。

## 保存模型与单图预测

验证复用需要 encoder.pt、head.npz、metrics.json、features.npz、validation_predictions.csv；后三者用于复算验证集及模型哈希，不需要 test 标签。成功记录位于 artifacts/pawpularity-latest.json。也可指定外部模型包：

```bash
PAWPULARITY_MODEL_DIR=/absolute/path/trained_run PAWPULARITY_MODE=reuse \
  bash scripts/run_pawpularity.sh
```

单图预测只需要部署文件 encoder.pt、head.npz、metrics.json 和照片，不需要完整数据集：

```bash
PAWPULARITY_MODEL_DIR=/absolute/path/trained_run \
PAWPULARITY_IMAGE=/absolute/path/photo.jpg \
  bash scripts/run_pawpularity.sh predict
```

已有本机成功模型时，可以省略 PAWPULARITY_MODEL_DIR，脚本会读取最新成功索引。结果保存在本次目录的 prediction.json，包含 raw 值和裁剪到 1–100 的显示分数。模型输出表示照片/档案互动分数代理，不是领养概率、客观美学评价或修图的因果收益。新图仍使用原分支的 EXIF/RGB、300px 灰色补边、JPEG 与224px归一化处理。

## 产物与证据

- 数据重建：bundle/processed/、bundle/Pawpularity_Photos_300.zip、bundle/container_rebuild.json、preprocessing.log。
- 模型运行：pawpularity/model/ 下的模型、特征缓存、验证预测、metrics.json 和 verification.json；pawpularity/container_run.json 记录训练或复用方式与分支提交。
- 完整验证结果见 reports/pawpularity_container_validation.md；不能将软件测试通过当作真实模型成绩。

不需要执行 `git merge` 才能运行：与其他模型一样，通过固定分支快照构建镜像。最终提交仍应保留 team_sources.json、Dockerfile、Compose、运行脚本和文档；数据与模型二进制留在被忽略的 artifacts/。

本机已成功重建冻结数据并训练真实模型，默认数据/模型索引均已设置。直接运行上述默认命令即可；详细结果见验证报告。
