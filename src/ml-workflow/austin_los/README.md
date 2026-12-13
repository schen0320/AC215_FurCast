# Austin MS5 — GKE 前的任务与编排

当前入口：本地 `run_ms5.py`；KFP 编译/提交 `cli.py`。Workflow 负责顺序、状态、触发和传递产物，
采集、预处理、训练、评估、归档逻辑分别位于各自任务目录。原 v2 DAG 仅通过 `--legacy-v2` 使用，
说明见 [README-v2.md](README-v2.md)。历史 v1 数据与 final-test 结果没有修改或重新评分。

## 任务目录与职责

| 阶段 | 实现 | 主要输出 |
|---|---|---|
| 采集 | `src/data-collector/austin_los/{fetch_public,snapshots,ms5_task,simulate}.py` | raw JSON、源 manifest、元数据 |
| 预处理 | `src/data-processor/austin_los/{ms5_data,batches,ms5_task}.py` | current/combined、质量审计、冻结批次 |
| 训练 | `src/model-training/austin_los/retrain.py`，复用 `scripts/train.py` | 两模型、各自 preprocessing/schema、fit provenance |
| 评估 | `src/model-training/austin_los/promotion.py` | 同批评分、bootstrap、gate |
| 发布准备 | `src/model-deploy/austin_los/release.py` | release、真实 predictor smoke、deployment plan |
| 持久化 | `src/model-deploy/austin_los/{storage,archive_task,provenance}.py` | 完整版本归档、SHA256、GCS generations |
| 编排 | `run_ms5.py` / `pipeline_ms5.py` / `cli.py` | 状态、阶段依赖、运行 ID |

数据规则在 processor 的 `configs/ms5.json`；评估规则在 training 的 `configs/promotion.json`。
Workflow 的 `configs/ms5.json` 只指向这些任务配置。没有引入 Prefect、数据库或新的模型算法。

```mermaid
flowchart LR
  Trigger[定时 / Austin 代码更新 / 手动] --> Collect[Collector: current + legacy]
  Collect --> Check[Processor: 质量与内容变化检查]
  Check --> Freeze[固定月份 / 随访 / 冻结名单]
  Freeze --> Train[Training: Cox + LightGBM 从头训练]
  Train --> Eval[同批比较 / 来源重叠检查 / bootstrap]
  Eval --> Release[Release: gate + serving smoke]
  Release --> Archive[本地完整归档 / 可选 GCS]
  Archive -. 尚未实现 .-> GKE[未来 GKE rollout 与 rollback]
```

## 本地完整运行

从仓库根目录：

```bash
uv sync --locked --project src/model-training/austin_los --python 3.12
uv run --locked --project src/model-training/austin_los python src/ml-workflow/austin_los/run_ms5.py \
  --mode simulated --workdir outputs/austin-ms5
# 相同输入应跳过；修改虚构训练动物年龄后重新训练：
uv run --locked --project src/model-training/austin_los python src/ml-workflow/austin_los/run_ms5.py \
  --mode simulated --workdir outputs/austin-ms5 --simulation-revision 1
# 真实数据，默认只在本地保存：
uv run --locked --project src/model-training/austin_los python src/ml-workflow/austin_los/run_ms5.py \
  --mode real --workdir outputs/austin-ms5
```

`--raw-dir` 可读取一份已有完整原始快照；校验 manifest 的 SHA256 后复制，包含采集元数据。
`--as-of` 不允许真实未来日期，也不能超过原始快照的采集日。旧快照不会因等待几天而获得新随访。
`--batch-month YYYY-MM` 选择明确的冻结入所月份。`--force` 不绕过质量、批次使用或晋级检查。
模拟的 as-of 固定为 2028-01-01，仅用于虚构 fixtures；不是未来真实数据。

macOS LightGBM 需要 `libomp`。若 uv Python 缺少本机 CA，设置可信 `SSL_CERT_FILE` /
`REQUESTS_CA_BUNDLE`，不要禁用 TLS。建议 `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2`。

## 数据与冻结评估批次：具体例子

按 intake 选 cohort，再匹配 outcome；不能只从已离所动物中选样本。已批准的两个模糊状态、
冲突 episode、负时长和逆序时间线，按整只动物从两表隔离并计数；其他未知状态阻断。
特征预处理和领养时长 p99 只从训练数据学习。缺失 outcome 的删失处理仍是继承的启发式规则，
不是经核实的库存。跨 source 的 legacy 动物身份映射仍有限制。

新的规则是完整自然月，不再每日滑动评估样本。假设 batch=2027-09：

| 集合 | 入所范围（左含右不含） | 结果观察截止 |
|---|---|---|
| train | 2027-05-04 之前 | 2027-05-04 |
| validation | 2027-05-04 至 2027-09-01 | 2027-09-01 |
| promotion | 2027-09-01 至 2027-10-01 | 2027-12-30 |

同批次以后重跑仍使用同一截止日。保存 episode/animal ID、窗口及有效数据 hash；冻结数据改变就
停止，不静默换题。真实批次在第一次评分前写 consumed；失败后也不把它恢复为“未看过”。
修改候选模型须等待下一批成熟评估数据。模拟模式允许重复演示，但始终不能晋级。

在默认 `promotion` 用途中，历史 final-test 动物排除，当前 train/validation/promotion 也做动物隔离。`labels_test.csv`
是复用加载接口的名称，其角色明确标为 NEW promotion cohort，不是历史 final test。
最低样本/事件/随访检查是操作性规则，不代表完成统计功效计算。

默认 `promotion` 设置不接受 2026-10-12 之前开始的月份，因此第一个完整月份为 2026-11，观察截止为
2027-03-01。截至 2026-12-08，真实晋级流程应在训练前返回 blocked，保留旧部署。
真实数据的完整历史回放可以现在运行，使用显式 `--evaluation-purpose historical-replay`，见文末。
这比之前的每日滚动方案更保守，不应再沿用“2027 年 1 月即可开始”的旧说明。

## 从头训练、比较和模型来源

每次重新创建 Cox/LightGBM，调用已有 fit；不从线上 checkpoint 继续训练。训练数据包括本次
规则允许的历史样本与新样本，并非只用新增行。真实 LightGBM 使用原 combined adapter。
每个模型保存 hashed train+validation animal IDs，因为 validation 也影响 alpha/early stopping。

`--incumbent /trusted/release.json` 提供经过核实的现任模型。模型、预处理器、schema 和
fit_provenance.json 都必须有匹配的 SHA256；缺失来源或评估动物与旧/新模型 fit 名单重叠则拒绝。
每个模型用自己的预处理器，在同一批原始动物记录上重新打分。不能用旧报告数字比较新批次。

Gate 保留 d0/d30 的 Brier/BSS、C-index、校准不退化规则，并要求至少一个主要指标改善。
另外做 200 次按动物配对 bootstrap：预先指定的 d0 Brier 改善 95% 区间下界必须 > 0。
d30 区间供审计；不声称所有指标都有联合显著性。模拟、无可信基线、NaN、支持不足均不能晋级。
这是一套保守操作协议，并非通用行业认证。尚未实测真实成熟 cohort 的性能和资源消耗。

已有生产信息不能直接用“最新训练模型”替代：Cloud Run 历史使用 DVC Cox M1 + LightGBM
`dgc7360k`。只读审计入口在 `los_cox_deploy.audit_incumbent`，输出配置、generation-pinned
文件和限制。控制面配置不能证明进程内存中的模型 bytes；不能据此伪造 baseline_verified。

## 输出在哪里：本地与 GCS

```text
<workdir>/<real|simulated>/
  legacy/                         # 本地 legacy 缓存
  ingestion.json                  # 已通过入口检查的源快照
  state-schema.json
  latest.json                     # 最近运行，可为 blocked/failed
  completed.json                  # 完成指纹，不在训练/上传失败时推进
  approved.json                   # 仅真实 gate 通过后；不表示 deployed
  batches/<YYYY-MM>/
    manifest.json                 # 固定名单、窗口、hash
    state.json                    # 可供 CI 恢复的紧凑校验
    consumed.json                 # 评分前占用；真实模式不可重复
  runs/<UTC时间-随机ID>/
    raw/                          # 四张源表与采集元数据
    current/                      # 特征、labels/splits、X_*.npz、preprocessor、audit
    combined/                     # 真实 LGBM 的合并数据（模拟不生成）
    batch-manifest.json
    candidate/{cox_cs,lgbm}/local/ # model/preprocessor/schema/config/metrics/provenance
    comparison-incumbent/         # 提供旧模型时保存其可复现副本
    code/source/                  # 本次可执行源码、配置、依赖 lock
    code/environment.json         # Git SHA、实际代码 hash、安装包版本
    run.json
    metrics.json                  # 同批新旧模型指标；非训练目录中的 validation metrics
    uncertainty.json              # 有 incumbent 才产生
    gate.json
    release.json
    deployment-plan.json          # dry-run；没有 GKE 写操作
    archive-manifest.json         # 每个文件的 SHA256/字节数，最后封存
    publication.json              # 实际 GCS 上传并读回验证后的本地回执
```

每次运行新目录，不覆盖已封存版本；blocked 运行只包含已执行阶段产物。
`.gitignore` 已排除 outputs、模型和原始数据；这些大文件不提交 Git。

实际授权的云端目标：`gs://ac215-furcast/austin/ms5/`。
启用 GCS 需已有 ADC 和适当的对象读写权限，不由代码创建 bucket/IAM：

```bash
uv run --locked --project src/model-training/austin_los python src/ml-workflow/austin_los/run_ms5.py \
  --mode real --workdir outputs/austin-ms5 --gcs-prefix gs://ac215-furcast/austin/ms5
```

归档位置是 `<prefix>/<mode>/runs/<run_id>/`，完整保存 raw、processed、模型及代码。
对象 create-only；每个上传对象下载读回后核对 SHA256；archive-manifest 最后写入作为完成标记。
失败可对同一目录重试，只有远端字节完全一致才接受；不会覆盖冲突对象。
使用 `python -m los_cox_deploy.storage restore --uri <run-prefix> --out <new-local-dir>` 恢复，
每个文件重新核验 SHA256 和长度。GCS 发布不修改 W&B production alias 或线上模型。

真实多 runner 使用 `<prefix>/real/batches/<month>/consumed.json` 的 create-only 条件防止重复评分。
本地文件锁不能替代该云端条件。归档失败时不更新 completed/approved；消费标记保留。

## GitHub Actions 与 KFP pipeline

`.github/workflows/austin-ml.yml` 配置每日 11:17 UTC、新 Austin 代码 main push 和手动运行。
它调用本地编排任务；有意义的源内容/代码/config变化才重训，只有日期或运输元数据变化不会重训。
相同批次内，源码变化也不能绕过 consumed。文档和测试变化不触发 ML 重训。

CI 保存 completed 与紧凑批次状态 90 天；报告/候选模型 14 天。raw/processed 不存 GitHub artifact，
完整长期归档走 GCS。真实 CI 使用 `--require-durable-state`，缺少 GCS 时不能进入真实评估。
可选 repository variables：`AUSTIN_MS5_GCS_PREFIX`、`AUSTIN_MS5_WIF_PROVIDER`、
`AUSTIN_MS5_SERVICE_ACCOUNT`、`AUSTIN_MS5_INCUMBENT_URI`。WIF 使用现有配置，不自动创建权限。
没有可信 incumbent 时仍拒绝晋级。尚未推送/触发 GitHub hosted workflow。

新的 KFP DAG：collect-data → preprocess → train-models → validate-release → archive-release。
每个 component 调用所属任务模块，不在 workflow 里重写处理/训练函数。它是显式手动提交的运行，
会执行训练任务；自动数据变化筛选由 Actions/local runner 负责。真实评分有 GCS 批次排他锁。
KFP 阶段 artifacts 存在 pipeline_root；最终归档存独立 run prefix。拒绝也归档，不部署；
预处理/训练失败时下游停止，阶段日志和已完成 artifacts 由 Vertex 保留，最终完整归档不会伪造。

```bash
# 只编译：无付费任务、无云端写入
uv run --locked --project src/model-training/austin_los --group ci python \
  src/ml-workflow/austin_los/cli.py --pipeline --compile-only --output outputs/austin-ms5/pipeline.yaml

# 本地共享任务 runtime；任务代码仍在各自目录
# 构建后才能单独决定是否推送；此命令不推送。
docker build --platform linux/amd64 -f src/model-training/austin_los/Dockerfile.ms5 -t austin-ms5:local .

# 将来已有发布镜像和运行授权后提交（实际会产生 Vertex 费用）
uv run --locked --project src/model-training/austin_los --group ci python \
  src/ml-workflow/austin_los/cli.py --pipeline --project ac215-508611 \
  --service-account <EXISTING_SERVICE_ACCOUNT> --image <PUBLISHED_IMAGE@sha256:DIGEST> \
  --gcs-prefix gs://ac215-furcast/austin/ms5 --mode simulated
```

提交强制 image digest，不接受浮动 tag。当前没有发布镜像、提交付费 Vertex job 或修改线上服务。
原三步 v2 需显式 `--legacy-v2`；其覆盖式存储不等同于此 MS5 协议。

## 验证、失败处理和 GKE 交接

```bash
bash scripts/ci/austin-model.sh
```

验证覆盖：数据无变化/有变化、未知状态、历史动物隔离、固定批次跨日不变、源修订阻断、
consumed 不可重复、来源重叠、指标缺失/退化、模拟不可晋级、模型损坏、文件锁、
归档上传冲突/部分失败/恢复校验、五步 KFP 编译。真实数据当前只验证采集清洗及安全阻断，
不声称训练了真实新模型。实际本地/云端证据见 `docs/evidence/ms5/austin/`。

状态：blocked/rejected 退出 2；异常非零；simulated_completed 和无变化跳过退出 0。
模拟执行成功不代表 gate 通过。失败不会替换旧生产模型。上传失败可单独重试 storage publish；
真实评估中断后保留 consumed，等待下一批，避免重复看题。

GKE 仍须完成：固定 image/release digest，验证 expected previous release，更新现有 Deployment，
等待 rollout/readiness，核验 runtime 模型 hashes 和真实预测，失败恢复上一版本，成功后才写
独立 deployed 指针。本次只有可校验 release 和 deployment-plan，不将 approved 冒充 deployed。
成本只有实际本地/CI CPU、GCS对象与传输；不假定免费，也不从模拟样本推算真实训练成本。

## 本次执行结果（2026-12-08）

[最新验证记录](../../../docs/evidence/ms5/austin/task-workflow-verification.json) 与
[证据目录说明](../../../docs/evidence/ms5/austin/README.md) 区分了当前冻结月份方案和早期原型。
完整回归 561 passed、7 skipped、37 subtests；另补充验证了上传失败不推进状态。
430 warnings 主要来自既有 pandas/NumPy 弃用提示及模拟 Cox/本机 CPU 检查，并非零 warning。

已实际完成两个 GCS 归档上传、读回校验和全新目录恢复：真实快照约 128.6 MB、模拟完整版本约
2.95 MB（十进制字节，另加 manifest）。恢复后的模型通过 day 0/30/60 真实 predictor smoke。
模型训练和 200 次 bootstrap 使用虚构数据；区间包含 0，因此未通过晋级。相同输入再次执行跳过。
实际 raw snapshot 在真实模式下因独立月份尚未成熟而停止，未训练真实候选模型。

本地 amd64 镜像已构建，断网容器里五个独立任务全部执行完成：

```bash
# 先创建输出目录。脚本只生成虚构数据，不连接云端。
mkdir -p outputs/austin-ms5-container
docker run --rm --platform linux/amd64 --network none \
  -v "$PWD/outputs/austin-ms5-container:/work" \
  -v "$PWD/src/ml-workflow/austin_los/verify_tasks.sh:/verify_tasks.sh:ro" \
  -e TASK_REPO=/app --entrypoint sh austin-ms5:local \
  /verify_tasks.sh /work/demo-new
```

线上模型线索已重新只读核查：Cloud Run revision 仍为 `furcast-austin-los-00004-qeg`；
下载的 LightGBM 三个核心文件与历史部署记录 SHA256 一致。Cox 精确训练来源与进程内模型字节
尚未形成完整证据，因此没有把它自动标成可信 incumbent。GitHub/Vertex 的实际托管运行和 GKE
仍未执行，不能用本地成功代替这些验证。


## 2026-12-08: run a complete historical replay now

The real promotion date guard remains in place. A separate explicit purpose,
`--evaluation-purpose historical-replay`, allows past calendar months before
2026-10-12. This is real source data, not synthetic data. It never authorizes deployment,
never advances `approved.json`, never consumes a real promotion batch, and stores its
state in `real-historical-replay/`. Future observation cutoffs are still forbidden.
Historical final-test animals remain excluded from fitting; they may occur only in the
replay evaluation. This is a reused historical evaluation, not fresh independent evidence.

The source snapshot used below was downloaded on December 8 UTC, December 7 in Austin.
Do not override its as-of date to December 8 Austin time. With the default past-month
rule it selects August admissions, observed through November 30. Training admissions
are before April 3 (observed through April 3); validation admissions are April 3 through
July 31 (observed through August 1). The split date chooses membership; observation
cutoff determines which outcomes may form labels. Later outcomes are censored at each
split's cutoff. These dates are calculated backward from available source data.

Package the already downloaded historical release evidence (no cloud writes):

```bash
uv run --locked --project src/model-training/austin_los python -m los_cox_deploy.historical_reference \
  --audit-dir outputs/austin-ms5-baseline-audit-verified \
  --out outputs/austin-ms5-historical-reference
```

The packager checks the historical release commit's DVC pointers, artifact hashes and
published training-membership hashes. Cox's serving schema is reconstructed from its
existing preprocessor; model bytes are not changed or refitted. The package remains
`baseline_verified=false`, `runtime_bytes_attested=false`, and has incomplete provenance.
It is accepted only as a historical reference, with available membership still checked
for overlap. This does not claim that the running service's in-memory bytes were attested.

Run the entire workflow against that reference:

```bash
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 uv run --locked --project src/model-training/austin_los \
  python src/ml-workflow/austin_los/run_ms5.py \
  --mode real --evaluation-purpose historical-replay \
  --workdir outputs/austin-ms5-replay-verified \
  --raw-dir outputs/austin-ms5-final/real/runs/20261208T141600Z-eda9e0b9/raw \
  --incumbent outputs/austin-ms5-historical-reference/release.json
```

`--raw-dir` is an optional cached four-table snapshot. Omit it to collect current sources.
The audit directory and cached snapshot above are local evidence, not tracked project
files; a fresh checkout must collect sources and run `los_cox_deploy.audit_incumbent` to
obtain its own evidence. Packaging intentionally fails if historical bindings no longer
match. Do not mark a different deployment verified to get past the check.

Repeat the exact command to demonstrate unchanged-input skipping. Use the simulated
revision scenario documented above to demonstrate changed data without altering real
records. Manual GitHub Actions and KFP both expose `evaluation_purpose`; scheduled and
push-triggered runs default to `promotion`. CI state is separate for each purpose.

Each run contains `raw/`, `current/`, `combined/`, `candidate/`, `comparison-incumbent/`,
`metrics.json`, `uncertainty.json`, `gate.json`, `release.json`, `deployment-plan.json`,
`run.json`, and `code/`. The old and new models transform the same raw evaluation rows
with their own preprocessors. `historical_replay_completed` means execution completed,
not that the candidate passed or may deploy. Check `gate.json` for individual failures.

Optional `--gcs-prefix gs://ac215-furcast/austin/ms5` archives under
`real-historical-replay/runs/<run_id>/`; local-only is the default. Immutable archives
retain both model versions, their data and code. No production pointer changes.

### Demonstration boundary

Show complete training/evaluation, same-data skip, explicit changed-data simulation,
real historical old/new comparison, and gate rejection. Unit fixtures verify acceptance
logic separately; they are not proof that a real candidate improved. Current deployment
is dry-run only. Actual GitHub-triggered execution and GKE deployment/health/rollback
still require their own execution evidence. A blocked real promotion or a successful
historical replay alone does not satisfy the entire deployment requirement.


### GitHub push demonstration

Austin code pushes to `adoption_prediction` automatically run the isolated simulated
workflow without GCS authentication or a production incumbent. This executes actual
preprocessing and training on fictional inputs and cannot deploy. `main` pushes and
scheduled runs retain the real-promotion default. Manual runs choose their mode and
purpose. This branch trigger permits verifying a new workflow before merging it into
`main`; it does not claim real-source retraining or deployment occurred on GitHub.
