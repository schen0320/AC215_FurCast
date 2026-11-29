# M4 CI 协调清单

本表按责任角色列出，不猜测成员姓名。第一次会议把姓名填到责任人栏；每项指定一个最终负责者。PetFinder Adoption Prediction 已退出当前范围，Austin、Breed、Pawpularity 保留。

## 第一优先级：真实演示链路

| 责任人（会中填姓名） | 必须确认的问题 | 需要提交的具体产物 | CI 接入与验收 |
| --- | --- | --- | --- |
| 产品/组长 + FE | 最终演示 dashboard、monitoring、animal detail、intake 中哪些功能？哪些输出来自哪个模型？ | 页面→API→模型映射、成功和错误场景、录屏脚本 | CI 维护者确认每个承诺功能都有可执行测试 |
| BFF 负责人（必须指定） + FE | `/api/v1` 路由、字段、null、分页、错误码、上传 multipart 格式由谁冻结？ | 可运行 BFF 代码、API schema、契约版本；参考 `docs/ms4/` 和 `src/frontend-app/docs/` | FE unit/MSW 与后端契约同步；契约改动触发两侧测试 |
| BFF + 数据负责人 | animal 4810 是否可作为确定 seed？预测记录和状态如何创建？ | 无个人路径/凭证的 seed 命令、隔离测试数据、重置方法 | 原有 live browser 比对 API 与 UI；不是仅断言页面有文字 |
| BFF + 容器/集成人员 | Compose 中 `bff` 如何启动，React nginx 如何转发 `/api`？健康检查何时表示模型就绪？ | 实际 service、代理配置、依赖关系、端口、启动超时和日志 | `docker compose up --build -d frontend bff` + health + live suite；目前这里被占位配置阻塞 |
| Breed、Pawpularity、Austin 各模型负责人 | 权重放哪里、版本/hash 是什么、是否受限、是否支持 CPU？ | 小型可复现 smoke fixture、权重获取命令、样例输入、输出 schema、数值边界、预处理器版本 | 独立真实模型 smoke；不得要求 CI 先完整训练或使用个人电脑目录 |
| 模型负责人 + BFF | 部分 worker 失败返回什么？超时预算、批量接口、readiness 语义？ | API 错误契约、失败重试规则、最大输入大小 | 现有 TCP fixture tests 检查控制流；补真实 worker 验收 |

特别注意：`ms4-FE` 已包含在 `ms4-test` 的历史中，但没有 BFF 实现。当前不能通过“再合并 FE”解决 BFF 缺口。需要明确安排实现负责人，或提供实际包含实现的其他分支。

## 第二优先级：各模块交给 CI 的固定接口

| 责任人 | 会上要决定 | 交付及完成标准 |
| --- | --- | --- |
| FE | Node 22、npm ci、lint/test/build 是否为唯一标准入口？ | 维护 lockfile、7 unit + 4 mock browser；失败截图/trace 可下载；生产 build 禁用 MSW |
| 后端/测试负责人 | fixture 和真实模型各证明什么？哪些 backend 源文件计入 coverage？ | 维护 `coverage.ini`、runner；当前总行覆盖率 gate 50%，新增 BFF 不可漏计 |
| CI + 后端 | 总覆盖率是否足够，是否另要求各服务最低值？ | 目前只有合并总覆盖率；若采用分服务门槛，新增对应报告和 gate，不只口头约定 |
| Austin | 六组合成数据回归是否是日常标准？完整数据评估放哪里？ | 锁定依赖和系统库；保留小型拟合断言；完整实验单独归档版本和指标 |
| Breed/Pawpularity | import smoke 之外，正式权重测试应花多久、需要多大内存？ | 指定 CPU/GPU、超时、可公开权重或 secrets 最小权限；CI 默认不能依赖云账号 |
| infrastructure | 离线 topology 测试是否保持历史四 worker？退休 PetFinder 的生产拓扑如何迁移？ | 目前保留源分支历史兼容检查；如变更架构，由负责人一起修改 Compose、Pulumi、fixture、架构图及测试 |
| 容器负责人 | Dockerfile、CPU 架构、native libraries、镜像构建下载来源？ | 四个 runtime target + React 可构建；构建与离线执行的网络要求分清 |
| CI + 全体模块负责人 | 新模块/共享文件影响谁？最终分支确认为 main / milestone4 吗？ | 维护 `impact.py`，新增映射同时写策略测试；未知路径默认全量 |

具体命令表见 [CI 操作指南](M4_CI_GUIDE_ZH.md)。每个负责人须在干净环境运行自己对应命令，提供 commit SHA 和成功日志，而不是“在我电脑上可以”。

## 第三优先级：合并和交付

| 责任人 | 决策/动作 | 验收证据 |
| --- | --- | --- |
| 仓库管理员 | 设置最终分支保护，required check 为 `M4 CI Gate` | ruleset 截图；验证失败 PR 无法普通合并 |
| CI 负责人 | BFF 完成后把 live 检查纳入最终分支自动 gate；决定日常哪些变更也需 live | 前后端/API/契约变更的依赖映射及一次自动真实 E2E 成功记录 |
| CI + 测试负责人 | 重试策略、超时、flaky test 处理 | 仅有证据的环境瞬态问题允许重试；不得使用 continue-on-error 掩盖业务失败 |
| CI 负责人 | 报告保存期、截图/trace 是否含敏感信息 | 当前前后端 artifact 默认保留 14 天；其他使用仓库默认；演示数据使用 fixture |
| 所有模块负责人 | 谁修哪种失败、何时响应 | workflow/选择器/收集器→CI；业务断言→模块；模型加载/数值→模型；Compose/proxy→集成人员 |
| 组长/提交人 | 谁提交最终 SHA，谁负责录屏、报告和架构文档一致？ | 最终 commit、全量 run URL、真实 live run、coverage、启动命令、录屏、已知限制列表 |

## 建议执行顺序

1. 第一次协调会冻结演示范围和 API 契约；立即指定 BFF、seed、proxy 三项负责人。这些决定阻塞真实 E2E。
2. 并行推进：你维护已接入的 CI 和报告；FE 维护 mock/browser；模型人员准备真实 smoke；BFF/集成人员打通启动链路。
3. 集成会用干净环境执行启动命令，关掉 MSW，运行现有 live browser。检查 seed、状态、模型版本、页面响应一致。
4. 真实链路可运行后，把它自动接到最终分支验证；补 BFF coverage 和影响映射。
5. 提交到最终分支的 PR，等待全量 gate 和真实验收通过，再确定提交 SHA 并归档。

## 每次交接使用的模板

```text
模块/责任人：
分支及 commit SHA：
build / start / lint / test 命令：
依赖的服务、端口、系统库：
fixture / 正式模型分别覆盖的场景：
模型及预处理器版本/hash，获取方式：
正常与错误请求响应样例：
报告/运行链接：
已知限制、需要谁提供什么、预计交付时间：
```

当前可以验收的是自动化基础、已实现套件及来源 commit 可追溯性；不能把尚未实现的 BFF 或真实模型 smoke 填成“已完成”。
