# M4 CI 更新后的协调清单

2026-12-01：新增工作区和辅助文案测试、Breed 回归、Austin 四目录回归及 pre-commit；当前逐项缺口和职责见 [完整组件审计](M4_COMPONENT_TEST_AUDIT_ZH.md)。旧超时 UI 场景已被上游移除，不能按历史两场景报告验收。

2026-11-30：最新 ms4-test 已包含 Firebase BFF、React 登录和 Compose 员工流程。原先“BFF 未实现”的阻塞已解除。自动 application suite 使用真实业务代码与测试身份/存储/模型替身；真实云环境验收仍需以下交接。

| 与谁协调 | 具体决定/交付 | 验收 |
| --- | --- | --- |
| FE + BFF | `/api/v1` 契约、staff 鉴权、字段、错误码、上传大小；维护 Node 24 和锁文件 | unit、MSW browser、BFF、Compose application 同时通过 |
| BFF + 数据/云负责人 | Firebase staff claim、Firestore 规则、GCS bucket 权限、照片签名配置 | 实际授权账户登录；非 staff 被拒绝；照片存取成功且无公开桶依赖 |
| Breed/Pawpularity/Austin 负责人 | 正式权重 hash、预处理器版本、CPU 内存要求、最小请求与输出边界 | 独立真实模型 smoke；fixture 通过不能替代权重验收 |
| 集成人员 | `.env.firebase.example` 配置、ADC 挂载、镜像版本、Compose 单命令启动 | 干净环境执行来源文档真实部署步骤；录屏与 commit 对齐 |
| 后端 + 基础设施 | PetFinder 不再是独立 CI 交付，但 gateway/fixture/生产拓扑仍有 adoption-speed | 协调移除 readiness/Compose/拓扑依赖；不要仅删除 CI matrix 就宣称清理完成 |
| CI + 后端 | coverage 分母和门槛；BFF store 云适配器的低覆盖率如何补足 | 当前总行门槛 50%，本地 73%；新增 BFF 已计入，未来可加模块最低门槛 |
| Austin 负责人 | 九组合成数据回归与正式冻结测试集实验边界 | CI 不读取真实 final test 标签，不重复执行一次性模型选择/评分 |
| 监控负责人 | 配置 drift、通知 channel 和 apply 权限 | CI 运行 8 项离线回归；真实告警配置由负责人部署验证 |
| 仓库管理员 | 最终目标 main/milestone4，required check 名称 | 要求 `M4 CI Gate`；失败 PR 不得普通合并 |
| CI + 全体 | 新模块影响映射、失败归属、报告保存期 | 新共享路径默认全量；流水线问题找 CI，业务断言找模块负责人 |
| 组长/提交人 | 演示功能范围、成功运行 URL、最终 SHA、录屏和报告归档 | 同一 SHA 上全量自动检查通过，并附真实环境验收证据 |

建议顺序：先确认本次 adoption_prediction 的全量 Actions 结果；再由云/模型负责人做真实环境验收；最后处理 PetFinder 拓扑退出和分支保护，固定最终提交。

交接模板：模块/责任人、分支/SHA、build/start/test 命令、依赖与凭证来源、fixture/真实环境覆盖范围、权重版本、成功/错误样例、报告链接、剩余限制。

详见 [CI 指南](M4_CI_GUIDE_ZH.md)。
