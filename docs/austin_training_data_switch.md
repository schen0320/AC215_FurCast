# Austin training 数据接口与切换交接

> 最新接口：Muxin 的 `f445d9e` training 已支持显式 `--data-uri`，combined v1 的准确路径、配套90列 preprocessor、真实读取结果和切换命令见 [正式数据交接](austin_combined_competing_v1.md)。下文保留之前对旧 training 入口的检查记录，不代表最新接口仍缺少该参数。

Muxin（Jupiter）最新安排：先用原来的 current 数据编写 training，交付后再切数据路径。**当前建议继续使用原 current C 矩阵包；新 legacy B 表不能只改路径接入现有 training。** 本次仅核对与读取，不修改 Muxin 的 training、标签、split、矩阵、预处理器或旧输出。

后续已补齐不重清洗的 B→C 配套导出流程；尚待确认真实 ID 关系，未生成正式 legacy 训练包。见 [导出状态、ID-only 实证及给 Muxin 的具体问题](austin_clean_to_training_bundle.md)。

读取接口固定为 PR #11 的 `a336713eef8e54021708aec034bfff41f3c1d76f`：`los_cox.data_io.load_train_validation()` / `load_split()`，与集成分支 `milestone3-runcloud` 的原 C loader 函数相同。本次提交只增加交接说明与只读证据，不实现下述建议参数。

## 四项交接结论

| 问题 | 明确结论 |
|---|---|
| schema 是否对齐完成 | **是，B 层已完成**；非等价 primary breed/color 等字段显式缺失，原值和来源保留。不是伪造 current 原始 JSON |
| 数据读取是否验证 | legacy B 的真实读取已通过，复用此前空缓存成功证据并核对数据/reader SHA 未变；本轮补测实际 C loader 与配套 preprocessor。legacy B 被 C loader 拒绝属于预期边界 |
| 现在可用什么 | 原 current C 可继续作为现有 training 输入；legacy B 的 157,008 episode 可独立读取/分析，全部 unassigned，尚未进入 train；旧 review C 仍只有 current active rows，是诊断/复现包，不是 legacy 扩展训练发布 |
| 是否只需改路径 | **legacy B→当前 training：否。** 需要先确定准入/split、生成完整 C bundle，再启用统一输入目录和独立输出选择。已有 C→C 也没有现成 training 数据目录参数 |

身份共享是 Muxin 提供的团队信息，已记录但没有独立核实跨时期编号对应。不去前缀、不制造 crosswalk；格式兼容不等于已证明无数据泄漏。没有训练模型或评分 test。

## 按用途选择目标与路径

| 用途 | DVC target | 恢复目录 | 状态 |
|---|---|---|---|
| **当前 training 继续使用** | `results/austin_los/austin_current_competing.dvc` | `results/austin_los/austin_current_competing/` | 原 MS2 current C，11 文件，7,398 train / 5,755 validation / 3,440 test |
| **本次 legacy schema 交付** | `results/austin_los/austin_legacy_schema_v1.dvc` | `results/austin_los/austin_legacy_schema_v1/` | 8 文件，157,008 observed closed episode，split 全 unassigned；无 C 矩阵/processor |
| 可选 review 诊断 | `results/austin_los/austin_merged_competing_v1_review.dvc` | `results/austin_los/austin_merged_competing_v1_review/` | 20 文件，核心 C 结构完整，但 active 仍全部 current、legacy train=0、audit training_ready=false |

三个 target 都在 `gs://ac215-furcast/austin-los`。原 current DVC digest `56c23527573b6ccb47d1503dbf5ebf6e.dir`；legacy 新目标 `cf0a6ca082ad725d1a95e4cbfa1061b8.dir`；旧 review 为 `9c44872f3d330697e31e20560272cbe4.dir`。本轮数据未变，因此复用已有成功 push/空缓存恢复，不重复上传或重生成。

## 现有 C 读取契约

| 文件 | 内容与类型 | 对应要求 |
|---|---|---|
| `X_train.npz`, `X_validation.npz`, `X_test.npz` | 磁盘 CSR float64，原/旧 review 均 86 列；`load_split` 返回 dense float64 | 行数必须与同 split labels 相同，无 NaN/Inf |
| `labels_train.csv`, `labels_validation.csv`, `labels_test.csv` | 9 列：episode_id, animal_id, prediction_time, censor_cutoff, event_type, time, event_cause_snapshot, duration_days_snapshot, matrix_row | matrix_row 为 0..n-1；loader 按此排序后与矩阵行对齐 |
| `feature_names.json` | 有序 string list | 每列含义和顺序必须等于配套 preprocessor 的输出，不能只比较维数 |
| `train_fitted_preprocessor.joblib` | train-only fitted ColumnTransformer | 与同目录矩阵/names 配套；EDA 使用 `los_cox.artifacts.load_artifact` 读取历史模块名，不是直接 joblib.load |
| `intake_features.csv` | episode_id + AAC8；类别字符串，age float（天，可缺失），month int 1..12 | 实际按 episode_id one-to-one join，不按 animal_id 删除真实再次入所 |
| `labels_and_splits.csv`, `audit.json` | 完整 episode/split 来源与审计 | matrix loader 不替代 release/身份审查；optional snapshot 脚本也会读取 master labels |

C 的 event_type=0/1/2 表示截尾/adoption/other exit，time 为天；新 legacy B 只含有依据的已观测 event1/2，time 沿用原 max(elapsed, 0.5)；不增加无依据截尾。legacy B 标签含来源/outcome 时间等附加列，特征只含 AAC8；没有 matrix_row 或 split label 文件，因此不是 C 的同义替换。

当前 C loader 中 animal_id 按 pandas 的 current 数字列推断；B reader 将 ID 保持原字符串。ID 不是模型特征，不能为了凑类型转换编号。时刻保留 America/Chicago 对应显式 offset，标签 time 是 elapsed days；年龄是近似天数，不能把 legacy 年龄当成 current DOB 精度。

## 矩阵和预处理器必须整套切换

两套已有 C 都是 86 维，但只有 **19/86 个列位置名称相同**，preprocessor 和三个 X 文件 SHA 全不同。不能用新矩阵配旧 processor/旧 M1，不能去掉 source namespace 就认定列顺序一致。未来使用新 C 训练的模型必须绑定该版本的 processor 与 feature_names。

旧 review C 的 validation/test 标签字节与 MS2 相同；train episode/顺序/其他列相同，仅 time/duration 存在约 1e-14 天量级的浮点序列化差异（差异行数依赖 CSV 浮点解析方式），在 rtol=1e-10/atol=1e-12 内等价。本次不把 train 标签称为字节相同，也不改旧版本。

## Muxin 的最小切换改动（本 PR 未实施）

1. **输入目录选择统一到一处。** `los_cox.paths.CURRENT_ARRAYS_DIR` 增加可配置的 C bundle 目录、默认仍为原 current；在模块 import 前确定目录，保证 `data_io.SRC/FEATURES`、training 直接读取的 feature_names、EDA 的 processor，以及 optional snapshot 的 master labels 同源。只改 `load_split` 内部路径不够。最小输入方案可采用启动前的统一目录设置；如果采用 `--input-dir`，还需从 workflow 传递并避免 import 时已缓存旧路径。
2. **输出单独选择。** 现有 `RESULTS_DIR/product_v1` 固定输出会混用/覆盖原结果；新运行须选择独立输出根，并让 training、EDA、eval、workflow 与 sample 导出一致引用。可在同一共享路径层提供默认不变的输出选择；不要移动/覆盖旧 product_v1。
3. **B→C 不是路径参数。** legacy 加 train 前需要可审查的身份对应和评估动物排除依据、明确准入与时间边界；再在批准的 train 上 fit 一套新 processor，validation/test 只 transform，导出完整 C bundle 到新的 DVC target。不要直接对 legacy B 调用旧 `export_competing_arrays --input`：该入口会执行 current 的 cutoff/p99/split 逻辑，并非通用 B 编码器。
4. 完整 C bundle 到位后，先运行下面的只读契约检查，再由 Muxin 按她的训练代码实际新增选项启动新训练。**本 PR 没有实现 training `--input-dir`/输出选项，也没有一条已验证的“只改路径训练 legacy”命令。**

`los-cox-train` 和 `los_cox_workflow.run_product_v1` 目前只有 `--config`；product_v1.yaml 没有数据路径参数。`FURCAST_ROOT` 只换项目根，后缀仍固定为 austin_current_competing，且会改变其他根路径，不是独立的数据切换参数。单独的 predict_sample 虽有 --input-dir/--models-dir，也不能当成 training 已支持这些参数。

## 准确拉取与读取步骤

在 PR #11 checkout 根目录，使用已有授权 GCP 身份：

```bash
# 保留原 current，Muxin 继续以此开发 training。
dvc pull results/austin_los/austin_current_competing.dvc

# 新 legacy 目录独立恢复，不覆盖 current。
dvc pull results/austin_los/austin_legacy_schema_v1.dvc
.venv-austin-ms3/bin/python -m los_cox_data.read_legacy_schema \
  --input results/austin_los/austin_legacy_schema_v1
```

B 环境安装见 [schema 交接文档](austin_ms3_preprocessing.md)。若使用已装好的共享 training 环境，可只读检查实际 C reader/processor（不会启动 training）：

```bash
uv run --locked --project src/model-training/austin_los python \
  docs/austin_ms3_evidence/training-interface-20261110/check_training_interface.py \
  --current results/austin_los/austin_current_competing \
  --legacy results/austin_los/austin_legacy_schema_v1 \
  --report /tmp/austin-training-interface-new.json
```

报告路径须为新的外部文件。该探针会临时在自身进程内绑定原 C reader 的 SRC/FEATURES，读取后恢复；这只是只读验证 harness，**没有为 training 安装新的路径切换能力**。current 主目录相同时直接沿用默认 resolver；legacy 的 C 读取应明确返回 expected_rejection，B 成功读取证据在数据和 reader SHA 匹配时复用。可选 --review 只检查已恢复的旧 review C，无需为本次主要交接额外下载它。

## 本轮证据与未覆盖范围

[训练接口补测证据](austin_ms3_evidence/training-interface-20261110/) 保存源码/文件契约审查、实际读取命令与退出码、processor 全 train/validation 行 transform 对照、文件前后 SHA 和失败草稿版本说明。既有清洗、94 tests、legacy B 空缓存恢复、旧 review 矩阵审计均复用，未重跑。

本轮不执行模型 fit、预测、评分、test 表现分析或完整 product_v1 workflow。真实读取验证只覆盖仓库已提交接口；Muxin 尚未推送的新 training 实现不在本次可检验范围内。格式/读取成功既不证明跨来源身份无泄漏，也不代表已经训练或部署模型。
