# Austin combined_competing/v1 交接

本数据版本采用 Muxin 经用户于 2026-11-10 转述确认的方案：90 列特征、America/Chicago 的 `2025-05-05T23:59:59.999999-05:00` legacy 观察截止、保留原 current 数据及 split 状态。跨系统动物身份不能核实是已知局限，不要求先提供映射表，也不声称已排除所有跨系统同动物泄漏。

正式导出、DVC 上传、初始空缓存恢复、GCS 发布与独立完整下载均已完成。正式本地包、DVC 恢复包和 GCS 下载包都通过了 Muxin 真实 loader；她的原 GCS materializer 也已直接读取发布 URI 并通过验证。未训练模型、评分或部署服务。

数据生成与指针 commit：`4214ba9d380d2a93751609ca879fac4edd0bd6a9`。沿用 [PR #11](https://github.com/schen0320/AC215_FurCast/pull/11) 的 `codex/ms3-austin-merged-competing-v1` → `milestone3-runcloud`。Muxin 当前 training 读取接口验证版本为 `f445d9e3e8ab9356ff45be1c193dc0b57a28bef3`（`milestone3-gcpsetup`）；本 PR 没有改动其训练实现。

| 位置 | 用途 |
|---|---|
| `results/austin_los/combined_competing/v1.dvc` | 11 个核心 C 文件；11 files / 121,193,438 bytes |
| `results/austin_los/combined_competing/v1_provenance.dvc` | 8 个来源、分配、映射、输入和 artifact manifest 文件；159,370,800 bytes |
| `gs://ac215-furcast/austin-los` | 两个 DVC target 的内容寻址 remote |
| `gs://ac215-furcast/processed/austin_los/combined_competing/v1/` | 供最新 training 的 `--data-uri` 读取的发布路径 |
| 同一 GCS 路径的 `manifest.json` | 核心/来源文件大小、MD5、SHA256、DVC digest、Git commit 和冻结 split-ID MD5 |

DVC core digest 为 `75a4d8919aca63c3c75f711c6fcecafc.dir`；来源 digest 为 `4eec951f6ff06092491ef0af85a805f2.dir`。根发布 manifest 是发布元数据，另由 GCS 管理；DVC 来源包内的 `artifact_manifest.json` 覆盖本地数据文件，避免把未来 DVC digest 写回自身造成循环。

| split | episode 数 | adoption (1) | other exit (2) | 行政/原有删失 (0) | 特征数 |
|---|---:|---:|---:|---:|---:|
| train | 166,910 | 85,307 | 79,797 | 1,806 | 90 |
| validation | 5,755 | 2,081 | 2,735 | 939 | 90 |
| test | 3,440 | 1,268 | 1,544 | 628 | 90 |

train = 原 current 7,398 + legacy 159,512。legacy train 为 81,445 adoption、76,823 other exit、1,244 按 contract 假设的行政删失。原 current 中已排除的 1,925 条仍被排除，没有因“保留 current”重新纳入 train；legacy 14,254 条排除记录的原因保存在来源包。完整特征和 master 表各 192,284 行，包含未进入活动 split 的审计记录，不能把 master 的总行数当作训练样本数。

核心目录包含 `X_train.npz`、`X_validation.npz`、`X_test.npz`、三个 `labels_*.csv`、`intake_features.csv`、`labels_and_splits.csv`、`feature_names.json`、`train_fitted_preprocessor.joblib` 和 `audit.json`。来源目录包括逐 episode 分配/排除、legacy 原始行引用、全部四表的 source-record hash 索引、字段映射、输入 manifest、明确确认的政策以及 artifact manifest；没有动物姓名、地址或凭据。

原 current validation/test 的成员、顺序及标签 CSV 字节均保留。对应 SHA256：

- validation：`b5fca124fc7a9925f788ee65b3f31519d523af31980da5ed02f8544675a04246`
- test：`5b78c6cc62988483fc81d299ddfa804c6bdb9eae1bec7f1f37b63c60c551530b`

90 列的完整顺序由包内 `feature_names.json` 定义，SHA256 为 `b59fcf936108f7317f26c82f475f267897145bd55edda914c83e8a2f06967914`。新增四个 Unknown/Other one-hot 列，旧列顺序也随之变化。配套 preprocessor SHA256 为 `f8e47126fcb57450d8bc69396eb6c319c02560cf4e9c03ed64fe2e23b622699e`。它在此前真实 `retain_eod` 预览的同一份合并 train 上拟合，本次在严格核对输入、训练成员和全部 transform 后复用原字节，没有重复拟合。独立算术检查确认 scaler 看过 166,910 条 train，年龄插补中位数为 365.25 天，类别/稀有类别统计来自 train。validation/test 始终仅 transform。

**Muxin 拉取和切换。** 她的现有完整 training checkout 需要包含 `f445d9e` 的 `los_cox.data` 和 `--data-uri` 接口；PR #11 自带的旧 training CLI 不是本次验证入口。使用她已有的配套环境，在 training 包目录执行以下只读数据命令即可验证新路径：

```bash
cd src/model-training/austin_los
uv run --locked python - <<'PY'
import json
from los_cox.data import materialize_data, load_splits

uri = 'gs://ac215-furcast/processed/austin_los/combined_competing/v1/'
directory = materialize_data(uri, include_test=False)
train, validation, test = load_splits(directory, include_test=False)
assert train.X.shape == (166910, 90)
assert validation.X.shape == (5755, 90)
assert test is None
assert len(json.loads((directory / 'feature_names.json').read_text())) == 90
print(directory, train.X.shape, validation.X.shape)
PY
```

默认读取不会加载或评分 test split，也不下载 test 矩阵/标签或 master labels；仍会下载通用 `intake_features.csv`。本次独立完整性验证另行读取了 test 矩阵/标签用于校验，未做性能评分。

在她原有训练命令中，将 `--data-uri` 换成上面的 URI，并为新模型选择独立的 `--output-uri`。以下是已核对参数的示例，**本次没有执行**：

```bash
uv run --locked los-cox-train \
  --model cox_cs --config configs/cox_cs.yaml \
  --data-uri gs://ac215-furcast/processed/austin_los/combined_competing/v1/ \
  --output-uri gs://ac215-furcast/models/austin_los/cox_cs-combined-v1-NEW_RUN \
  --seed 42 --run-name cox_cs-combined-v1
```

把 `NEW_RUN` 换为本次唯一的运行标识。新模型必须与这份 90 列矩阵、相同顺序的 feature_names 和同版本 preprocessor 配套；旧 86 列模型或旧 preprocessor 不可混用。后续 API 接入新模型时也需要携带这一套文件，本次没有变更 API 或部署。

如通过 DVC 恢复，在具有本 PR 文件的 checkout 根目录使用已有 ADC 身份执行：

```bash
dvc pull -r austin_los \
  results/austin_los/combined_competing/v1.dvc \
  results/austin_los/combined_competing/v1_provenance.dvc
```

数据目录为 `results/austin_los/combined_competing/v1/`，来源目录为同级 `v1_provenance/`。旧 current、MS2、独立 legacy B 和 prior review 目标均保留。

冻结 ID 名单在 Muxin 的 `f445d9e` Git tree 中受版本管理，本 PR checkout 的本地副本被忽略；本次逐字节核对了远端 blob、本地副本及 MS2 labels 的 episode 顺序。若重新构建时本地 `splits/` 不存在，可先从已恢复的原 current C 导出相同名单，配置中的 SHA 会继续拒绝不同字节：

```bash
python src/model-training/austin_los/scripts/export_split_ids.py \
  --data-dir results/austin_los/austin_current_competing \
  --version v1 --out src/model-training/austin_los/splits
```

**来源、规则与局限。** 数据源固定于 MS2 `5b957962138e17f7b745d518da944a98d2f11055`，没有用官网新下载替换。配对选择同动物、严格晚于本次 intake 且严格早于下一次 intake 的最近 outcome。未知结局、冲突和不可靠时间仍隔离；未匹配 outcome 的行政截尾是在来源完整性尚未完全证明时接受的合约假设，不能称为“确认仍在收容所”。其中 37 条活动 legacy 删失区间跨过后续 intake，已保留并标记；这可能影响历史 LOS 分布。

current 没有已验证的迁移标记，日期窗口只是诊断，已按确认方案保留原记录。跨系统物理动物身份无法对应；来源前缀只用于系统内分组，不证明不同系统中的动物相互独立。legacy 的复合 breed/color 未被猜测为 current primary breed/color，Unknown 带来的信息损失保留在映射报告中。冻结 current eval 继承原 MS2 的截尾、p99 和时间下限假设；没有用 test 表现调整规则。

**验证证据。** 入口为 [formal-release-20261110](austin_ms3_evidence/formal-release-20261110)。本轮 24 个正式提升测试、20 个发布脚本测试、11 个存储 API 测试通过；真实数据验证与这些合成/假客户端测试分开记录。发布脚本通过现有 ADC 的 Google Storage SDK 路径逐对象 create-only 上传，根 manifest 最后写入；SDK 原 `gsutil` 的匿名 401 没有被当作目标不存在。

| 实际阶段 | 退出码 / 用时 | 验证结果 |
|---|---|---|
| 正式提升 | 0 / 28.549s | 输入、批准配置、全部矩阵 transform、冻结标签核对通过；没有重复 fit |
| 正式本地包真实 loader | 0 / 15.917s | 三套矩阵、标签、列顺序、preprocessor 和 train-only 统计通过 |
| DVC push | 0 / 56.627s | Austin remote 上传完成；本次新增上传18个内容对象 |
| 初始空缓存 DVC pull | 第3次 0 / 313.413s | 初始缓存0对象；恢复21个cache对象、19文件/280,564,238B，逐文件MD5/SHA/size一致；前两次传输失败记录保留 |
| DVC 恢复包真实 loader | 0 / 31.415s | 三套矩阵和全部 transform 通过，DVC status 为 `{}` |
| GCS 发布 | 0 / 109.278s | 22对象/281,001,337B，generation=0防覆盖，逐对象校验，manifest最后写入 |
| GCS 独立下载 | 0 / 713.161s | 22对象完整MD5/SHA256/size、generation、对象清单及本地源前后状态均通过 |
| GCS 下载包真实 loader | 0 / 30.349s | 完整三split、来源manifest、全行transform通过，最大绝对误差`6.66e-16` |
| 原 GCS materializer + 默认 loader | 0 / 153.781s | 真实URI直接读取train/validation通过，与完整回验使用相同manifest；未加载或评分test |

完整回执位于 [delivery.json](austin_ms3_evidence/formal-release-20261110/delivery.json)、[DVC恢复](austin_ms3_evidence/formal-release-20261110/dvc-empty-cache-recovery.json)、[GCS下载](austin_ms3_evidence/formal-release-20261110/gcs-readback.json)、[GCS真实loader](austin_ms3_evidence/formal-release-20261110/gcs-real-loader.json)和[直接URI读取](austin_ms3_evidence/formal-release-20261110/gcs-default-real-loader.json)。[manifest副本](austin_ms3_evidence/formal-release-20261110/manifest.json)与GCS原件字节相同，SHA256为`e8aa7b632c205943ca64e06f6a9b81f4887b71513e7b138434f67a043cc999f8`。

实际命令、退出码和耗时保存在同目录的`*-run.json`及恢复回执；[logs/](austin_ms3_evidence/formal-release-20261110/logs/)保留成功日志和恢复失败版本，个人本机路径已脱敏。本地未脱敏原件的SHA与Git脱敏文件的SHA分别记录。DVC前两轮使用60秒请求时限时发生大对象传输失败，第三轮使用300秒/jobs2继续既有隔离缓存后成功；没有伪装为首次成功。GCS回验脚本另一次过严的本地Git跟踪前置检查在任何下载前停止，修正后完整回验通过，失败回执也保留。

复核工具 [validate_bundle.py](austin_ms3_evidence/formal-release-20261110/validate_bundle.py)固定真实 loader 源码哈希，核对所有矩阵行、标签、特征坐标、preprocessor 全量 transform 与 train-only 学习统计；不会调用模型 fit 或打分。验证环境、独立缓存和下载目录保留在本机交接目录；凭据没有进入数据包或Git。
