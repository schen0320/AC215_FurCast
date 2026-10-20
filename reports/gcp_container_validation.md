# GCP 容器化验证报告

验证日期：2026-10-19（美东）。四个团队模型已在新的 Linux／x86_64 Compute Engine 实例完成镜像构建、首次训练与保存模型复用。两轮各七个模型流程服务全部退出码为 0；10 个保存模型及配套文件的训练／复用哈希完全一致。

## 环境与输入

- 项目：`llm-tutorial-508918`；实例：`instance-20261020-000623`；zone：`us-central1-a`。
- Debian 13、x86_64、e2-standard-4（4 vCPU、16 GB）、100 GB 启动磁盘，无 GPU。实例由原 e2-medium／10 GB 经用户明确批准后调整。
- 从 GitHub clone `containerization` 分支，再拉取本次 Linux 兼容修复。执行验证的代码提交：`4389aafa52a741cbff603586cf076ddad3ca1caf`；后续报告提交仅整理文档与证据。
- Docker 及 Compose 的实际版本见 [机器可读汇总](gcp_container_summary.json)。
- 上传约 1.03 GB 必需数据包，逐文件核对 55 个文件 SHA-256；未上传 Mac 的训练模型、虚拟环境、镜像或绝对路径缓存索引。

## 执行

运行账号为 `wenhaohu`，仓库为 `/home/wenhaohu/AC215-furcast`。后台脚本先核对输入，然后依次执行：

```bash
RUN_ID=gcp-train-003 TEAM_MODE=train PAWPULARITY_MODE=train bash scripts/run_containers.sh
RUN_ID=gcp-reuse-003 TEAM_MODE=reuse PAWPULARITY_MODE=reuse bash scripts/run_containers.sh
```

两个命令均启用默认的四模块及预处理检查。Adoption、Austin 和 Pawpularity 首次实际训练；Breed 加载原分支交付 B3 权重。第二轮复制并检查已训练模型，重新评估，未重新拟合。

## 结果

| 检查 | 结果 |
|---|---|
| 输入传输校验 | 55 个文件全部匹配 |
| Breed 原始图片检查 | 7,321 张有效图片审计、冻结划分及模型变换／样例推理通过 |
| Adoption 输入检查 | 九文件原始模型快照契约通过 |
| 首次训练模型流程 | 7／7 服务退出码 0 |
| 保存模型复用流程 | 7／7 服务退出码 0 |
| 训练与复用文件比较 | Adoption 模型 1 个、Austin 模型 4 个、Pawpularity 模型及配套文件 5 个，全部 SHA-256 相同 |

| 模块 | 对应冻结数据上的云端结果 |
|---|---|
| Breed | 外部 95 张照片，86 张计分；Top-1 88.37%，Top-3 97.67% |
| Adoption | 内部冻结测试 AP 0.600034、ROC-AUC 0.614171 |
| Austin CS-Cox | 验证集 90 天 Brier 约 0.212459，Brier skill score 约 0.163194 |
| Pawpularity | 验证集 RMSE 19.148078、MAE 14.066946；选择 alpha=10000；模型训练约 304 秒，不包括全部构建和校验时间 |

Pawpularity 验证集指标、全部缓存预测及独立加载模型后的三张照片推理均通过；保留测试集未评分。CPU 后端浮点差异不改变与 Mac 结果一致的报告精度。

## 本次发现并修复的跨设备问题

1. **Linux 输出挂载权限：** 原始配置以 root 运行并 `cap_drop: ALL`，不能写入普通宿主用户拥有的目录。Compose 改为使用 shell 入口传入的宿主 UID/GID，保留原有隔离和目录权限。
2. **PyTorch 数字 UID 运行环境：** UID 未在镜像 passwd 中注册时，PyTorch 获取用户名失败。镜像追加用户名环境提示和 `/tmp` 下的运行缓存，实际导入及完整流水线验证通过。

修复提交为 `7843601` 和 `4389aaf`，均已上传 `containerization`。前两次失败输出保留于实例 `artifacts/gcp-evidence/` 和 `artifacts/gcp-evidence-002/`；成功运行使用新编号 `003`，没有将失败记录覆盖为成功。

## 证据与复跑

- [训练服务状态](gcp_train_status.txt)
- [复用服务状态](gcp_reuse_status.txt)
- [完整流水线日志](gcp_pipeline_run.txt)
- [聚合指标、实际版本、退出码、产物哈希](gcp_container_summary.json)
- [GCP 运行说明](../docs/GCP_CONTAINER_RUNBOOK_ZH.md)

实例上详细结果分别位于 `artifacts/gcp-train-003/`、`artifacts/gcp-reuse-003/`，配套预处理位于同名加 `-preprocessing` 的目录。总日志／退出码位于 `artifacts/gcp-evidence-003/`。本机已下载完整日志归档至被忽略的 `artifacts/gcp-validation/evidence/`，Git 仅提交上述摘要、日志与说明，不提交原始数据或训练权重。

## 验证边界

- Adoption 当前仍使用已有矩阵；原始 CSV＋冻结图片审计结果到新矩阵的无图片重建流程仍待接通。
- Pawpularity 在 GCP 使用此前已真实重建并校验的处理包；没有在 GCP 重跑原始 ZIP 预处理。
- Breed 没有重新训练 B3 或重算整个 Oxford 测试集。
- 本次没有验证四模块统一网页，也没有生成网页控制台截图。
- 云资源保留，实例仍运行；若不继续使用，可在 GCP 停止实例。停止计算实例后仍保留的磁盘会继续产生存储费用。
