# 从已清洗 legacy 表到 Austin training 配套包

> 当前交付请使用 [combined_competing/v1 正式交接](austin_combined_competing_v1.md)。以下是保留的旧身份门禁导出路线，不适用于 Muxin 已确认的新合并政策。

> Muxin 后续提交的 `legacy_current_merge_spec.md` 已新增独立的合并数据契约。该新契约的实施、2025-05-05 截止日预检、current 迁移候选统计及 90 列特征差异见[合并契约预检交接](austin_contract_merge_preflight.md)。本页描述的是较早的 clean-B→C identity-gated 导出路线；其中要求身份映射的门禁不适用于新契约，但该旧导出器及其历史状态仍保留。

**当前结果：导出流程已实现；正式包含 legacy 的训练包尚未生成。** 清洗/schema 对齐结果继续复用，没有重新配对、重新拆分或下载新动物记录。真实输入预检在身份规则未确认时返回 `needs_identity_rule` / exit 2：157,008 条 legacy 全部 `unassigned`、纳入 train=0、未调用 preprocessor.fit、未创建新 C 目录。这里的 exit 2 是明确的门禁结果，不是成功发布。

唯一待补的信息是：**这两套冻结快照中，同一动物的 legacy/current 编号如何对应，具体共享哪个字段或遵循什么规则。** 不要求 Muxin 手工制作全量表；字段说明或可核对的同动物编号例子可以先解决当前疑点，之后再据确认的规则准备导出所需 identity 输入。

## 给 Muxin 的具体问题

> 你说“共享 ID”是指各时期自己的 intake↔outcome，还是 legacy↔current 跨时期？若是跨时期，请指出 current 保留旧 A 编号的字段/文件，或给一只已确认动物的“旧 A 号→current animal_id”例子。

## ID 疑点的实际核对

| 已核对事实 | 含义 |
|---|---|
| legacy 原始表只有 `animal_id`；current 同时有 `id`、`animal_id`，两列在原 JSON 中都是数字文本 | 数字格式在 pandas/本地转换前已存在 |
| 原 MS2 配对代码明确使用 `animal_id`；来源索引把 `id` 另存为 raw_record_id | 没有把 current 的 id 错当成 animal_id 来做本次审计 |
| 当前 intake 官方元数据列名分别是 ID / Animal ID，列描述为空 | 能确认列名，不能凭空赋予 id 一个官方未定义的身份语义 |
| current intake/outcome 有 3,015 个相同 id，全部对应不同 animal_id | 替换成 id 会错误连接动物，不能用它解决共享编号问题 |
| 同一 current animal_id 对应多条 id；所有 current 字符串字段中未发现 A+6 位旧编号 token | 已检查其他可见字段，没有在冻结文件中找到直接桥接字段 |
| legacy 的 intake/outcome animal_id 交集 155,423；current 内部交集 16,716 | 各时期自己的 intake↔outcome 确有共享 ID；这不证明跨时期编号对应 |

只展示所需 ID、文件与零基行号，不导出姓名或地点：

- legacy：`animal_id=A047759`，`wter-evkm.json` row 8236 ↔ `9t4d-g238.json` row 11094，是经原始文件复核的同号配对。
- current intake：`pyqf-r2dc.json` row 0，`animal_id=7022`、`id=6846`。
- current 反例：同一个 `id=12912`，intake row 3473 的 animal_id=12725；outcome row 1 的 animal_id=5994。

**这些 legacy/current 示例没有被认作同一动物。** 字面 ID 无交集不等于没有同一动物；不能去 A、补零、加偏移或用来源前缀假定动物独立。Muxin 的“共享 ID”信息保留为团队说明，没有伪造 matched、reviewed_no_current_match 或人工审核记录。

元数据依据：[current intake 官方字段说明](https://data.austintexas.gov/api/views/pyqf-r2dc.json)；[Austin 2025 年 5 月迁移报告](https://services.austintexas.gov/edims/document.cfm?id=453054)确认 May 5 换数据库及迁移期间报告完整性限制，未提供编号转换。其余本轮 metadata 请求失败及此前已保存的官方审阅范围在 [ID 调查报告](austin_ms3_evidence/paired-export-20261110/id-field-investigation.json)逐项注明，不把未能获取的响应写成验证成功。

## 最新 training 契约

远端集成目标 `milestone3-runcloud`：`a19be4434ca5dfd8104922e13455427cb8e382b8`；本轮开始时 PR #11：`7bcbadc03e5179626f2ea27c1ae90abff7ef92e4`。固定两 commit 的远端 Git tree 比较 31 个相关文件：除了 PR 新增 B reader 的 data_io.py，原 C loader 函数与其他入口相同。本轮不修改 Muxin training。

配套 C 包仍含：

- `X_train.npz / X_validation.npz / X_test.npz`，CSR 有限数值矩阵。
- `labels_train.csv / labels_validation.csv / labels_test.csv`，9 列 LABEL_COLUMNS，含连续 matrix_row，逐行对应矩阵。
- `feature_names.json`、`train_fitted_preprocessor.joblib`，列名及顺序与同版本矩阵配套。
- `intake_features.csv`（episode_id + AAC8）、`labels_and_splits.csv`、`audit.json`。

新导出另保存 legacy_assignment、实际提供的 identity 输入及依据、输入 hashes 和 artifact manifest。future C 与旧模型不得混配；训练入口的统一目录/独立输出选择仍由 Muxin 按 [已有切换说明](austin_training_data_switch.md)实现，本 PR 没有为她新增 training 参数。

## 新导出流程的边界

实现：`los_cox_data.export_clean_competing`。

1. 用 `configs/clean_competing_v1.json` 的精确文件清单、大小和 SHA 核对已清洗 legacy B、原 MS2 current C、旧 review 的 current_history_links。原始清洗、outcome 配对与 current p99/cutoff 计算不重跑。
2. legacy 输入必须仍全 unassigned、已观察 event1/2，elapsed/time/floor 一致且不超过既有 train 时间边界。没有 outcome 的原始记录仍按旧审计隔离，不自动标成在所或截尾。
3. 缺少 identity 依据时在 fit 前停止；没有安全 legacy train 行时也停止，**不回退生成一个冒充 legacy 训练包的 current-only 新目录**。B 源不改、不制造人工 review 状态。
4. 如以后有具体依据，读取显式 identity links 与相配 sidecar：CSV 为 legacy_animal_id,current_animal_id,status；JSON 含 basis、reference、identity_links_sha256。它们记录提供的依据及原表哈希，文件存在不等于程序已独立证明真实身份。不得仅根据零交集自动生成 reviewed_no_current_match。
5. 复用已有身份门禁：排除映射到冻结 validation/test 动物的候选、重复/冲突 episode、跨来源和 canonical legacy 时间重叠；未知身份继续 unassigned。current_history_links 只参与身份/时间参考，不进入特征、训练或新标签。
6. current train 保留原矩阵行顺序，追加确定排序的安全 legacy；只在该明确 train 上复用 `fit_competing_preprocessor`。validation/test 仅 transform，标签 CSV 直接复制原字节，episode/matrix_row 不变；不重标、不重新分 split。
7. 配套输出在新目录的同文件系统临时目录中准备，校验完整 matrix/names/labels、全部行 transform 一致性与真实 C loader 读取后发布；拒绝已存在输出目录。调用者应使用独立的新输出父目录，这不宣称能阻止第三方并发替换目录的所有竞态。

`legacy_assignment.csv` 保留 raw_animal_id、原 episode、来源、canonical ID 和实际排除原因；正式 C 标签使用 canonical ID 进行 split 隔离校验，B 源始终保留原始编号。未完成身份解析的数量单列，不能把门禁报告中的“已解析身份 overlap=0”解释为所有动物均无重叠。

## 样本选择限制

现有 157,008 条 legacy 只包含合格、已观测离所且位于训练时间边界内的 episode；它们不代表全部历史 intake。这会带来选择偏差，例如未解决/缺失 outcome 的 episode 未进入候选。新导出审计明确保留该限制，没有补造随访或行政截尾来凑齐样本。主 breed/color 仍为缺失、原复合值在来源 B provenance 中，信息损失也记录在 audit；没有通过 test 表现选择补值或筛选规则。

## 运行真实预检（当前可执行）

使用 [schema 交接文档](austin_ms3_preprocessing.md)的隔离 Python 环境；已有授权 GCP 身份保持在 checkout 外。以下三个旧 target 原样保留：

```bash
dvc pull results/austin_los/austin_legacy_schema_v1.dvc \
  results/austin_los/austin_current_competing.dvc \
  results/austin_los/austin_merged_competing_v1_review.dvc

.venv-austin-ms3/bin/python -m los_cox_data.export_clean_competing \
  --legacy-dir results/austin_los/austin_legacy_schema_v1 \
  --frozen-dir results/austin_los/austin_current_competing \
  --history results/austin_los/austin_merged_competing_v1_review/current_history_links.csv \
  --out results/austin_los/austin_current_legacy_competing_v1 \
  --report /tmp/austin-clean-export-preflight-new.json
```

当前未提供 identity 输入，预期 exit 2、included_legacy_train=0、fit=false；新 C 输出目录应不存在。report 必须是新文件，不覆盖旧报告。**本轮尚无 `austin_current_legacy_competing_v1.dvc` 可拉取，不创建空指针或发布占位数据。**

得到 Muxin 的具体字段/规则答复并核对后，再据此准备真实 identity links/evidence，通过 `--identity-links` 与 `--identity-evidence` 输入；不要求她先手填整个文件。随后执行正式新目录导出 → 添加独立 DVC 指针 → Austin GCS push → 隔离空缓存恢复 → 同版本 training loader 读取验证，成功后才称数据包交付。

## 本轮验证与交接状态

最终新增测试 **51 passed（pytest 18.12 秒，exit 0）**，仅使用明确标注的合成身份数据验证有依据的正向导出、train-only fit、冻结评估、真实 C loader 和可复现性。最终真实预检 exit 2、30.739 秒，157,008 全 unassigned，fit=false，未创建 C 目录；所有源文件前后 SHA 一致。

[证据目录](austin_ms3_evidence/paired-export-20261110/)区分：最新远端契约、具体 ID 核对、真实无身份预检、合成小数据的有身份正向 C 导出测试。正向测试中的 identity 记录是明确标注的 synthetic fixtures，绝不是给真实动物伪造审核。

当前没有正式新数据包，故本轮没有 DVC add/push；已发布的 B 和旧 C 数据、指针、GCS 对象、current validation/test、旧模型和 Muxin training 保持原样。没有训练模型、部署、评分 test 或自动合并 PR #11。
