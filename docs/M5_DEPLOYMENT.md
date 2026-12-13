# FurCast GKE 演示部署手册

2026-12-12 更新：Austin ML workflow 与发布回滚实现已合并到 `milestone5`，CI/CD 以 `ms5-test` 的 M5 CI 为基础。当前云端发布仍待管理员配置，详见 [合并与验收说明](M5_ML_WORKFLOW_INTEGRATION.md)。

2026-12-08 已在 `furcast-demo` 部署六个服务，均为 `1/1 Ready`。公网 Gateway 已使用 `8.232.136.9`，负载均衡前端后端健康。发布前缀 `distributed/2026-12-08-v1` 的九个对象已通过字节校验，集群内只读 smoke 已通过。公网 DNS、证书生效及真实登录后的业务验收待执行。[应用部署实测](evidence/ms5/kubernetes/2026-12-08-gke-app-deployment.md) · [基础设施回读](evidence/ms5/kubernetes/2026-12-08-gke-infrastructure.md)

## 1. 部署结构与取舍

```mermaid
flowchart LR
    DNS[Cloudflare DNS only] -.解析.-> LB[Google HTTPS Load Balancer]
    Browser[Browser] -->|furcast.dpdns.org:443| LB
    LB --> Frontend[React + nginx]
    Frontend -->|/api/v1| BFF[Firebase BFF]
    BFF --> Gateway[Inference Gateway]
    Gateway --> Breed[Breed]
    Gateway --> Paw[Pawpularity]
    Gateway --> Austin[Austin Cox + LightGBM]
    Browser --> Auth[Firebase Auth]
    BFF --> Auth
    BFF --> Firestore[Firestore]
    BFF --> Photos[GCS furcast/ photos]
    Breed --> Models[GCS distributed/RELEASE models]
    Paw --> Models
    Austin --> Models
```

六个 Deployment、六个内部 ClusterIP Service，各一个副本。只有 frontend 经 Gateway 对外暴露；NetworkPolicy 限制内部入口流向。训练不是常驻服务。Firestore、照片及模型均在现有云存储中，Pod 的 `/models` 是可重建的缓存，不需要 PVC。模型通过现有 metadata token 下载器和 Workload Identity 访问 GCS。

使用独立 GKE Autopilot 集群 `furcast-demo`，项目 `ac215-508611`，区域 `us-central1`。节点私网，通过 NAT 访问外网；控制面保留经过认证的公网端点，便于 GitHub hosted runner 连接。这里的“私网节点”不代表控制面没有公网端点。自定义 CIDR 必须在创建前检查与现有网络不冲突。

与 Cheese App 示例相比，本项目保留 Firebase、三个推理 worker 和现有模型下载逻辑；采用 Gateway API、Google 托管证书及无长期密钥的工作负载身份，不照搬 VM、数据库或训练容器。域名由 Cloudflare 解析，TLS 在 Google 终止。当前仅提供 HTTPS 443，没有 HTTP 自动跳转。

| 文件 | 职责 |
|---|---|
| `infrastructure/gke/` | 独立 Pulumi stack：网络、NAT、Autopilot、身份授权、静态 IP、证书；复用已有 bucket/repository |
| `deploy/k8s/base/` | 六服务、探针、资源、内部网络策略、nginx 配置 |
| `deploy/k8s/overlays/demo/` | 域名、Gateway、HTTPRoute、负载均衡健康检查与超时 |
| `scripts/gke/render_release.py` | 离线校验六镜像 digest 和模型 SHA256，生成自包含发布目录 |
| `scripts/gke/release-images.sh` | 获批后读取并校验 GCS 中的模型，随后构建并上传六个 linux/amd64 镜像 |
| `scripts/gke/deploy.sh` | 固定 context，server dry-run，然后部署及等待 rollout |
| `.github/workflows/m5-*.yml` | 离线检查，以及默认关闭的 main 分支应用发布 |

## 2. 本地复核（不创建云资源）

需要 Git、Python 3.12、uv、kubectl（含 Kustomize）、Docker；浏览器测试使用现有 M4 Python/Playwright 环境。Pulumi CLI 仅云端阶段需要；本地 mock 测试不需要它。

```bash
uv sync --locked --project infrastructure/gke --python 3.12
uv run --locked --project infrastructure/gke python -m unittest discover -s infrastructure/gke/tests -v
uv run --locked --project infrastructure/gke python -m unittest discover -s scripts/gke/tests -v
PYTHONPATH=scripts/ci uv run --locked --project infrastructure/gke python -m unittest discover -s scripts/ci/tests -v
kubectl kustomize deploy/k8s/overlays/demo > /tmp/furcast-template.yaml
bash scripts/run_ms4_backend_tests.sh
```

离线模板能渲染不代表 GKE admission 已通过；Autopilot 的实际资源调整、Gateway CRD、IAM 条件及负载均衡健康仍需云端验证。`config/gke-model-release.example.json` 的零哈希有意不能发布。

## 3. 首次部署前需要收齐的信息

1. 本次允许运行的日期、时长和预算上限；单独批准 API 启用、资源创建、跨项目 IAM 和公网发布。
2. 已验证的模型发布目录以及每个文件 SHA256。需检查真实模型能启动、内存峰值与质量报告，之后上传到新的 `distributed/RELEASE` 前缀；不能覆盖旧版本。真实模型尚未在本轮测试。
3. Firebase Web App 的公开 `apiKey` 和 `appId`，从 Firebase Console → Project settings → Your apps → Web app configuration 获取。项目已固定 `furcast-3ccfe`，保留默认 `authDomain=furcast-3ccfe.firebaseapp.com`。不要把 authDomain 直接改成应用域名；Google redirect 登录若出现第三方存储问题，需按 Firebase 官方 redirect 指引单独处理。
4. GitHub 仓库完整名称、用于 OIDC 条件的 repository/owner 数字 ID、受保护的 `gke-demo` Environment；Pulumi 状态存储与管理员身份。已有账号登录不等于批准改变 IAM。

Firebase 已授权 `furcast.dpdns.org`。Cloudflare 还没有 A 记录是正常的：要等 Google 分配 IP。无需提供 Cloudflare API token、服务账号 JSON 私钥或用户密码。

## 4. 云基础设施与身份（需单独批准）

本次基础设施部署使用 `gs://ac215-508611-pulumi-state` 的 `furcast-gke/demo` stack。复用前从 GCP 核对集群、网络、身份和静态 IP。后续基础设施变更先审查 preview，再单独审批。

如果项目中已有 `furcast-demo`，先核对区域、Autopilot、网络、控制面和 Workload Identity。获取连接信息后检查现有发布及影响扩缩容的 HPA。下列命令仅读取云端资源，`get-credentials` 更新本机 kubeconfig。

```bash
gcloud container clusters list --project=ac215-508611
gcloud container clusters describe furcast-demo --region=us-central1 --project=ac215-508611 \
  --format='yaml(name,location,status,autopilot,network,subnetwork,ipAllocationPolicy,privateClusterConfig,workloadIdentityConfig,gatewayApiConfig)'
gcloud container clusters get-credentials furcast-demo --region=us-central1 --project=ac215-508611
k=(kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast)
"${k[@]}" get namespace furcast
"${k[@]}" get deployments,pods,services,endpointslices,serviceaccounts,gateway,httproute,hpa
"${k[@]}" get pods -o 'custom-columns=POD:.metadata.name,IMAGE_IDS:.status.containerStatuses[*].imageID'
"${k[@]}" get events --sort-by=.lastTimestamp
"${k[@]}" get secret furcast-media -o 'go-template={{if index .data "signing-key"}}signing-key present{{else}}signing-key missing{{end}}{{"\n"}}'
for service in frontend firebase-bff gateway breed pawpularity austin; do
  "${k[@]}" rollout status "deployment/$service" --watch=false
done
```

选定并配置 Pulumi backend 后，在 `infrastructure/gke` 中执行：

```bash
uv sync --locked --python 3.12
pulumi stack select demo
# 仅当该 backend 尚无 demo stack 时，改用 pulumi stack init demo
pulumi preview --diff
# 先审核计划中的资源/IAM清单，再在创建获批后执行
pulumi up
pulumi stack output publicIp
```

不得指向 `infrastructure/gcp` 的现有 VM stack。新 stack 不管理现有 VM、Cloud Run、bucket 或 Artifact Registry 的生命周期。

| 身份 | 最终拟授权范围 |
|---|---|
| `fc-gke-demo-nodes` | GKE 节点基本运行角色；现有 furcast215 repository 的 reader |
| `fc-gke-demo-breed/pawpularity/austin` | 各自模型子目录的 objectViewer，限制为 distributed 发布前缀 |
| `fc-gke-demo-firebase-bff` | Firebase 项目 datastore.user、firebaseauth.viewer、quota 消费权限；GCS 项目 quota 权限；bucket 的 furcast/ 照片 objectUser |
| GitHub deploy SA（待指定） | repository writer、container.clusterViewer、获准发布前缀内模型的 `storage.objects.get`，加 namespace 内 Role；不授予 project Editor 或集群管理员 |

worker IAM 的 CEL 路径条件在 mock 测试中只检查结构，必须在真实 preview/API 授权验证中确认。Firestore IAM 范围是项目级，不能声称仅能访问某个 collection。部署 SA 能更新 namespace 内 Pod/ServiceAccount，因此也具有间接使用该应用身份的能力。

基础设施稳定后管理员连接集群，并建立 namespace：

```bash
gcloud container clusters get-credentials furcast-demo --region us-central1 --project ac215-508611
kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast apply -f deploy/k8s/base/namespace.yaml
```

`furcast-media` Secret 必须由管理员创建，字段名 `signing-key`，至少 32 个字符。通过受控的临时文件或既有秘密管理流程传入，所有 BFF 副本共享同一值；不要将值放进 Git、命令历史、发布 JSON 或日志。示例（文件需已安全准备）：

```bash
kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast create secret generic furcast-media \
  --from-file=signing-key=/absolute/path/to/protected/signing-key
```

新 Secret 仅首次创建；后续发布脚本不会更换签名密钥。密钥轮换会影响已有媒体 URL，应独立安排。

## 5. 固定版本、构建与部署（需单独批准上传/公网部署）

将经审核的 `artifact_prefix` 和 `artifact_hashes` 填入 `config/gke-model-release.json`，格式参考 example。模型发布文件不得包含凭据。SHA‑256 校验确认文件字节与发布清单一致。模型质量仍需根据已审核的评估报告和真实推理验收确认。

以下命令在仓库根目录运行；`GIT_SHA` 必须对应已通过 CI 的 40 位 commit SHA。保持发布前缀的模型对象不可覆盖。发布脚本以当前 `gcloud` 身份逐个读取模型对象，任何下载失败或 SHA‑256 不匹配都会在 Docker 推送前终止。人工发布与 CI 发布身份均需对获准模型文件有 `storage.objects.get` 权限。只校验模型时，获准后可单独运行 `python3 scripts/gke/verify_model_release.py config/gke-model-release.json`。

```bash
export VITE_FIREBASE_API_KEY='公开的 Firebase Web apiKey'
export VITE_FIREBASE_APP_ID='公开的 Firebase Web appId'
export FURCAST_APPROVE_PUBLISH=furcast-demo
mkdir -p build/gke
bash scripts/gke/release-images.sh "$GIT_SHA" config/gke-model-release.json build/gke/release.json
python3 scripts/gke/render_release.py build/gke/release.json build/gke/rendered
kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast kustomize build/gke/rendered > /tmp/furcast-reviewed.yaml
# 审核渲染结果；确认下述操作已获批后再执行
export FURCAST_APPROVE_DEPLOY=furcast-demo
export FURCAST_DEPLOY_PYTHON="$PWD/infrastructure/gke/.venv/bin/python"
bash scripts/gke/deploy.sh build/gke/rendered
```

环境变量是误操作保护，不代替人的批准。脚本会等待六个 Deployment 和 Gateway；但证书签发可能仍在等待 DNS，不能仅凭 rollout 宣告公网可用。

## 6. Cloudflare DNS、HTTPS 和验收

Cloudflare → `furcast.dpdns.org` → DNS → Records → Add record：

| 字段 | 值 |
|---|---|
| Type | A |
| Name | `@` |
| IPv4 address | `pulumi stack output publicIp` 的真实结果 |
| Proxy status | **DNS only（灰云）** |
| TTL | Auto |

不要添加不存在的 IPv6 AAAA。Cloudflare 的 Universal SSL 不是 Google 源站证书；DNS-only 模式下浏览器直接校验 Google 证书。保持灰云供签发及续期。Google 托管证书要等域名解析正确且 Gateway 引用证书，签发不是即时完成。

```bash
dig +short A furcast.dpdns.org
gcloud compute ssl-certificates describe furcast-demo-tls --global --project ac215-508611
bash scripts/gke/verify.sh
```

成功标准：DNS 返回预留 IP、证书 `ACTIVE`、Gateway Programmed、HTTPRoute Accepted/ResolvedRefs、六服务 ready、`https://furcast.dpdns.org/api/v1/health` 返回正常。随后用真实浏览器完成登录→上传照片→品种/照片评分→发布 intake→收养概率/剩余天数→刷新后数据仍存在。另测未登录 API 为 401、退出登录、手机访问。

Firebase Auth、Firestore、GCS 及真实推理必须实测，fixture 测试不能作为这些项目的通过证据。公网验证脚本只做健康检查，不自动创建动物数据。只在真实 URL 验收后制作展示 QR code。

## 7. CI/CD 与 M5 剩余工作

PR 强制选择 backend/application 测试，coverage 门槛从 50% 提高到 70%。`M5 GKE offline checks` 无云凭据。应用发布工作流等待 `M5 CI` 的 milestone5 push 成功，检出相同 SHA，发布前再次检查 milestone5 未被更新；构建上传六镜像，固定 digest 后部署并保存自包含发布目录 30 天。

启用之前：

1. 设置 GitHub OIDC provider，条件必须限制 repository/owner 数字 ID、该仓库 `refs/heads/main` 与预期部署 workflow；不要仅检查仓库名称。批准具体 IAM 后创建 deploy SA 和 federation 绑定。
2. 替换 `deploy/k8s/bootstrap-rbac.yaml` 的 subject 为获批 deploy SA email，由管理员 apply。它不授予更改 RBAC、namespace、Secret 或删除资源的权限。
3. 在 `gke-demo` Environment 配置 protection/reviewers、仅 main 可部署，添加 variables：`GKE_WIF_PROVIDER`、`GKE_DEPLOY_SERVICE_ACCOUNT`、`VITE_FIREBASE_API_KEY`、`VITE_FIREBASE_APP_ID`。
4. 保护 milestone5，要求 `M5 CI Gate` 和 `M5 GKE offline checks` 成功；实际 required check 名称按首次 GitHub run 的 job 名设置。
5. 首次云端验收及自动发布单独获批后，将仓库 variable `ENABLE_GKE_DEPLOY=true`。当前没有设置它。

尚未实现自动数据触发重训、质量阈值验证及候选模型晋级。当前应用 CD 只消费已审核的模型版本。Austin v2 和历史 v1 的评估口径不同，必须先确认每个模型的验证集、指标和阈值，不能把旧指标直接作为新模型门禁。

## 8. 扩缩容、监控与回滚

展示中手动扩缩容即可，不为低流量演示增加 HPA。获批部署后，在固定 context 下演示 BFF 从 1 到 2 再到 1；保存 commands、pods/replicas 和成功请求的截图/日志：

```bash
k=(kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast)
"${k[@]}" get deployments,pods -o wide
"${k[@]}" scale deployment/firebase-bff --current-replicas=1 --replicas=2
"${k[@]}" rollout status deployment/firebase-bff --timeout=5m
"${k[@]}" get deployments,pods -o wide
curl -fsS https://furcast.dpdns.org/api/v1/health
"${k[@]}" scale deployment/firebase-bff --current-replicas=2 --replicas=1
"${k[@]}" rollout status deployment/firebase-bff --timeout=5m
"${k[@]}" get deployments,pods -o wide
curl -fsS https://furcast.dpdns.org/api/v1/health
```

每阶段记录 UTC 时间。扩容后确认 Deployment 为 `2/2` 并记录新 Pod 名称；缩容后确认 `1/1` 并等待被移除的 Pod 退出。两副本时再验证同一已认证会话能读取已保存的记录，并记录两副本对应的 BFF 日志。如果故障发生在扩容后，先恢复基线副本数，再记录故障原因。演示验证实例数与应用可用性，不涉及吞吐量或延迟对比。

同一个 Secret 保证多个 BFF 副本签名一致。持续查看 `kubectl top pods`、events、各 Deployment logs；Cloud Logging 按 cluster/namespace 过滤。worker readiness 使用 `/ready` 等模型完成加载；liveness `/health` 避免把慢加载当崩溃。Gateway readiness 用 `/api/health`，避免一个模型故障让全部服务离线；`/api/ready` 用于检查三个模型整体状态。

| 症状 | 排查与处理 |
|---|---|
| worker 长期未 ready | 看下载错误、SHA256、IAM、文件布局；缺模型不能通过重启修复 |
| OOMKilled / eviction | 记录真实模型峰值和磁盘占用，调整请求/限制后重新计算成本 |
| ImagePullBackOff | 确认 digest 存在、amd64、节点 SA repository reader |
| 502/503 | Gateway conditions、frontend `/healthz`、HealthCheckPolicy、NetworkPolicy/GFE 范围 |
| 证书未签发 | DNS 是否灰云且指向正确 IP、冲突 AAAA、证书是否绑定、CAA 限制 |
| Firebase 401/403 | 授权域名、正确 Web App config、BFF 跨项目 Auth/Firestore IAM |

回滚需要单独授权云端写入。保留上一次成功的完整 rendered 目录和 release.json，重新对该目录运行 `deploy.sh` 与验收。单独 `kubectl rollout undo` 不能保证六服务和模型配置一致回退。当前脚本在部署、就绪或健康检查异常时自动恢复发布前快照，再次验证并保留日志；runner 被强制终止时需要人工恢复；哈希命名的旧 ConfigMap 会保留以支持回滚，之后经审核清理。

## 9. 演示成本和展示后清理

2026-12-08 核对官方价格，us-central1、按需 CPU、无免费额度/抵扣。资源请求总计 4 vCPU、10 GiB RAM、10 GiB ephemeral。扩容时第二个 BFF 副本请求 0.5 vCPU、1 GiB RAM 和 1 GiB ephemeral，约增加 $0.027/小时。滚动更新中也可能暂时增加 Pods；模型峰值与 Autopilot 最终准入资源仍需实测。

| 项目 | 粗估 USD/天 |
|---|---:|
| CPU：4 × $0.0445 × 24 | 4.27 |
| RAM：10 × $0.0049225 × 24 | 1.18 |
| ephemeral：10 × $0.0001389 × 24 | 0.03 |
| 集群管理：$0.10 × 24 | 2.40 |
| 全局 forwarding rules 基础费：$0.025 × 24 | 0.60 |
| NAT（暂估 2–4 nodes、1 IP；不含流量） | 0.19–0.25 |

静态基础合计约 $0.361–0.364/小时（$8.67–8.74/天）。按预计运行并在 4 小时内清理，固定部分约 $1.45–1.46。低流量演示预算可按 $10–15/天折算，4 小时约 $1.67–2.50，或 3 天 $30–45、7 天 $70–105。Registry/GCS 存储、日志、请求、跨区/公网流量和滚动更新峰值按实际用量计费。现有 VM、Cloud Run、训练与数据处理另计。

价格来源：[GKE](https://cloud.google.com/kubernetes-engine/pricing)、[Networking / NAT](https://cloud.google.com/vpc/network-pricing)。临时 Standard 小集群可能更便宜，但需要自行管理节点、升级和容量；本次选择 Autopilot 降低短期演示运维量。

清理必须再次批准。顺序：关闭 `ENABLE_GKE_DEPLOY` → 保存证据/最后成功 release → 删除本次 HTTPRoute/Gateway 并等待控制器释放负载均衡 → 确认 LB/NEG 等已释放 → 将本 stack 的 deletionProtection 设为 false 并审核应用 → 审核 `pulumi destroy` 只涉及本次 stack → 删除对应 DNS A 记录。外部创建的 GitHub WIF/deploy SA/RoleBinding 另按实际清单清理；保留共享 bucket、registry、Firebase、既有 VM 与 Cloud Run。不要通过删整个项目来清理。

仅把 Pod 缩容到零仍有集群、负载均衡等费用。清理后核对 GKE、forwarding rules、IP、NAT 和 Billing；GCS/registry 中保留的模型与镜像仍可能收费。

参考：[GKE Gateway TLS](https://cloud.google.com/kubernetes-engine/docs/how-to/secure-gateway)、[Firebase redirect 登录](https://firebase.google.com/docs/auth/web/redirect-best-practices)、[Google GitHub Actions Auth](https://github.com/google-github-actions/auth)。
