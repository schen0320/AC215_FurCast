# M4 CI：最新测试接入与操作

2026-12-01 更新：以 [逐组件测试审计与 pre-commit 操作](M4_COMPONENT_TEST_AUDIT_ZH.md) 为当前完整说明。已合并 ms4-test 8fcb46d 与 onboarding e38cb6a，新增 Breed job、扩展 Austin 四目录测试和本地/远程 hooks。下方原集成说明中的历史结果不可用作新 SHA 的验证证据。

## 提交来源

2026-11-30 从 `origin/ms4-test` 的 `38fe89d` 合并，merge commit 为 `d1ae680`，保留所有源提交及作者。此前 `9135915`、`ae79c71` 的历史仍在；CI 适配在 merge 后独立提交。

此次来源包含：Firebase BFF、登录页面、Firestore/GCS 集成、跨容器员工入库测试、Austin 最终评估契约和监控测试。历史 PetFinder 实验记录随完整分支历史保留，但没有重新加入独立训练/模型镜像 CI 目标。

```bash
git merge-base --is-ancestor 38fe89d HEAD
git show -s --format='%H%n%P%n%s' d1ae680
```

## 当前运行策略

`.github/workflows/m4-ci.yml` 是唯一自动入口；其他旧 workflow 为手动兼容入口，调用同一完整流水线，避免重复运行。

| 变化 | 日常检查 |
| --- | --- |
| React | 前端 lint、unit、MSW browser、生产镜像 + Compose application |
| module-api / distributed | 后端、对应运行镜像 + application；共享 Python lock 还触发前端 |
| Firebase BFF / Firebase 基础设施 / tests/ms4 | 后端、前端、基础设施 + application |
| Austin | 后端、四目录数据/模型/部署/工作流回归、Austin 镜像 + application |
| Breed / Pawpularity | 后端、对应镜像 + application；Breed 新增 breed-model；Pawpularity 另检查两个训练组件 |
| ops/monitoring | 后端（含离线监控配置回归）+ application |
| 普通文档 | 策略测试 + Gate；API 契约文档仍触发前后端/application |
| 未映射文件、共享配置、CI | 保守全量 |
| main / milestone4 push 或目标为它们的 PR | 全量 |
| 手动运行、merge queue、diff 不可用 | 全量 |

所有选择都由 `scripts/ci/impact.py` 产生 `reports/ci/plan.json`。例如：

```bash
python3 scripts/ci/impact.py --files src/firebase-bff/app.py
python3 scripts/ci/impact.py --files src/frontend-app/my-app/src/App.tsx
python3 scripts/ci/impact.py --full
PYTHONPATH=scripts/ci python3 -m unittest discover -s scripts/ci/tests -v
```

`application` 已纳入 `gate.py` 的 required 计划：选中但 skipped/失败/cancelled 都不能通过。只接受计划内跳过。最终分支保护应要求 `M4 CI Gate`。

## 新的 application 测试实际证明什么

使用最新 `tests/ms4/run_compose_test.sh` 和 `test_live_browser.py`：

1. 构建并启动 React/nginx、生产 BFF、gateway 和模型 fixture workers。
2. 未登录访问动物列表必须返回 401。
3. Chromium 登录，上传照片，看到照片评分和品种候选。
4. 编辑 intake、发布动物，重新读取详情，核对照片字节和预测展示。

这次与旧 MSW 测试不同：浏览器禁用 service worker，业务 HTTP 真正穿过 nginx、BFF 和 gateway。但身份服务使用测试响应，存储是 MemoryStore，模型为确定性 fixture；它不证明真实 Firebase 凭证、Firestore/GCS 权限及正式权重可用。真实环境验收仍按来源文档单独运行。

Compose fixture workers 共享同一镜像，runner 显式只 build gateway/firebase-bff/frontend 一次，然后 `up --no-build --pull never`，避免多个 BuildKit exporter 并发写相同镜像标签。

## 本地运行

Node 跟随 `.nvmrc`，最新为 **24**；Python 使用 3.12。

```bash
uv sync --locked --project src/module-api --python 3.12 --group browser
uv sync --locked --project src/model-training/austin_los --python 3.12
uv sync --locked --project src/firebase-bff --python 3.12
uv pip install --python src/firebase-bff/.venv/bin/python --index-url https://pypi.org/simple --no-deps coverage==7.10.6
uv run --locked --project src/module-api --group browser playwright install chromium
npm ci --prefix src/frontend-app/my-app
bash scripts/ci/frontend.sh
bash scripts/run_ms4_backend_tests.sh
bash scripts/ci/austin-model.sh
PATH="$PWD/src/module-api/.venv/bin:$PATH" bash tests/ms4/run_compose_test.sh
```

Linux CI 安装浏览器时还使用 `--with-deps`。macOS LightGBM 需要 libomp；本地也可用 Linux 模型镜像运行回归。Compose 测试默认端口 3000，可用 `FURCAST_MS4_TEST_PORT=13000` 修改；结束后自动收集日志并关闭测试容器。

| 模块 | 构建 / 测试入口 |
| --- | --- |
| React | npm ci、npm run lint/test/build；`scripts/ci/frontend.sh` |
| BFF | `docker build src/firebase-bff`；统一 backend runner |
| Gateway/Breed/Pawpularity/Austin | `src/distributed-inference/Dockerfile` 对应 target；`scripts/ci/runtime-import.sh TARGET` |
| Austin 模型 | `scripts/ci/austin-model.sh`，四个组件 tests 目录（真实数据检查在无数据时显式 skip）；不运行真实 final-test 数据评分 |
| Pawpularity preprocessing/training | `scripts/ci/training.sh preprocessing` / `photo-training` |
| Pulumi | `infrastructure/gcp/.venv/bin/python -m unittest discover -s infrastructure/gcp/tests -v` |
| 监控 | `python3 -m unittest discover -s ops/monitoring -v`；不执行 configure apply |
| 完整 fixture 应用 | `tests/ms4/run_compose_test.sh` |
| 真实 Firebase 应用 | 按 `.env.firebase.example` 和 `docs/ms4/frontend_testing.md` 准备配置、凭证和模型；不可直接拿 fixture 配置当生产配置 |

## 覆盖率与失败证据

后端统一统计 distributed、module-api、Austin 和 **firebase-bff**，门槛为总行覆盖率 50%。三组 Python 测试环境固定使用 coverage 7.10.6。保留 pytest 收集 module-api 的真实 HTTP system tests，避免退回 unittest 时漏跑。XML 使用仓库相对路径，避免两个目录里的 app.py 文件名碰撞。

- `reports/ci/backend/`：四组后端日志、module-api JUnit、coverage XML/HTML/text、TCP 子进程日志。
- `reports/ci/frontend/`：lint/unit/build/browser 输出、截图及 trace。
- `reports/ci/application/tests.log`：Compose 构建和完整流程日志。
- `build/ms4-browser/`：上游 runner 的 Compose 日志、正常预测截图。
- 其他模型、镜像、训练组件报告仍在 `reports/ci/`。

上传使用 `if: always()`；shell 使用 `pipefail`，失败不会被 tee 掩盖。API 测试本地通过后，加入 BFF 的总覆盖率为 73%。它不能与此前未统计 BFF 的 77% 直接比较，也不是模型准确率。

## GitHub 操作

推送测试分支或提交分支会触发 M4 CI。本次共享脚本/workflow 变化会选择全量，包括 application。打开 run 查看 `Select affected checks`，确认计划；再查看各 job 和 `M4 CI Gate`。下载 application-reports 可检查完整流程日志与正常预测截图。

最终交付需记录成功 run 的 **完整 SHA**，不能把前一个提交的绿灯当作新提交证据。CI 不部署 GCP、不修改真实 Firebase 数据、不运行冻结测试集实验。

参考：[课程 M4](https://harvard-iacs.github.io/2026-AC215/milestone4/)、[Cheese CI 示例](https://github.com/dlops-io/cheese-app-ci-cd/blob/main/README.md#part-5-github-actions-remote-ci)。
