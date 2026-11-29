# M4 CI：实现、操作与代码解释

## 1. 提交来源与范围

本次采用真实 Git merge，保留作者及原始 commit，并非复制分支文件：

- 来源 `ms4-test`：`bd29285257bbbda88db12a489b458f8c7a158f35`。
- 来源 `ms4-FE`：`11fb15556bd00115d185d92077ece992d1047461`；它已经是 ms4-test 的祖先。
- 合并提交：`91359157ac7aa7b0db30ac82b76b54ef16af71dc`；两个 parent 分别为原工作分支 `2141375` 和 `bd29285`。
- 合并使用 `-X theirs`，冲突优先来源分支；合并提交的文件树与 ms4-test 一致。随后 CI 调整独立提交，不改写来源历史。

可以自己核验（返回码 0 表示已包含）：

```bash
git show -s --format='%H%n%P%n%s' 9135915
git merge-base --is-ancestor bd29285 HEAD
git merge-base --is-ancestor 11fb155 HEAD
git log --graph --oneline --all -25
```

当前产品范围：React、共享 API、分布式推理、Breed、Pawpularity、Austin。PetFinder Adoption Prediction 不再作为独立构建、训练及交付目标；历史实现和共享适配器兼容测试没有删除。Austin 的 adoption probability 是 Austin 输出，不等于停用的 PetFinder 模块。

## 2. 每次 push 都要全跑吗？

日常按影响范围；最终合并做全量。这里的“影响”包含下游依赖，不只是文件在哪个目录。

入口 `.github/workflows/m4-ci.yml` 每次 push / PR 都运行选择器、策略测试和最终 Gate，不在 workflow 顶层用 paths 跳过整条流水线。

| 事件或文件变化 | 运行范围 |
| --- | --- |
| 普通分支 React 文件 | React lint、7 项单测、4 项 MSW 浏览器测试、生产镜像构建 |
| module-api 代码 | 后端完整测试及四个运行镜像 |
| module-api pyproject / uv.lock | 上述检查 + 前端，因为 Playwright 共用这个 Python 环境 |
| Austin 数据处理、训练、部署、工作流 | 后端、六组 Austin 模型回归、Austin 镜像 |
| Breed 文件 | 后端、Breed 镜像 |
| Pawpularity 文件 | 后端、Pawpularity 镜像、预处理和训练组件测试 |
| infrastructure | 离线 Pulumi 测试、shell 语法、Compose 配置 |
| docs/ms4、前端契约文档 | 前端及后端 |
| 普通 docs、README | 策略测试和 Gate；其他计划内跳过 |
| CI、共享配置、未知路径 | 保守全量 |
| main / milestone4 的 push，目标是它们的 PR | 全量 |
| 手动运行、merge queue、新分支无 before SHA、无法计算 diff | 全量 |

“全量”指当前已接入的自动化套件，不代表真实 BFF + 模型端到端验收已完成，也不执行完整训练、发布镜像或部署云资源。新分支第一次 push 全量是有意的保守行为。

`impact.py` 的核心示例：

```python
elif path.startswith("src/frontend-app/my-app/"):
    selected.add("frontend")
```

例如修改 `App.tsx`，不需要重新构建 Austin。但修改共享 module-api 依赖会影响所有复制该环境的运行镜像，所以必须扩大范围。多个路径取并集。PR 使用 merge-base 比较；禁用 rename 合并，使移动文件的旧、新目录都参与判断。

本地查看选择结果：

```bash
python3 scripts/ci/impact.py --files src/frontend-app/my-app/src/App.tsx
python3 scripts/ci/impact.py --files src/model-training/austin_los/model.py
python3 scripts/ci/impact.py --full
PYTHONPATH=scripts/ci python3 -m unittest discover -s scripts/ci/tests -v
```

结果保存在 `reports/ci/plan.json`。真正执行由 workflow 的 `needs.changes.outputs.frontend == 'true'` 等条件决定。修改最终分支名称时同步修改 `FINAL_BRANCHES`、workflow concurrency 和分支保护。

## 3. 测试证明什么

| 套件 | 真实执行的内容 | 不证明的内容 |
| --- | --- | --- |
| React unit | 日期边界、请求参数、multipart、错误映射 | 浏览器渲染及服务在线 |
| React mock browser | Chromium 中真实页面、导航、上传、结果和重试；MSW 返回确定响应 | BFF、真实模型预测 |
| module-api | 单元、TestClient、额外真实 HTTP system 测试 | 正式模型质量 |
| distributed | 真实 TCP gateway、fixture workers、超时、恢复、readiness | 已恢复正式模型权重 |
| Austin HTTP | 契约、输入验证、条件概率、剩余停留天数、错误处理 | 线上数据质量 |
| Austin 六组回归 | 合成数据的 IPCW、校准、预处理契约、Cox、时间 cohort；包括小型真实拟合 | 全量训练和最终泛化指标 |
| 运行镜像 smoke | 四个镜像构建、非 root UID 65532、关键依赖导入 | 带权重启动后真实预测 |
| Pulumi | mock provider 下的拓扑断言 | GCP 已部署成功 |

不要把 fixture 替换为真实模型当作唯一测试：fixture 负责稳定的控制流断言；真实模型 smoke 另行负责权重兼容、预测 schema 和输出边界。

## 4. 模块构建／启动／测试命令

以下从仓库根目录执行；Python 使用 3.12，Node 使用前端 `.nvmrc` 的 22。

| 模块 | 构建/准备 | 启动 | 自动测试 |
| --- | --- | --- | --- |
| React | `npm ci --prefix src/frontend-app/my-app`；`npm run build --prefix src/frontend-app/my-app` | `npm run dev --prefix src/frontend-app/my-app` | `bash scripts/ci/frontend.sh`（需要 browser 依赖） |
| module-api | `uv sync --locked --project src/module-api --python 3.12` | `uv run --project src/module-api uvicorn app:app --app-dir src/module-api --port 8080`；真实 backend 还需对应配置 | `bash scripts/ci/module-api.sh` 快测；统一覆盖率用 backend runner |
| 分布式 gateway / workers | `docker build --platform linux/amd64 --target gateway -f src/distributed-inference/Dockerfile -t furcast-ci:gateway .`；其他 target 为 breed、pawpularity、austin | `docker compose -f compose.inference.yaml up --build`，需先准备挂载权重和环境配置 | `bash scripts/run_ms4_backend_tests.sh`；`bash scripts/ci/runtime-import.sh gateway` |
| Austin 模型 | `uv sync --locked --project src/model-training/austin_los --python 3.12` | 通过上述 Austin worker，正式权重另行准备 | `bash scripts/ci/austin-model.sh` |
| Pawpularity preprocessing | 使用 `src/data-processor/pawpularity/Dockerfile` | 批处理任务，无长期 HTTP 服务；按该模块说明提供数据参数 | `bash scripts/ci/training.sh preprocessing` |
| Pawpularity training | 使用 `src/model-training/pawpularity/Dockerfile` | 批处理任务；CI 不跑完整训练 | `bash scripts/ci/training.sh photo-training` |
| infrastructure | `uv sync --locked --project infrastructure/gcp --python 3.12` | CI 不运行 pulumi up | `infrastructure/gcp/.venv/bin/python -m unittest discover -s infrastructure/gcp/tests -v` |
| BFF | 尚未提供实现 | Compose 只有占位，当前不能一条命令启动完整真实应用 | 保留 `test_live_browser.py`；手动 workflow 的 preflight 明确失败 |

前端完整本地验证：

```bash
uv sync --locked --project src/module-api --python 3.12 --group browser
uv run --locked --project src/module-api --group browser playwright install chromium
npm ci --prefix src/frontend-app/my-app
bash scripts/ci/frontend.sh
```

后端完整本地验证：

```bash
uv sync --locked --project src/module-api --python 3.12
uv sync --locked --project src/model-training/austin_los --python 3.12
bash scripts/run_ms4_backend_tests.sh
bash scripts/ci/austin-model.sh
```

macOS 的 LightGBM 需要系统 `libomp`；本次本机六组模型测试 68 通过、4 因缺失库失败，同一套件在 Linux Austin 镜像 72 通过。不要删掉失败测试或放宽断言来规避系统依赖。

训练组件的测试容器使用 `--network none`；镜像构建仍需要下载锁定依赖，Pawpularity 训练 Dockerfile 还会下载 ImageNet 初始权重。因此“离线测试”不是“构建也无需网络”。

## 5. coverage、失败日志与 Gate

后端沿用 `src/distributed-inference/coverage.ini`：统计 gateway/serving、module-api、Austin HTTP 和推理代码，排除 tests，合并子进程数据；总行覆盖率最低 50%。这不是每个服务都达到 50%，新增 BFF 后必须显式纳入 source 和 runner。依赖环境统一固定 `coverage==7.10.6`，避免跨环境数据格式差异。

runner 用 `coverage run` 包装不同测试进程；module-api 使用 pytest，保证 pytest 风格 system tests 也被收集。`coverage combine` 后生成 XML、HTML、文本。每一步失败都会累计返回非零，即使继续生成报告，也不会把测试失败吞掉。

报告统一位于 `reports/ci/`（不提交）：

- `backend/`：三个 suite 日志、JUnit、coverage.xml、html、network 子进程日志。
- `frontend/`：lint、unit、build、preview、browser、截图和 trace。
- `austin-model/`：JUnit、测试输出。
- `training-*/`：构建日志与容器测试日志。
- `images/`：导入检查；Buildx 构建完整输出在 Actions step 日志。
- `live/`：真实应用测试、Compose 日志和截图（待 BFF）。

shell 使用 `set -euo pipefail`：`pytest | tee log` 中 pytest 失败不会被 tee 的成功掩盖。上传步骤用 `if: always()`，测试失败后仍收集已经生成的文件。

`gate.py` 的核心是：

```python
required = name in {"changes", "policy"} or expected.get(name, False)
allowed = {"success"} if required else {"success", "skipped"}
```

例如只改 React，backend 是计划内 skipped，可通过；如果计划要求 backend，结果却 skipped、cancelled、failure 或缺失，Gate 必须失败。plan 缺字段也失败。这样分支保护只需要求稳定名称 `M4 CI Gate`，无需把会合法跳过的每个 job 都设置成 required。

## 6. GitHub 操作与尚未完成的验收

1. 审查本地 merge 和 CI 两类 commit，push 当前工作分支后查看 Actions → M4 CI。本文不代表已经 push 或已经获得远程绿灯。
2. 打开 `Select affected checks` 查看选择计划；失败先找对应 job 的首个错误，再下载 artifacts。
3. 对 `milestone4` / `main` 提 PR 会强制全量。不要只看普通分支的局部绿灯作为最终证据。
4. 管理员在目标分支 ruleset 中要求 PR、最新代码检查通过，并将 `M4 CI Gate` 设为 required。工作流首次运行后更容易选择对应 check 名称。
5. 手动全量用 Actions → M4 CI → Run workflow（该入口通常需 workflow 已在默认分支可见）；尚未出现在默认分支时可通过目标最终分支的 PR 触发。
6. `ms2-containers.yml` 和 `distributed-inference.yml` 改为手动调用统一全量流水线，避免重复自动执行及过期检查。
7. 真实验收入口 `ms4-frontend-tests.yml` 保留：当前明确报错 BFF 缺失。BFF 完成后先补 Compose/proxy、权重和 seed，再验证原有 live suite，并将真实验收接入最终分支自动检查及 Gate；不能一直手动绕过。
8. 归档最终 SHA、全量 Actions 链接、报告、真实应用录屏和启动步骤。任何代码改动后旧 SHA 的成功记录不能代表新代码。

M4 仍未完成的部分：真实 BFF + React + 模型链路、一条命令可复现启动、正式模型 smoke 及其自动化接入。现有 CI 绿灯只能证明上表中的检查范围。

课程要求自动构建和测试，并强调本地前后端互通和一条命令启动；因此上面的缺口必须纳入最终协调。参考：[M4 要求](https://harvard-iacs.github.io/2026-AC215/milestone4/)、[Cheese Part 5](https://github.com/dlops-io/cheese-app-ci-cd/blob/main/README.md#part-5-github-actions-remote-ci)。本项目沿用 checkout → 安装锁定依赖 → lint/test/build → 上传报告的组织方式，增加多组件影响分析和最终 Gate。

## 7. 本次本地验证记录

针对合并后的 CI 改动，已执行：

| 检查 | 结果 |
| --- | --- |
| 选择器与 Gate 策略 | 12 项通过 |
| Ruff、actionlint、git diff --check | 通过 |
| React | lint/build、7 单测、4 Chromium mock browser 通过；生产 Docker 镜像构建通过 |
| 后端 | distributed 11、module-api 18、Austin HTTP 17 项通过；总覆盖率 77% |
| Austin 模型 | Linux 镜像 72 项及 26 subtests 通过；本机 macOS 因缺 libomp 有 4 项失败 |
| runtime Docker | gateway、breed、pawpularity、austin 的 Linux amd64 构建和非 root/import smoke 全部通过 |
| 训练组件 | preprocessing 8、photo-training 4 项通过 |
| 基础设施 | 1 项离线 topology 测试通过；两个 Compose 配置验证通过 |
| GitHub hosted run | 尚未 push，未验证远程运行结果 |
| 真实 BFF/live browser | 尚不能执行，缺 BFF 实现及其启动依赖 |

前端 npm ci 另外报告 20 项依赖漏洞（14 moderate、6 high），本次未擅自升级来源 lockfile。应由 FE 负责人评估并在独立依赖更新中验证，当前流水线没有 npm audit 阻断门槛。
