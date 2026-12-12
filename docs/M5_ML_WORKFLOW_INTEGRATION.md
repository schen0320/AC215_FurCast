# Milestone 5：Austin ML workflow 合并说明

2026-12-12：在已有 `origin/milestone5`（`673d99f`）上合并 `adoption_prediction`（`9cd02c2`）。`ms5-test`（`9c6c36b`）此前已经进入 milestone5；保留其 CI/CD 作为基础，并保留 milestone5 已有 frontend/API 和疫苗建议修复。

## 三项课程要求对应实现

| 要求 | 代码与证据 |
|---|---|
| 集成预处理、训练、评估 | `src/ml-workflow/austin_los/run_ms5.py` 编排；`pipeline_ms5.py` 提供 KFP pipeline；任务分别在 `src/data-collector/austin_los`、`src/data-processor/austin_los`、`src/model-training/austin_los`、`src/model-deploy/austin_los`。每次运行输出 run、metrics、gate、release 等 JSON |
| 新数据/代码触发重新训练 | `.github/workflows/austin-ml.yml` 定时采集及相关代码 push；内容和代码 fingerprint 检测无变化则跳过。push 覆盖 main、milestone5、ms5-test；保持原有 main 默认 real、其他分支默认 simulated 的规则。真实模式可通过 workflow_dispatch 选择，必须配置数据归档和可信 incumbent |
| 达到门槛才发布 | `src/model-training/austin_los/configs/promotion.json` 定义指标门槛，`promotion.py` 执行，`src/model-deploy/austin_los/release.py` 验证来源、隔离及文件。`gke_release.py` 仅允许真实 promotion 且通过 gate 的模型发布；模拟和历史回放不能发布 |

Cox 在 d0/d30 的 C-index 须高于 0.5 且不低于旧模型；中位数校准偏差不能扩大。LightGBM 的 Brier 不能变差，BSS 须为正，校准偏差不能扩大；还需主要指标改善及代码中定义的配对重采样检查。新旧模型使用同批评估动物，真实晋级继续要求完整来源与独立 cohort。最低样本检查不等于统计功效计算。详细协议见各任务 README 和 promotion 配置。

## CI/CD 以 ms5-test 为基础

- 主 CI 文件保持 `.github/workflows/m5-ci.yml`，名称 **M5 CI**，门控 **M5 CI Gate**。没有重新引入 m4-ci.yml。
- 保留 ms5-test 的 backend coverage 测试及 ci 依赖组；去掉合并产生的重复测试调用。
- collector 变更同时触发 Austin 和 backend 容器测试。保留 70% coverage 门槛。
- 应用 CD 保持 `M5 CI` 完成事件、`milestone5` 分支、`ENABLE_GKE_DEPLOY` 开关、同 commit 校验。没有引入 adoption_prediction 专用 push 发布通道。
- `scripts/gke/deploy.sh` 调用 `rollout.py`：保存前版、server dry-run、部署、就绪/公网健康检查；异常恢复前版并复查。`GKE_REHEARSE_ROLLBACK=true` 才执行实际回滚演练。
- 训练 job 不绑定部署环境；通过门槛的真实候选由独立 deploy job 下载已校验的候选 artifact，再进入受保护的 `gke-demo`。环境分支规则仍可能拒绝 milestone5，需管理员配置，不绕过保护。
- 应用镜像发布继续使用 `config/gke-model-release.json`。Austin 新模型发布额外受 `ENABLE_AUSTIN_GKE_DEPLOY`、可信旧版本绑定、独立评估及专用身份限制。

## 保存位置及如何找证据

本地运行默认在 `outputs/austin-ms5/<mode>/runs/<run-id>/`。真实归档由配置指定 `gs://ac215-furcast/austin/ms5/`；runner 磁盘不作为永久存储。镜像存 Artifact Registry；已部署模型前缀为 `distributed/2026-12-08-v1`，新模型接口使用独立版本前缀。

GitHub → Actions → 对应 commit：

1. **M5 CI**：查看 Austin、backend、frontend、Compose、镜像和 gate 结果，以及各自 report artifacts。
2. **Austin ML workflow**：查看 `austin-ms5-<run-id>` 中的 run/metrics/gate/release；成功运行不等于通过晋级。
3. **M5 GKE application release**：查看 `gke-release-<commit>` 中的 release.json、deploy.log、verify.log、rollout/previous.json、target.json、result.json；演练报告在 rollback-rehearsal/。

## 尚未完成的云端前提

本次是代码合并，不更改 IAM、仓库 default branch、环境变量或线上服务。此前 adoption_prediction provider 的授权不覆盖 milestone5；管理员需要按 `docs/M5_CD_SETUP.md` 配置并核实 milestone5 的信任。`workflow_run` 监听配置须存在于仓库默认分支。定时任务和手动运行入口也需要按 GitHub 默认分支规则配置；合并到非默认分支不代表定时任务已启用。

真实模型晋级缺少足够证据时仍保留旧模型。实际 GKE 自动发布、健康检查与回滚的云端验收尚未完成，不能把离线测试或 skipped run 当作上线证据。
