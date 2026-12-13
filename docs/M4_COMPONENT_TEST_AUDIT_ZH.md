# M4 组件测试审计、复现与缺口

审计日期：2026-12-01。对象：adoption_prediction 合并 ms4-test `8fcb46d` 和 ms4-workspace-onboarding `e38cb6a` 后的代码。两个 merge commit 分别为 `18ac2b5`、`d1a568f`；保留原始历史，不是复制文件。用户提到的 bread 在项目中对应 **Breed identification**。

本文件按实际测试行为分类：**U**=单元逻辑，**I**=多个模块/框架的集成，**S**=启动服务后通过外部 HTTP/浏览器验证。一个文件可能同时有 U/I；使用 pytest 不自动意味着 unit，使用 unittest 也能写 system。Mock/fixture 表示外部依赖被替换，不等于没有测试价值；必须明确它不能证明的部分。

## 1. 代码位置总图

| 层 | Austin | Breed | Pawpularity |
| --- | --- | --- | --- |
| 数据采集 | [data-collector](../src/data-collector)：`fetch_public.py`、`cli.py` | Oxford 图片和 split manifest 的准备入口在 [data-processor/breed_identification](../src/data-processor/breed_identification)，外部 collection 评估在 [ml-workflow/breed_identification](../src/ml-workflow/breed_identification) | Kaggle 原始输入由使用者按授权准备，消费入口在 [data-processor/pawpularity](../src/data-processor/pawpularity)；不是 Austin collector 下载 |
| 预处理 | [data-processor/austin_los](../src/data-processor/austin_los)：时间配对、标签、泄漏保护、矩阵/契约导出 | `audit_data.py`、`dataset.py`：manifest、图像 transform、split 检查 | `prepare_pawpularity.py`、输入/输出验证：归一图片、重复组、划分和标签 |
| 训练 | [model-training/austin_los](../src/model-training/austin_los)：`models/`、`landmark.py`、`evaluate.py`、`scripts/train.py` | [model-training/breed_identification](../src/model-training/breed_identification)：模型、训练、评估、预测 | [model-training/pawpularity](../src/model-training/pawpularity)：`pawpularity_baseline.py` |
| 部署/预测 | [model-deploy/austin_los](../src/model-deploy/austin_los)、[deploy/cloud-run/austin](../src/deploy/cloud-run/austin) | [model-deploy/breed_identification](../src/model-deploy/breed_identification)：`api.py`、`predict.py` | [model-deploy/pawpularity](../src/model-deploy/pawpularity)：`predict.py` |
| 工作流 | [ml-workflow/austin_los](../src/ml-workflow/austin_los)：采集→预处理→提交训练、KFP 编译 | [ml-workflow/breed_identification](../src/ml-workflow/breed_identification)：pipeline、外部数据评估 | 组件由 Compose/脚本组织；不能把 Austin DAG 测试算作 Pawpularity 工作流测试 |

应用层：

- [React](../src/frontend-app/my-app)：页面、请求 client、状态、MSW；Node 24。
- [Firebase BFF](../src/firebase-bff)：工作区、鉴权、邀请、intake、照片、LLM 文案、模型结果组装。
- [module-api](../src/module-api)：历史本地模型 adapter API，仍运行兼容测试。
- [distributed-inference](../src/distributed-inference)：gateway、worker、schema、模型 artifact 装载。
- [infrastructure](../infrastructure) 与 [ops/monitoring](../ops/monitoring)：拓扑、Firebase 规则、监控配置。

## 2. 各组件实际测试了什么

### 2.1 Data collect 和发布

源码：[fetch_public.py](../src/data-collector/fetch_public.py)、[cli.py](../src/data-collector/cli.py)、[common/austin_artifacts.py](../src/common/austin_artifacts.py)。

测试主要不在 collector 目录，而在 [test_workflow.py](../src/ml-workflow/austin_los/tests/test_workflow.py)：

| 测试 | 层级 | 实际断言 |
| --- | --- | --- |
| `test_collector_detects_changing_api` | U/I，HTTP 响应 fake | 下载前后 count/metadata 改变必须失败，不能宣布快照完整 |
| `test_collector_failure_never_replaces_previous_zip` | I，publisher mock | 采集失败不会调用发布，保留旧产物 |
| zip/hash 一组 | U/I，本地文件 | ZIP traversal 被拒绝、test 文件不意外解包、原始 hash 不匹配阻止后续处理 |
| `test_three_stage_dag_calls_entrypoint_and_passes_outputs` | I，真实本地 KFP 编译 | DAG 顺序、container command 和输出 URI 参数正确；不提交 Vertex job |

本次这些测试随扩展 `austin-model` job 自动运行。原先九组模型回归没有覆盖它们。KFP 编译依赖现在放入 Austin 独立 `ci` group，固定 `kfp==2.18.0`。

另有 [scripts/test_publish_data.py](../scripts/test_publish_data.py)、[test_publish_processed.py](../src/model-training/austin_los/scripts/test_publish_processed.py)、[test_publish_storage.py](../src/model-training/austin_los/scripts/test_publish_storage.py)。它们检查隔离缓存、DVC roundtrip、禁止覆盖、GCS create-only/hash、敏感错误不泄露，使用 stub/fake，不是真实上传。这三份位于标准 tests 目录之外，**本次自动 CI 未接入**；见后文手动命令。

缺口：真实公共 API 的 timeout/retry/rate limit/格式变更端到端验证；真实 GCS/DVC 权限和往返验证；Breed/Pawpularity 下载来源与快照完整性不能由 Austin collector 测试代替。

### 2.2 Austin preprocessing

目录：[data-processor/austin_los/tests](../src/data-processor/austin_los/tests)。本次全部纳入 `austin-model`。

| 测试文件组 | 层级 | 重点 |
| --- | --- | --- |
| `test_guards.py`、`test_pipeline_paths.py` | U/I | 重复入所、非领养退出、未知/未来 outcome、DST、禁止泄漏字段、空 clone 不伪报成功 |
| `test_contract_legacy.py`、`test_contract_plan.py` | U/I | legacy 配对/删失边界、训练时间和样本来源、保留冻结验证集、只在 train fit |
| `test_legacy_schema_mapping.py`、`test_merged_competing.py` | U/I | 字段顺序/单位、跨源身份审查、重复与时间冲突、仅安全 legacy 样本进入训练 |
| `test_clean_competing_export.py`、`test_clean_export_cli.py` | I/CLI | 预检失败不能写成功收据、无覆盖、禁止部分输出、可重复导出 |
| `test_contract_release.py`、`test_read_legacy_schema.py`、`test_merged_verification.py` | I | 文件清单/hash、语义篡改、symlink、发布回滚和只读验证 |
| `test_dual_dataset.py` | I | combined 只增加 legacy train，current evaluation 不变 |

其中依赖真实已导出数据的测试会在干净 CI 中显式 skip；skip 原因保留在日志/JUnit，不能写成真实数据验证通过。

### 2.3 Austin training、deploy、workflow

| 测试位置 | 层级和内容 |
| --- | --- |
| [training/tests](../src/model-training/austin_los/tests)：`test_eval_metrics.py`、`test_landmark*.py` | U：风险集、删失/IPCW、边界、校准、概率和评价公式；部分包含小型真实 LightGBM 拟合 |
| 同目录 `test_recalibrated_cox.py`、`test_temporal_cohorts.py` | U/I：Breslow、系数/offset、时间窗口、未来事件重新删失、模型序列化 |
| 同目录 `test_preprocessor_contract.py`、`test_aligned_tables.py`、`test_artifacts.py` | U/I：列顺序、ID/行顺序、矩阵一致性、hash、防错误模型/预处理器配对 |
| 同目录 `test_train_smoke.py`、`test_models.py`、`test_legacy_filter.py` | U/I/CLI：合成数据上小型训练、保存/加载、只读训练/验证、禁止默认打开 test、不同模型输出键一致 |
| 同目录 `test_cox_final_eval.py`、`test_final_test_contract.py`、`test_recent_cox_selection.py` | U/I：最终评估授权/hash/唯一 claim、候选选择 guard；fixture 测试不是重复执行真实冻结测试集评估 |
| 同目录 `test_tracking_tags.py`、`test_submit_vertex_job.py` | U/I：标签和提交参数；云调用被替换 |
| [deploy/tests/test_product_outputs.py](../src/model-deploy/austin_los/tests/test_product_outputs.py) | U：条件概率、median、超出预测窗使用 lower bound、null 和风险集 |
| [deploy/tests/test_predict_sample.py](../src/model-deploy/austin_los/tests/test_predict_sample.py) | U/I/CLI：输入 schema、批量 ID、预测业务输出、样例 CSV |
| [workflow/tests](../src/ml-workflow/austin_los/tests) | I/CLI：DAG、产物、源代码打包、processor 失败不发布、训练数据集选择；涉及 collector 的检查见 2.1 |
| [cloud-run/austin](../src/deploy/cloud-run/austin)：`test_cloud_run.py`、`test_endpoint_unit.py`、`test_endpoint_integration.py` | U/I/S：加载边界、错误隐藏、HTTP 请求、拆分输出、窗口边界；属于 backend job |

本次将原来只跑九个文件扩展为上述 data-processor/training/deploy/workflow **四个 tests 目录**，保留 source 中显式的真实数据 skip。Cloud Run 三个测试文件仍由 backend runner 执行，不重复计数。

缺口：真实权重+真实预处理器的完整 worker 预测、正式数据的训练结果复现和指标门槛、真实 Vertex/Cloud Run 发布和回滚。不要为 CI 重复运行一次性 final_austin_test 实验；CI 验证的是 guard。

### 2.4 Breed：数据、模型、API

测试位置集中在 [model-training/breed_identification/tests](../src/model-training/breed_identification/tests)，但通过共享 namespace 覆盖多个组件。

| 文件 | 层级 | 内容 |
| --- | --- | --- |
| `test_breed_core.py` | U/I | manifest/class mapping、跨 split duplicate、缺类别、非法 label、路径逃逸、不同 manifest 被拒绝、300×300 transform、EXIF 旋转、置信度/uncertainty 契约 |
| `test_external.py` | U/I，本地文件 | 冻结外部 collection 的照片 hash、manifest hash、内部重复 |
| `test_api.py` | I，TestClient + FakePredictor | 图片上传、health、400/413/415、伪装图片类型、返回品种和不确定性信息 |

此前 CI 只有 worker/通用 API fixture 与镜像 import，并没有直接执行这 14 项测试。本次新增 `breed-model` job，使用已有 [CPU Dockerfile](../containers/e2e/breed.Dockerfile)，容器中 `--network none` 执行；不加载正式权重、不训练。

另有 [smoke_test.py](../src/model-training/breed_identification/smoke_test.py)，要求真实 manifest/image-root，检查 37 类、DataLoader/模型形状，不代表正式 checkpoint 推理验收，未接入普通 CI。

缺口：短训练→checkpoint→reload 的数值一致性回归、正式权重 smoke、真实 Oxford 图像数据审计、外部照片泛化指标与 OOD 行为。现有 fake 模型测试不能证明这些。

### 2.5 Pawpularity：preprocessing、training、deploy

| 位置 | 层级 | 内容和 CI |
| --- | --- | --- |
| [test_pawpularity_inputs.py](../src/data-processor/pawpularity/test_pawpularity_inputs.py) | U/I/CLI | 输入丢失/hash 改变、ZIP traversal/重复/symlink、错误包不产生输出、优化 Python 不能跳过验证 |
| [test_pawpularity_guards.py](../src/data-processor/pawpularity/test_pawpularity_guards.py) | U/I | 传递重复组隔离、跨源重复候选隔离、空输入失败、标签/ID、标签不进入特征 |
| [test_data_guards.py](../src/model-training/pawpularity/test_data_guards.py) | U | 不要求 test labels、拒绝跨 split 重复、错误 split ID、非法 score |
| [module-api/tests/test_integration.py](../src/module-api/tests/test_integration.py) | I | 上传→adapter→fixture subprocess，返回 score、清理临时文件 |
| [distributed-inference/tests](../src/distributed-inference/tests) | U/I/S | gateway/worker 传参、schema、HTTP 错误；模型为替身 |
| [runtime-import.sh](../scripts/ci/runtime-import.sh) | 构建/import smoke | PhotoPredictor 可导入和 non-root UID；不是加载权重的 system test |

前两份共 8 项、训练 guard 4 项由 `training` matrix 在各自 Docker 镜像运行。训练 Dockerfile 构建可能下载 ImageNet 初始权重，测试执行阶段禁网。

缺口：PhotoPredictor 正式 encoder/head 的加载与 hash 错误、EXIF/图片预处理 parity、raw/display score clipping 数值边界、训练导出→部署 reload 一致性、正式数据评估。通用上传 fixture 不能代替这些模型专属测试。

### 2.6 API、BFF 与 LLM 辅助文案

| 位置 | 层级 | 内容 |
| --- | --- | --- |
| [module-api/tests/test_unit.py](../src/module-api/tests/test_unit.py) | U | CLI 参数、错误映射、图片校验、无效输出 |
| 同目录 `test_integration.py` | I | FastAPI TestClient + 真实 fixture 子进程；含三个历史 adapter |
| 同目录 `test_system.py`、`http_fixture.py` | S | 自动启动 Uvicorn、真实 TCP 请求、清理进程和 HTTP 日志 |
| [distributed test_unit.py](../src/distributed-inference/tests/test_unit.py) | U/I | artifact 完整性、启动只加载一次、health/ready 区别、上游错误和输出 schema |
| 同目录 `test_network.py` | S，fixture workers | 多进程真实 TCP、worker 不可用/恢复、deadline 和 readiness |
| [BFF test_api.py](../src/firebase-bff/tests/test_api.py) | I，MemoryStore/fake model | 鉴权、照片存取、publish、cover 删除、shelter、工作区隔离、邀请共享草稿、过期编辑冲突、token verification 边界 |
| [test_llm_text.py](../src/firebase-bff/tests/test_llm_text.py) | U/I，模型响应 fake | 仅允许已确认公开事实、去标识、格式/schema、拒绝捏造事实、概率显示一致、lower bound 不是精确 median、超时回退 |
| [test_llm_routes.py](../src/firebase-bff/tests/test_llm_routes.py) | I | draft/explanation 鉴权和 workspace provenance、人工修改保留、过期预测不能解释、不触发新模型推理 |

BFF 当前共 22 项，由 backend runner 自动 discover，无需为每个新增 test 手动登记。coverage source 已包含 BFF。真实 Firebase token 服务、Firestore transaction 竞争、GCS 签名权限、LLM 服务质量/延迟/费用仍需独立验收。

### 2.7 Frontend 与全应用 system

| 位置 | 层级 | 内容 |
| --- | --- | --- |
| [tests/unit/chicago-date.test.mjs](../src/frontend-app/my-app/tests/unit/chicago-date.test.mjs) | U | Chicago 日期、DST、非法日期 |
| [tests/unit/api-client.test.mjs](../src/frontend-app/my-app/tests/unit/api-client.test.mjs) | U，fetch stub | query、授权上传、multipart 字段、错误映射 |
| [tests/intake-description.test.mjs](../src/frontend-app/my-app/tests/intake-description.test.mjs) | U | 文案只使用公开事实；迟到 AI 响应不能覆盖新人工编辑；来源/快照保持 |
| [tests/estimate-explanation.test.mjs](../src/frontend-app/my-app/tests/estimate-explanation.test.mjs) | U | 百分比、median、lower bound、过期/部分预测和 explanation 校验 |
| [test_mock_browser.py](../src/frontend-app/my-app/tests/browser/test_mock_browser.py) | 浏览器 UI 集成，MSW | 登录后详情 deep link、monitoring 筛选、错误恢复、上传后的 photo/breed 显示 |
| [test_live_browser.py](../src/frontend-app/my-app/tests/browser/test_live_browser.py) + [Compose runner](../tests/ms4/run_compose_test.sh) | S | 浏览器→nginx→生产 BFF→gateway→fixture workers；员工登录、上传、发布、重开详情、读取照片、Austin 显示、解释模板 |

最新 `npm test` glob 同时包含 `tests/*.test.mjs` 和 `tests/unit/*.test.mjs`：18 项 unit；MSW browser 4 项；Compose 当前 1 项。**上游已移除旧 Austin 超时 browser case**，不能沿用旧报告“2 项通过”。通用 gateway 超时测试和 LLM timeout fallback 仍在，但不能代替该完整 UI 场景。

缺口：注册→创建 workspace→邀请→第二成员接受邀请的浏览器全流程；跨 workspace 越权的端到端验证；真实 LLM 正常返回的浏览器测试；重新补充 Austin 超时 UI 回归；无障碍/键盘操作及并发编辑浏览器场景。

### 2.8 Infrastructure、monitoring、CI 自身

- [infrastructure/gcp/tests/test_topology.py](../infrastructure/gcp/tests/test_topology.py)：I，Pulumi mock provider 检查 VM 拓扑，不创建 GCP 资源。
- [ops/monitoring/test_configure.py](../ops/monitoring/test_configure.py)：8 项 U/I，dry-run 不认证/不访问服务、channel 可用性、重复资源和 drift、幂等配置、名称冲突。
- `docker compose config -q`：配置解析检查，不证明容器实际启动。
- [scripts/ci/tests/test_policy.py](../scripts/ci/tests/test_policy.py)：14 项 U，影响范围、PR merge-base、未知路径全量、Gate 对失败/取消/意外 skip 的处理。
- `.pre-commit-config.yaml`：静态质量检查，不计作业务测试。

缺口：真实基础设施部署、负载/容量、真实告警触发、分支保护的失败 PR 验证，以及 Firebase rules emulator 专项测试。

## 3. 本地从零运行的步骤

所有命令在仓库根目录。准备 Python 3.12、uv、Node 24、Docker Desktop/Compose、Bash。Linux 安装 Chromium 可使用 `--with-deps`。macOS LightGBM 需要 libomp；若缺失，使用 Linux 环境验证，不要删除断言。

```bash
# Python 与浏览器
uv sync --locked --project src/module-api --python 3.12 --group browser
uv sync --locked --project src/firebase-bff --python 3.12
uv sync --locked --project src/model-training/austin_los --python 3.12 --group ci
uv run --locked --project src/module-api --group browser playwright install chromium

# 前端与 hook（每次新 clone 都要安装 hook）
npm ci --prefix src/frontend-app/my-app
uv tool install pre-commit==4.3.0
pre-commit install --install-hooks
pre-commit run --all-files

# 分层执行
PYTHONPATH=scripts/ci python3 -m unittest discover -s scripts/ci/tests -v
bash scripts/run_ms4_backend_tests.sh
bash scripts/ci/frontend.sh
bash scripts/ci/austin-model.sh
bash scripts/ci/breed-model.sh
bash scripts/ci/training.sh preprocessing
bash scripts/ci/training.sh photo-training
PATH="$PWD/src/module-api/.venv/bin:$PATH" bash tests/ms4/run_compose_test.sh
```

单文件定位失败示例：

```bash
uv run --project src/module-api python -m pytest src/module-api/tests/test_integration.py -v
PYTHONPATH=src/firebase-bff src/firebase-bff/.venv/bin/python -m unittest discover -s src/firebase-bff/tests -p test_llm_routes.py -v
uv run --project src/model-training/austin_los --group ci python -m pytest -c src/model-training/austin_los/pyproject.toml src/ml-workflow/austin_los/tests/test_workflow.py -v
```

尚未接入自动 CI 的 publisher 测试可手动运行（这些文件本身用 stub/fake，不会发布）：

```bash
python3 -m unittest discover -s scripts -p test_publish_data.py -v
PYTHONPATH=src/model-training/austin_los/scripts uv run --project src/model-training/austin_los python -m pytest src/model-training/austin_los/scripts/test_publish_processed.py src/model-training/austin_los/scripts/test_publish_storage.py -v
```

不要把文件名含 test 的正式评估命令 `final_austin_test.py`、历史 `evaluate_test.py` 当成普通 pytest suite 执行。真实模型/云验收按 [frontend_testing.md](ms4/frontend_testing.md) 与相应模型 README 准备，使用专用测试 workspace；该流程会创建业务数据。

## 4. Pre-commit 的实际配置与边界

配置：[.pre-commit-config.yaml](../.pre-commit-config.yaml)。本工作区已安装 `.git/hooks/pre-commit`；Git 不会把这个本地 hook 文件发给其他成员，因此其他成员仍需执行上面的 install。

| Hook | 范围 | 行为 |
| --- | --- | --- |
| check-merge-conflict | tracked 文本文件 | 防止残留冲突标记 |
| check-yaml | workflow、Compose、hook 配置 | YAML 解析 |
| check-json | 前端 package/lock 和指定 mock JSON | JSON 解析 |
| trailing-whitespace / end-of-file-fixer | CI 脚本和 hook 配置 | 修复尾随空白/文件结尾，修复后需要重新 git add |
| Ruff check 0.14.10 | module-api、distributed、BFF、Firebase infrastructure、monitoring、CI Python | 与后端 CI 相同 E4/E7/E9/F 规则，发现未定义变量等 |
| Ruff format --check | **仅 scripts/ci 下 Python** | 检查格式，不自动改业务代码；修复命令见下 |
| ESLint | 前端相关文件变化时 | 执行项目 npm lint；需要先 npm ci |
| Shell syntax | CI 和 ms4 runner 的 shell | 对每个文件执行 bash -n，不执行脚本 |

```bash
# 格式不通过时修复明确范围，审查 diff 后重新暂存
uv run --project src/module-api ruff format --config src/module-api/pyproject.toml scripts/ci
# 正常工作流
git add <修改的文件>
git commit -m "说明变更"  # 自动跑匹配的 hook；失败则不创建 commit
```

pre-commit 不运行 Docker、完整训练或云调用。formatter 目前不是全仓库门槛，前端也没有新增 Prettier；拓展格式化范围应分模块安排，避免把大规模排版改动混入功能 merge。

CI 的 `policy` job 安装同一 pre-commit 版本并运行 `--all-files`，然后执行选择器/Gate 单测。即使某人没有安装本地 hook，远程仍会检查。

## 5. CI 配置、报告与交付判断

入口：[m4-ci.yml](../.github/workflows/m4-ci.yml)；选择器：[impact.py](../scripts/ci/impact.py)；门禁：[gate.py](../scripts/ci/gate.py)。

日常按影响范围，main/milestone4 push 或目标为其的 PR 强制全量。手动运行/merge queue/无法计算 diff 也全量。最终 Gate 要求选中的 job 成功，允许计划内 skip，不允许选中任务意外跳过。

| Job | 现在覆盖 |
| --- | --- |
| policy | hooks 全量 + 14 策略测试，每次运行 |
| backend | distributed、module-api、Austin HTTP、BFF + coverage；监控配置测试 |
| frontend | ESLint、18 Node tests、4 MSW browser、生产镜像 |
| application | 最新上游 1 项 Compose system 测试 |
| austin-model | collector 间接测试 + data-processor/training/deploy/workflow 四目录；带 ci group 的 KFP 编译 |
| breed-model（新增） | Breed 14 项，CPU 容器、无网络、无正式权重 |
| images | gateway、Breed、Pawpularity、Austin runtime build/import/non-root |
| training | Pawpularity preprocessing 8、training guard 4 |
| infrastructure | Pulumi mock + Compose config |

collector/common 变更会触发 Austin 扩展 suite；Breed 各组件和测试镜像配置会触发 breed-model；共享未知路径依旧保守全量。PetFinder 不再是独立 CI 训练/镜像目标，但源分支仍有其历史 adapter/fixture/拓扑，不能假装已从运行架构完全移除。

报告：`reports/ci/backend`、`frontend`、`austin-model`、`breed-model`、`application`、`training-*`；Compose 截图/log 保留上游 `build/ms4-browser/`。后端总行 coverage 门槛仍 50%，不等同各模块覆盖率或模型准确率。新增数据/Breed suite 的通过数不计入后端 coverage 分母。

## 6. 按优先级补齐缺口

| 优先级 | 缺口 | 负责人/需要的输入 |
| --- | --- | --- |
| P0 | 真实模型 bundle load + 最小预测、hash/schema、CPU 时延 | 三模型负责人提供版本化小样例和权重恢复方式 |
| P0 | 真实 Firebase/GCS/LLM 权限和降级验收 | BFF/云负责人提供测试 workspace、最小权限配置 |
| P1 | 注册/邀请/多成员/跨 workspace 浏览器 E2E | FE + BFF，固定场景和数据清理协议 |
| P1 | 恢复完整 Austin 超时 UI regression | FE + gateway/BFF，确认当前降级产品行为 |
| P1 | Pawpularity 模型数值与训练→部署 parity | 模型负责人，最小可加载模型 fixture |
| P1 | publisher tests 纳入常规 job，真实数据审计另设验收入口 | 数据负责人 + CI，明确 no-cloud 和 with-data 分层 |
| P1 | required M4 CI Gate 的分支保护 | 仓库管理员，验证失败 PR 无法合并 |
| P2 | 实际负载/恢复/告警、可访问性、格式化范围扩大 | 服务运维 + FE + 各模块维护者 |

本审计未把云 fixture、import smoke 或 skipped 的真实数据检查描述为真实环境通过。来源分支中的历史截图和 CI evidence 保留原 SHA，它们不能自动代表本次新提交；查看本次 Actions run 对应 SHA 才是当前证据。

## 7. 本次本地验证记录

- 前端：ESLint/build、18 Node 单测、4 MSW browser 通过。
- 后端：distributed 11、module-api 18、Austin HTTP 17、BFF 22，共 68 项通过；总行覆盖率 76%。
- 应用：最新 Compose system 1 项通过，含模板解释按钮验证。
- Breed：CPU 无网络容器中 14 项通过。
- Austin 扩展：Linux 容器中 532 项通过、37 subtests 通过、7 项因无真实 DVC 数据明确 skipped；不是 539 项真实数据验证通过。
- pre-commit 全量检查、14 项 CI policy tests、actionlint 均通过。远程结果以对应 Actions run 的 SHA 为准。
