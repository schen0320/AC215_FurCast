# Austin Current 生存分析处理变更总结

## 目标与范围

本次处理将 Austin **current** 数据接入 competing-risks 生存分析。当前风险集使用 `event_type` 和 `time`：领养为 `event_type=1`，其他离所为 `event_type=2`，在该 split 的行政截止时间前仍未观察到离所为 `event_type=0`。本次分析范围不包含 legacy 生存分析。

## 代码变更

- `furcast_data.py`
  - current 记录只生成 intake 特征和原始事件信息，不生成 `long_stay_30d`。该二分类标签仍只在 legacy 路径中生成。
  - 保留唯一的 current cutoff 定义 `CURRENT_CUTOFFS`，供 pipeline 和 competing-risk 处理共同使用。
  - `competing_split()` 按动物 intake 时间分组；跨 split 的动物排除；各 split 按自己的 cutoff 重建 `event_type/time`。cutoff 后发生的离所按该 cutoff 记为删失，而不是按结果是否已知过滤。
  - current builder 不接受旧的 validation/test split 日期参数；current split 在 competing-risk exporter 中生成。
- `train_only_preprocessing.py`
  - 增加 `fit_competing_preprocessor()`：年龄中位数填补、`log1p` 和标准化；intake 月份做 sin/cos 周期编码；类别变量采用 one-hot，并将频数低于 20 的类别合并。
  - 拟合范围为 train；validation/test 仅 transform。
- `export_competing_arrays.py`
  - 调用 competing-risk split、审计和 train-only 预处理，导出 `X_{train,validation,test}.npz`、对应 labels、特征名、预处理器和 `audit.json`。
  - 未解析记录的排除阈值由 test/snapshot cutoff 减去 train adoption LOS 的 p99 得出；该 snapshot cutoff 是显式 cutoff 输入，不使用运行时当前日期。
- `run_data_pipeline.py`
  - current cutoff 从 `furcast_data.CURRENT_CUTOFFS` 导入，不再重复定义。
  - current 使用 `export_competing_arrays.py`；legacy 仍使用 `export_austin_arrays.py` 和旧 split 参数。
  - `--skip-austin`、路径参数、输入依赖检查及其他数据集 pipeline 逻辑保留。
  - current 处理后目录仍叫 `austin_current_arrays`，以保留原 pipeline 输出路径约定。
- `test_guards.py`、`test_pipeline_paths.py`
  - 覆盖 current 不生成二分类标签、current/legacy 分别调用新旧 exporter、current 使用共享 cutoff，以及 legacy split 参数仍保留。
- `docs/RUNBOOK.md`、`docs/TARGETS_AND_SPLITS.md`
  - 更新 current 生存分析的运行命令、标签定义和切分说明。

## Cutoff 与时区

`CURRENT_CUTOFFS` 当前值为：

| split | cutoff |
|---|---|
| train | 2026-01-01 00:00 `-06:00` |
| validation | 2026-07-01 00:00 `-05:00` |
| test / snapshot | 2026-10-11 19:00 `-05:00` |

Austin 时区显式定义为 `America/Chicago`。无 offset 的源时间按 Austin 本地时间解析；带 UTC offset 的源时间会被隔离，以避免混用时钟约定；DST 歧义或不存在的本地时间也会被隔离。split 与 cutoff 比较前统一转为 UTC。手动将进程时区分别设为 UTC 和 America/Chicago 对同一合成数据运行，输出的 split、标签、time 和 censor cutoff 完全一致。

cutoff 仍是 `furcast_data.py` 中的代码常量，不是独立配置文件。刷新数据快照时，应审查并有意更新 cutoff；`fetch_public.py` 写入的 `retrieved_at` 只记录下载时间，不会自动改动建模 snapshot cutoff。

## 当前数据验证

使用仓库中的 current raw 快照运行标签构建和 competing-risk 导出，得到：

| split | rows | adopt (1) | other exit (2) | censored (0) | features |
|---|---:|---:|---:|---:|---:|
| train | 7,398 | 3,862 | 2,974 | 562 | 86 |
| validation | 5,755 | 2,081 | 2,735 | 939 | 86 |
| test | 3,440 | 1,268 | 1,544 | 628 | 86 |

current labels 中没有 `long_stay_30d`。当时的预处理/路由测试通过；真实产物测试因其默认查找路径下没有生成数据而跳过。

## Legacy 决定与限制

本次**不把 legacy 纳入 current 生存分析结果，也不声称 legacy 已完成 competing-risk 重建**。legacy 的风险集、未匹配记录观察覆盖、适用 cutoff 和删失规则尚未重新审定，作为 limitation 留待后续处理。

为避免破坏现有使用方式，legacy 代码路径暂时保留旧 `long_stay_30d` 标签和 `export_austin_arrays.py`。因此默认运行 pipeline 且提供 legacy raw 文件时，legacy 仍会生成旧格式数组；这部分与 current 生存分析分开，不应与 current 模型或指标合并。`--skip-austin` 会跳过 legacy 和 current 两个 Austin 阶段。

后续若要处理 legacy，应先单独核实 legacy 的观测窗口、未匹配记录含义和行政 cutoff，再决定是否可以用与 current 相同的 competing-risk 规则重建标签；在此之前不应把 legacy 二分类数组解释为生存分析数据。
