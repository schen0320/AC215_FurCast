# Austin + GKE：测试分支操作与证据

> 2026-12-12：实现已集成到 `milestone5`。本文保留 `adoption_prediction` 的历史测试记录；当前 CI/CD 以 `ms5-test` 的 `M5 CI` 为基础，操作请以 [当前集成说明](M5_ML_WORKFLOW_INTEGRATION.md) 和 [CD 设置](M5_CD_SETUP.md) 为准。测试分支 provider 不能用于 milestone5。

## 本次状态（2026-12-11）

- `m5-gke-integration-local` 已完整合并到 `adoption_prediction`，包括 frontend/API；merge commit `32f32b2`。
- 已检查现有 GKE 六个 Deployment 均为 1/1 Ready，公网 `https://furcast.dpdns.org/api/v1/health` 返回 `status: ok`。这证明现有版本健康，不证明本次代码已发布。
- 本地 Austin 回归：566 passed、7 skipped（缺少数据资产）、37 subtests passed；GKE 发布脚本 9 tests passed。
- 新增自动恢复代码与故障演练入口；真实云端发布/回滚尚未执行。
- GCP 当前账号创建 provider 被 IAM 拒绝；GitHub 当前凭据创建 `gke-demo` environment 返回 HTTP 403。两项均需管理员操作，未扩大任何角色、未创建密钥。
- 真实新模型仍须满足独立评估及来源要求。历史回放被拒绝的候选不会因为 CI 成功而变成可部署模型。

## 实现与文件

| 步骤 | 代码 | 行为与输出 |
|---|---|---|
| 基础设施 | `infrastructure/gke/__main__.py` | 已存在的 Autopilot 集群、网络、身份、模型读取权限；本次发布不会重新创建集群 |
| 服务定义 | `deploy/k8s/base/`、`deploy/k8s/overlays/demo/` | frontend → BFF → gateway → 各推理服务；HTTPS Gateway，Pod startup/readiness/liveness probes |
| 训练流程 | `.github/workflows/austin-ml.yml`、`src/ml-workflow/austin_los/` | 编排 collector、processor、training、evaluation、model-deploy 各自任务；模拟/回放不能发布 |
| 应用发布触发 | `.github/workflows/m5-deploy.yml` | 测试分支相关代码 push；等待**同一 commit** 的 M4 CI 成功；发布前再次拒绝已被新提交取代的 commit |
| 模型与镜像固定 | `scripts/gke/release-images.sh`、`render_release.py` | 校验 `config/gke-model-release.json` 的模型哈希，构建六个镜像并使用不可变 digest；生成 `build/gke/release.json`、`rendered/` |
| 应用与模型回滚 | `scripts/gke/rollout.py` | 保存现有对象到 `previous.json`，目标到 `target.json`；server dry-run、apply、等待就绪、执行 `verify.sh`；失败恢复旧对象并复查，记录 `result.json` |
| Austin 新模型接口 | `src/model-deploy/austin_los/gke_release.py` | 再次验证真实 promotion/门槛/文件；转成 serving 格式并归档 GCS；只改 Austin ConfigMap 与 Deployment，保持其他模型不变 |

应用发布沿用已批准模型。若 Austin 已有独立晋级后的模型绑定，应用发布保留该绑定，避免旧应用配置覆盖新模型。失败回滚恢复前一版 Deployment 与 ConfigMap 引用，不只是把镜像 tag 改回去。正常发布失败即使恢复成功，Actions 仍失败；只有明确开启的回滚演练在恢复验证通过后成功。该恢复逻辑处理脚本收到的 apply、就绪和健康检查异常；runner 被强制终止或失联时仍需人工核查，不能保证脚本继续执行恢复。

`verify.sh` 的公网检查是 BFF `/api/v1/health`，各推理服务另由 Pod readiness 检查。它不等于真实登录、领养业务、所有预测质量的端到端测试。新模型是否更好由独立模型评估负责。

## 管理员一次性设置

1. 在有现有管理权限的终端运行（无需为当前开发者增加角色）：

   ```bash
   bash scripts/gke/create-branch-provider.sh
   ```

   新 provider 只接受本仓库 ID、owner ID、`adoption_prediction` 分支、`m5-deploy.yml`。不修改现有 main provider，不创建服务账号密钥。

2. GitHub → Settings → Environments → 创建 `gke-demo`。设置 environment variables：

   | 名称 | 值 |
   |---|---|
   | `GKE_WIF_PROVIDER_BRANCH` | `projects/62288061054/locations/global/workloadIdentityPools/furcast-github/providers/github-adoption` |
   | `GKE_WIF_PROVIDER` | `projects/62288061054/locations/global/workloadIdentityPools/furcast-github/providers/github-main` |
   | `GKE_DEPLOY_SERVICE_ACCOUNT` | `furcast-github-deploy@ac215-508611.iam.gserviceaccount.com` |
   | `VITE_FIREBASE_API_KEY` | Firebase 项目 `furcast-3ccfe` 的现有 Web 应用公开配置 `apiKey` |
   | `VITE_FIREBASE_APP_ID` | 同一 Web 应用的 `appId` |

   Firebase 控制台 → Project settings → Your apps → Web app → SDK config 可找到最后两项。不要填服务账号私钥。

3. GitHub → Settings → Secrets and variables → Actions → **Repository variables**：设置 `ENABLE_GKE_BRANCH_DEPLOY=true`。需要本次回滚演练时再设置 `GKE_REHEARSE_ROLLBACK=true`。job 级开关必须是 repository variable，不能只放在 environment 中。当前均未开启。

4. 推送影响路径内的代码到 `adoption_prediction`。在 Actions 中查看该 commit 的 `M4 CI`、`M5 GKE application release`。也可在配置完成后对之前被跳过的发布 run 选择 Re-run all jobs；若其 commit 已不是分支最新版本，会被拒绝。

5. 发布成功后，回滚演练会给 Austin Pod 增加演练 annotation，产生真实滚动更新；健康通过后故意触发失败，恢复原配置，再检查健康。它不损坏模型，不伪造效果指标。演练后删除/关闭 `GKE_REHEARSE_ROLLBACK`，避免每次 push 重复演练。

## 如何寻找证据

GitHub Actions → 选择对应 commit 的 run → Artifacts：

- M4 CI：`austin-model-reports`（训练/数据/部署接口测试）、`infrastructure-reports`（GKE 发布脚本与拓扑测试）；frontend/backend/application 报告证明合并应用代码的验证情况。
- `gke-release-<commit>`：`release.json` 为镜像 digest 和模型哈希；`deploy.log`、`verify.log` 为部署和健康日志；`rendered/rollout/previous.json` 与 `target.json` 是前后资源；`result.json` 必须为 `deployed_and_healthy`。
- 演练：`rollback-rehearsal/result.json` 必须包含 `rehearsal: true`、`status: rolled_back`、`rollback: verified`。仅本地 mock 测试通过不能替代此证据。
- 运行失败时同一 artifact 保留 diagnostics；身份认证之前失败可能没有发布 artifact，直接查看失败 step 日志。

模型训练输出先写 Actions runner 本地/本地运行的 run 目录；runner 磁盘不是永久存储。原始数据、处理数据、模型与指标经已有 Austin archive 任务写入 `gs://ac215-furcast/austin/ms5/`；GitHub artifacts 用于短期审查。Docker 镜像在 `us-central1-docker.pkg.dev/ac215-508611/furcast215`。已部署模型在 `gs://ac215-furcast/distributed/2026-12-08-v1/`。新增模型接口计划使用 `gs://ac215-furcast/distributed/austin-ms5-<release-hash>/`，当前没有通过该接口上传或部署新模型。

## Austin 自动换模型的额外前提

`ENABLE_AUSTIN_GKE_DEPLOY` 默认关闭。开启前必须同时具备：可信旧模型 provenance 与 release SHA、当前 Deployment 对应的 `furcast.io/model-release-sha256` 绑定、真实独立评估通过的候选、模型发布路径写入权限、Austin runtime 对新路径的读取权限，以及**另行授权**的 `GKE_ML_WIF_PROVIDER`（信任 `austin-ml.yml`）。本次批准的 provider 只信任 `m5-deploy.yml`，不能用于训练 workflow。现有 runtime 权限限定在已批准模型前缀，不自动扩大。

因此本次能准备并测试应用发布链路，但不能声称“真实新模型已自动上线”。不能靠补一个未经核实的旧模型 annotation 或扩大历史评估范围绕过这些前提。

## 管理员需要人工恢复时

从失败 run 的 `gke-release-<commit>` 下载 artifact，找到对应 `rollout/previous.json`；核对其 commit、服务与发布时间确实是需要恢复的版本。已有授权操作账号可执行：

```bash
gcloud container clusters get-credentials furcast-demo --region us-central1 --project ac215-508611
kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast apply -f /path/to/rollout/previous.json
```

然后对该快照包含的每个 Deployment 执行 `kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast rollout status deployment/NAME --timeout=600s`，再运行 `bash scripts/gke/verify.sh`。保存输出；恢复后仍不健康不能记为成功。仅 Austin 模型发布的快照只包含 Austin，不应借此恢复其他服务。此处是故障处理说明，本次没有执行这些修改命令。
