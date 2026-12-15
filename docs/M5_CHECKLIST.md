# Milestone 5 验证状态

最新进展见[GKE 应用部署实测](evidence/ms5/kubernetes/2026-12-08-gke-app-deployment.md)。六个服务均为 `1/1 Ready`，Gateway 已在 `8.232.136.9` 编程。DNS、证书生效和真实登录后的业务验收待执行。

| 当前交付项 | 状态 |
|---|---|
| 发布基线 | `f8525167e84c8055135c5056a9f018016a81cc4a` 包含队友的 Firebase 登录修复，通过 [M5 GKE 离线检查](https://github.com/schen0320/AC215_FurCast/actions/runs/48194238933)和[完整 M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/48194239176)，后端合并行覆盖率 73% |
| 基础设施 | `furcast-demo` Autopilot 为 `RUNNING`，计划的 27 项创建已完成，14 条 IAM 绑定均已回读 |
| 模型与镜像 | 已校验 `distributed/2026-12-08-v1` 的九个真实对象，六个 amd64 镜像已发布，并按实测 digest 部署 |
| 线上验收 | 集群内只读 smoke 已通过，三个 worker 已就绪。待 DNS/TLS、真实 Firebase 登录、Firestore/GCS 持久化和三个模型的业务输出验收 |
| BFF 扩缩容 | 2026-12-15 实测 `1 → 2 → 1`，三个阶段均达到预期 Ready 副本数，公网健康检查均返回 HTTP 200。已确认额外 Pod 终止。[UTC 命令日志](evidence/ms5/kubernetes/scaling/README.md) |
| GitHub 交付 | 候选及证据已推送，见 [m5-gke-integration-local](https://github.com/schen0320/AC215_FurCast/tree/m5-gke-integration-local) |

以下为 12 月 5 日的历史记录。

2026-12-05，本地实现阶段；未部署 GKE，未变更 IAM，未上传镜像/模型，未提交或推送 Git。来源：[官方 Milestone 5](https://harvard-iacs.github.io/2026-AC215/milestone5/)。

| 要求 | 当前状态 | 实现/证据 | 还需要做什么 |
|---|---|---|---|
| Kubernetes 部署 | 配置已实现，云端未验证 | `infrastructure/gke/`, `deploy/k8s/`, `scripts/gke/` | 获批创建，server dry-run，六服务 rollout 与真实功能验收 |
| 手动扩缩容 | 命令已记录，未执行 | `M5_DEPLOYMENT.md` 第 8 节 | 1→2→1，保存截图与日志 |
| 各容器单元测试、PR API 集成 | 复用现有测试，增加 PR 强制 backend/application | `scripts/ci/impact.py`, 原 M4 CI | 在 GitHub PR 上验证完整 checks 与分支保护 |
| backend/API coverage ≥70% | 本地通过 76%，门槛已调至 70% | `src/distributed-inference/coverage.ini`, `reports/ci/backend/` | 保持 CI 门禁，记录剩余未测路径 |
| main 合并后部署 | 工作流已实现但默认关闭，未验证 | `.github/workflows/m5-deploy.yml` | 审批 OIDC/IAM、配置环境、首次成功后启用并演示 |
| preprocessing/training/evaluation | 已有各模型 pipeline，未在本轮重跑 | `src/ml-workflow/`, `src/model-training/` | 统一运行入口与版本/评估证据 |
| 新数据/代码触发自动重训和模型部署 | 未实现完整闭环 | 现有训练流程仅可复用 | 明确触发、训练预算、候选产物与晋级方式 |
| 模型性能阈值门禁 | 未实现统一门禁 | SHA256 是完整性校验，不是质量验证 | 确定每个模型验证集、指标、阈值与拒绝发布测试 |
| README/部署/限制文档 | 已补充 | README, `M5_DEPLOYMENT.md` | 实际上线后补真实 URL/证据/最终限制 |
| main 分支提交 | 未提交/推送 | 工作分支 `m5-gke-deployment` | 用户审核后另行授权提交、PR/合并 |
| 公网完整应用与 QR code | 域名与 Firebase 授权由用户完成；应用未上线 | `furcast.dpdns.org` | IP→DNS→证书→真实功能验收→QR |
| 6 分钟 MP4、至少 720p | 未制作 | — | 实际部署成功后录制 |
| 600–800 字博客 | 未制作 | — | 汇总问题、方案、技术、影响与插图 |
| self/peer reviews 和 showcase | 待团队完成 | — | 提交表格与安排展示 |

## 本地测试记录

- 后端测试脚本 `bash scripts/run_ms4_backend_tests.sh`：通过；合并 line coverage 76%。测试需要本地回环网络权限，最初 sandbox 内运行因 EPERM 失败，获准后重跑成功。
- CI 选择策略测试：15 项通过。
- 发布校验/Kustomize 测试：4 项通过（拒绝浮动镜像、缺失模型哈希及原始模板；验证六服务和模型配置关联）。
- Pulumi mocks：1 项通过（独立私网节点集群、无服务账号密钥、不接管现有 bucket/repository/VM）。mock 不验证真实 GCP API/IAM。
- 六容器浏览器测试：1 项通过，覆盖登录、照片上传、预测展示及 intake 发布；使用 fixture Auth/store/model，不代表真实云集成。独立 Compose 项目及容器网络已清理。
- 四个推理目标 linux/amd64 Docker 镜像：本地构建成功，未 push。
- 四个推理镜像：无网络、UID 65532、只读根目录、drop ALL capabilities 下导入检查通过；在 ARM Mac 上通过 amd64 仿真运行，未加载真实权重。
- nginx：只读配置挂载、drop ALL 后仅添加清单规定的四项 capabilities，启动及 `/healthz` 检查通过。
- 变更的 CI Python 文件通过 Ruff lint/format；新增 shell 脚本通过 `bash -n`。文档中的 CI 策略测试需要 `PYTHONPATH=scripts/ci`，遗漏时导入会失败，补齐后 15 项通过。

覆盖率是所配置 backend/API 文件的合并结果，不能声称每个模块均达 70%。明显缺口包括 `src/firebase-bff/store.py` 的真实 Firebase/GCS 操作、`furcast_serving/predictors.py` 的真实模型初始化与预测、Austin CLI 入口等；本地 fixture 集成绕过真实凭据和模型权重。需以独立云端 smoke 和真实模型验证补充，而不是把 fixture 通过等同于线上成功。

## 云端证据清单（待生成）

保存带时间和 commit/release ID 的：Pulumi 计划与实际资源清单（脱敏）、六服务 ready/rollout、Gateway/Route conditions、TLS ACTIVE、真实登录及 intake/预测截图、扩缩容记录、CI 成功运行、CD 成功发布/回滚、ML 质量门禁成功与失败案例。演示结束保存清理记录与费用检查。未获取的证据不得标为完成。
