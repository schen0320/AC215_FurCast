# Austin legacy schema 对齐与交接（PR #11）

> 最新合并数据入口为 [combined_competing/v1 正式交接](austin_combined_competing_v1.md)。本页保留先前独立 B 层数据的说明和旧版本状态。

> 本页仍记录独立 legacy B 层交付，不代表当前合并训练包已经发布。Muxin 后续提供的 May 5 legacy/current 合并契约、真实数据预检、迁移批次统计和特征维度决策项见[合并契约预检交接](austin_contract_merge_preflight.md)。该契约允许按已知局限处理跨系统 ID；本页旧 C 导出流程的身份门禁仍只适用于该独立流程，不是新契约的前置条件。

**用途与可用范围：**独立交付 legacy 的 **B 层：清洗后的 intake 特征表与 competing-risks 标签表**，供 Muxin（Jupiter）读取、核对和后续数据准备。已通过真实表读取与完整性验证；不是完整模型输入验证。**legacy/current 未拼接，legacy 未加入正式 train，current validation/test 成员及标签未改。** 本轮没有拟合预处理器、生成新矩阵、训练模型或部署服务。

**Muxin 最新 training 安排：**先继续使用原 `results/austin_los/austin_current_competing/` 的 C 层矩阵包。新 legacy B 表不能只改路径接入现有 training；目录选择、矩阵/processor 配套及最小修改见 [training 数据切换交接](austin_training_data_switch.md)。本 PR 未修改她的 training，也未启用不存在的数据目录参数。

从已清洗 B 表生成配套 C 的新导出流程及具体 ID 疑点见 [clean B→training bundle 交接](austin_clean_to_training_bundle.md)。真实预检保持 legacy 全部 unassigned、fit 前停止；尚未生成包含 legacy 的正式训练包。

- 分支：`codex/ms3-austin-merged-competing-v1`；现有 [草稿 PR #11](https://github.com/schen0320/AC215_FurCast/pull/11)，目标 `milestone3-runcloud`。本轮起始 commit：`cbda6726637ea13f9ca96de625127f9b5f2530b6`；本次代码与 DVC 指针 commit：`b1c00742c656c131c0cb635c0ac3bf775e84b454`（后续证据补充不改变该代码版本）。
- 冻结 MS2 输入：`5b957962138e17f7b745d518da944a98d2f11055`；复用已验证的 PR #11 清洗/配对产物，producer commit `e44e6ff820f583aeb4425a6585045710ee6a9594`。
- **本次 legacy schema 交付唯一推荐拉取目标：**`results/austin_los/austin_legacy_schema_v1.dvc`，Austin remote 为 `gs://ac215-furcast/austin-los`。无需拉取原始四表或旧模型即可读取本次交付；当前 training 仍使用原 `austin_current_competing.dvc`。
- 实际目录：`results/austin_los/austin_legacy_schema_v1/`；主表为 `intake_features.csv`、`labels_and_splits.csv`，详见文件清单。
- 待 Muxin 决定：未来是否、如何进入训练；提供可审查的跨时期身份对应依据；确认复合 breed/color 与 current primary 字段的可靠转换规则。如要扩充标签范围，另行确认 `Rto-Adopt` 和截尾证据。本次独立 schema 交付无需等待这些决定。

## 直接拉取和读取

在 PR #11 对应 checkout 的仓库根目录执行；沿用已有授权 GCP 身份，不把凭证放入仓库。若已安装下述环境，可直接从 `dvc pull` 开始。

```bash
uv venv --python 3.12.15 .venv-austin-ms3
uv pip install --python .venv-austin-ms3/bin/python \
  -r src/data-processor/austin_los/requirements-ms3.lock
uv pip install --python .venv-austin-ms3/bin/python --no-deps \
  -e src/data-processor/austin_los -e src/model-training/austin_los

dvc pull results/austin_los/austin_legacy_schema_v1.dvc
.venv-austin-ms3/bin/python -m los_cox_data.read_legacy_schema \
  --input results/austin_los/austin_legacy_schema_v1
```

需要 DVC CLI 的新环境可另外安装 `dvc[gs]==3.67.1`；已使用的 DVC 环境不必替换。上面的读取命令检查文件 SHA-256、实际 Austin B 层入口、episode/原始 ID 对齐、时间顺序和原有 0.5 天模型时间下限，输出聚合结果；不加载旧模型或 transformer。

Python 读取示例（同一环境）：

```python
from los_cox.data_io import load_aligned_feature_labels

features, labels, metadata = load_aligned_feature_labels(
    "results/austin_los/austin_legacy_schema_v1"
)
assert features.episode_id.tolist() == labels.episode_id.tolist()
assert labels["split"].eq("unassigned").all()
# features 是 episode_id + AAC8；labels 保持 CSV 原始行序。
# metadata["training_readiness_assessed"] 为 False。
```

## 三层接口及兼容性边界

| 层 | current 实际入口/格式 | 本次交付及边界 |
|---|---|---|
| A 原始 intake/outcome | `pyqf-r2dc.json` / `gsvs-ypi7.json`，含 current 原始分类、DOB、primary breed/color 等 | 不伪造 current 原始 JSON；legacy 原文件不修改 |
| B 清洗特征与标签 | `furcast_data.py` 生成 AAC8、episode、event/time/split；新增 `los_cox.data_io.load_aligned_feature_labels` 读取两张真实表 | 本次位于这一层；字段、类型、单位、时间和缺失值已验证，未知语义明确保留缺失 |
| C 编码矩阵 | `train_only_preprocessing.py` 仅 train fit；`export_competing_arrays.py` 导出 NPZ、split label、feature_names、transformer；`los_cox.data_io.load_split` 读取这些文件 | 本次不生成 C、不改原 `load_split` 行为；B 可读取不等于现有模型可直接训练或预测 |

`__MISSING__` 是现有 current B 表使用的类别缺失标记，不是新增的一种医学状态或物种。新增读取入口把数字类型还原为数值、保留类别字符串和原始 ID，按 labels 的物理行序对齐 features。显式空 age 保持缺失，不插补；没有 fit。

## 字段映射

| legacy 字段 | B 层目标字段/类型 | 转换规则 | 无法等价转换的情况 |
|---|---|---|---|
| `animal_type` | `species`，string | Cat/Dog；Kitten→Cat、Puppy→Dog | 非 cohort episode 留在排除记录 |
| `intake_type` | `intake_type`，string | 明确共享的 Stray、Owner Surrender、Abandoned、Wildlife 原义保留 | Public Assist 等未证实等价渠道→缺失，原值保留 |
| `intake_condition` | `intake_condition`，string | Normal/Injured/Sick；Neonate/Neonatal/NEONATAL→Neonate | 其他/未知状态→缺失，不猜测为 Normal |
| `sex_upon_intake` | `sex_at_intake`，string | Intact/Neutered Male→Male；Intact/Spayed Female→Female；Unknown 保留 | 缺失→缺失；不借用 outcome sex |
| `breed` | `breed_at_intake`，string | 本版全部明确标为缺失，原复合字符串在 provenance | 无法证明 legacy breed 等于 current primary breed；不拆首词或猜主品种 |
| `color` | `color_at_intake`，string | 本版全部明确标为缺失，原复合字符串在 provenance | 无法证明 legacy color 等于 current primary color；不猜主颜色 |
| `age_upon_intake` | `age_days_approx`，nullable float，天 | 复用此前验证的 day/week/month/year 近似换算，不重新拟合；7 行缺失 | 不等于 current 由 DOB 计算的精确年龄；不从 outcome age 补齐 |
| `datetime` | `prediction_time`，带 offset 时间；`intake_month`，int 1–12 | America/Chicago 本地入所时刻；逐行核对来源时刻和月份 | DST/解析不可靠 episode 已隔离；不能把无时区字符串当 UTC |
| `animal_id` | labels `animal_id`；provenance `raw_animal_id`，string | 原样保留，不去 `A` 前缀、不转数字 | 共享身份关系未独立验证；来源化 episode ID 只用于追溯 |
| 已验证配对的 outcome | `event_type`，int；`time`，float，天 | Adoption=1；已明确其他离所=2；实际 elapsed duration 另存，模型 time 复用 max(duration, 0.5) | 不产生 event=0；未匹配不认定仍在收容；`Rto-Adopt` 仍隔离 |
| 已验证 episode 键 | `episode_id`，string | 原 review 键不变；真实再次入所保留为独立 episode | 同动物同时间冲突不任意挑选 |

特征表严格只有 `episode_id` 与 AAC8；来源、ID、outcome、event、duration、split、随访不进入特征。映射从 intake 原值读取，不使用 outcome 补特征。标签及时间不重算，复用旧 review 已审查配对，本轮没有重复拉官网最新数据或重新跑全部原始审计。

## 实际数量与清洗决定

| 项目 | 实际数量 |
|---|---:|
| legacy 原始 intake / outcome | 173,812 / 173,775 |
| legacy 完全重复额外 intake / outcome 记录 | 36 / 26 |
| legacy review 唯一 episode | 173,766 |
| 本次独立导出 episode（均 unassigned） | **157,008** |
| adoption / other exit | **81,427 / 75,581** |
| 排除唯一 episode | 16,758 |
| 其中不满足 cohort / 未证实或时间配对冲突 / `Rto-Adopt` 语义待确认 | 10,114 / 5,419 / 1,225 |
| current 原始 intake / outcome | 18,518 / 18,501 |
| current 冻结 train / validation / test / excluded | **7,398 / 5,755 / 3,440 / 1,925**，未改 |

不能按 animal_id 删除再次入所：legacy 在 exact-record 去重后有 13,461 个重复入所动物。173,812 原始 intake 到 173,766 个 review episode 的差额为 36 条完全重复、4 条无效/歧义入所时钟、6 条冲突 episode 键的额外记录；所有原始 intake 行引用仍保留。候选范围内 18 个 exact duplicate 额外来源行，只有整个原始 JSON dictionary 完全相同时才归同一 episode，并保留全部来源行索引。

本次 157,008 行中：breed/color 各 157,008 行明确缺失；intake_type 未映射 9,417 行；condition 未映射 5,515 行；sex 缺失 1 行；age 缺失 7 行。schema/audit 内提供聚合映射计数，原始描述留在 DVC provenance。缺失会影响未来模型可用信息，需要在明确训练方案后评估；不能把本版配上旧模型直接使用。

## 文件清单

全部在 `results/austin_los/austin_legacy_schema_v1/`（8 文件）：

| 文件 | 内容 |
|---|---|
| `intake_features.csv` | 157,008 行，episode_id + AAC8，严格 intake-time 特征 |
| `labels_and_splits.csv` | 157,008 行，原 animal_id、来源、入/离所时间、event/time、原始 duration；split 全 unassigned |
| `episode_provenance.csv` | 157,008 行，源文件和行引用、原始 ID、入所描述；含所有 exact duplicate 行索引，不含动物姓名/地点 |
| `source_intake_provenance.csv` | 复用原 173,812 行 intake 来源/排除记录，覆盖未能形成有效 episode 的输入 |
| `excluded_episodes.csv` | 16,758 个唯一 episode 和排除原因 |
| `schema.json` | 字段/单位/缺失、映射、Muxin 共享 ID 信息及其未独立核实状态 |
| `audit.json` | 实际数量、源 SHA、复用版本、B 层读取结果；分开声明 schema 完成与合并训练未做 |
| `artifact_manifest.json` | 其余七文件大小和 SHA-256；DVC directory hash 覆盖全部八文件 |

新目录 DVC digest：`cf0a6ca082ad725d1a95e4cbfa1061b8.dir`；8 文件，124,479,661 bytes。GCS directory object：`gs://ac215-furcast/austin-los/files/md5/cf/0a6ca082ad725d1a95e4cbfa1061b8.dir`。不要将 content-addressed 对象路径当普通 CSV 目录使用，推荐用上面的 DVC target 恢复。

## 身份、标签与评估的未决事项

Muxin（Jupiter）通过用户在 2026-11-10 转述“animal ID 是共享的”。这是团队提供的新信息，**不是已完成对应验证**。冻结 legacy 是 `A`+6 位数字，current 为 4/5 位数字字符串；字面 overlap 为 0 只作格式诊断，不能证明动物不同。已查仓库、原始字段及官方迁移说明，未找到可审查的转换/迁移 crosswalk。本次不去前缀、猜映射、制造 reviewed 状态；独立 schema 导出正常交付。

将 legacy 正式加入训练仍需 Muxin 提供或指定身份对应核对依据，排除与冻结 validation/test 同动物的 legacy。若扩充当前已选的 observed closed 候选，还需确定 `Rto-Adopt` 项目终点语义、legacy 来源完整性及仍在收容的截尾证据；不得借 current 截止日期给 legacy 截尾。

current eval 沿用 MS2：802 条 unresolved 截尾（validation 174、test 628）及旧 p99/时间下限假设仍是继承限制。本次不修正、不重新拆分、不用 test 表现选规则。未来新预处理器只能在明确 train 上 fit，必须配套重训模型，不能替换旧模型的 transformer。

## 复现本次 schema 投影（可选，不训练）

主交接只需新 target。只有需要重新生成本次八文件时，额外恢复旧 review 与 MS2 指针对应输入；配置 SHA 会拒绝其他快照。旧目标均保留，不修改任何旧 DVC 指针。

```bash
dvc pull results/austin_los/austin_merged_competing_v1_review.dvc \
  raw/austin_los/raw_austin.dvc results/austin_los/austin_current_competing.dvc
.venv-austin-ms3/bin/python -m los_cox_data.export_legacy_schema \
  --review-dir results/austin_los/austin_merged_competing_v1_review \
  --raw-dir raw/austin_los/raw_austin \
  --current-dir results/austin_los/austin_current_competing \
  --out /tmp/austin-legacy-schema-new/data
```

输出必须是新/空目录，不能覆盖已有产物。`configs/legacy_schema_v1.json` 固定消费的旧 review、原始 intake 及 current B 的大小与 SHA，导出前后再次核对。新投影不重配对、不重新拆分、不读取 outcome 更新标签、不拟合。

## 验证和证据

本轮新增 **94 tests passed，exit 0**。两次独立 schema 投影的八文件逐字节一致（54.769 / 50.302 秒）；DVC push exit 0；独立消费者从 0 缓存开始恢复 9 objects / 8 files，全部大小和 SHA 与 producer 一致，恢复后真实 B reader 读取 157,008 行通过（exit 0）。同一读取入口也读取冻结 current B 的 18,518 行通过；这不涉及 current 矩阵或模型重跑。

本轮新增证据单独保存在 [schema-alignment-20261110](austin_ms3_evidence/schema-alignment-20261110/)。包括实际导出命令/退出码/代码 SHA、读取验证、测试、DVC push、独立空缓存恢复、可复现性及交付版本。阶段耗时在外部 receipts，非数据文件；这些是本地预处理日志，未宣称 Cloud Logging 部署。

旧 PR #11 [证据](austin_ms3_evidence/) 与失败日志说明保留：此前 91 tests、两次完整 review 构建 20 文件逐字节一致、旧 target push/空缓存恢复均已通过。本轮复用这些来源审计/标签证据，**没有重跑完整 review 构建或模型训练**。旧 `austin_merged_competing_v1_review.dvc` 名称含 merged，但实际只让 current 进入矩阵，legacy 为隔离候选；它是本次可选复现输入，不是主推荐交付目标。
