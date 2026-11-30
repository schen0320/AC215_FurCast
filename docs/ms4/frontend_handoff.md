# FurCast 前端交接文档（MS4）

> **读者：** 负责测试（§4.1）、CI（§4.2）和 BFF（§4.3）的同学。
> **现状：** 分支 `ms4-FE`。前端目前完全跑在 mock 模式下，还没有真实的 BFF。
> **接口契约：** [`backend_api_contract.md`](backend_api_contract.md) v0.3 rev. 9 和 [`openapi.yaml`](openapi.yaml) `0.3.6-draft`。契约是唯一标准；mock（`src/mocks/`）按契约实现。
> 还没定的事项标为 **TBD**，全部汇总在 §5。

除非特别说明，路径都相对于仓库根目录；以 `src/` 开头的路径在前端目录内。

---

## 1. 文件位置

前端工作目录：**`src/frontend-app/my-app/`**（所有 `npm` 命令都在这里运行）。

| 内容 | 路径（在 `src/frontend-app/my-app/` 内） |
|---|---|
| 路由 | `src/App.tsx`：`/login`（登录页，在应用外壳之外）、`/`、`/intake/new`、`/animals/:animalId/edit`、`/monitoring`、`/shelter`、`*`（404） |
| 页面 | `src/pages/`：`LoginPage`、`DashboardPage`、`NewIntakePage`、`EditIntakePage`、`MonitoringPage`、`ShelterPage`、`PlaceholderPage` |
| API 客户端（所有 BFF 调用） | `src/services/api.ts`（`request()`、`ApiError`，每个接口一个函数） |
| 入所流程封装 | `src/services/intakeAi.ts`（上传 / 评分 / 估计 / 发布；`generateDescription` 是**前端本地模板**，不调接口） |
| 契约类型 | `src/types/api.ts` |
| 规则表（契约附录 A–G） | `src/config/rules.ts`、`src/config/austinVocabulary.ts` |
| 规则函数 | `src/lib/rules.ts` |
| 预测结果的显示文字 | `src/lib/predictionDisplay.ts` |
| 来源角标 | `src/lib/sourceLabels.ts`、`src/components/common/SourceBadge.tsx` |
| 芝加哥时区日期 | `src/lib/chicagoDate.ts` |
| 登录会话（sessionStorage 键 `furcast:session:v1`） | `src/lib/session.ts`；未登录时 `src/components/layout/AppLayout.tsx` 跳转到 `/login?next=…` |
| 入所草稿（localStorage 键 `furcast:intake-draft:v2`） | `src/lib/draftStorage.ts` |
| 编辑页映射（Animal ↔ 草稿 ↔ PATCH 请求体） | `src/lib/editAnimal.ts` |
| 模型的白话说明（Monitoring 页） | `src/config/modelPlainLanguage.ts` |
| Mock / 测试支持 | `src/mocks/handlers.ts`、`src/mocks/db.ts`、`src/mocks/fixtures/`、`src/mocks/browser.ts`、`public/mockServiceWorker.js` |
| 容器 | `Dockerfile`、`nginx.conf`、`.dockerignore` |
| 环境变量示例 | `.env.example` |
| 截图（README Part 6 使用） | `docs/evidence/ms4/frontend/dashboard.png`、`animal_profile.png`（仓库根目录下） |

### 1.1 环境变量（构建时，Vite）

| 变量 | 取值 | 默认 | 作用 |
|---|---|---|---|
| `VITE_USE_MOCK` | `true` \| `false` | 不设置时：`npm run dev` 用 mock，`npm run build` 用真实接口（`src/config/env.ts`） | `true`：浏览器里由 MSW 应答所有 `/api/v1` 请求 |
| `VITE_API_BASE_URL` | 含版本前缀的 URL | `/api/v1` | 所有请求的前缀（`src/services/api.ts`、`src/mocks/handlers.ts`） |

这两个变量在构建时写进产物，改了要重新构建，重启容器没用。`.env.local` 已被 git 忽略（`.gitignore` 里的 `*.local`）。不要提交 `.env`。

### 1.2 常用命令

```bash
cd src/frontend-app/my-app
nvm use            # .nvmrc → 22；package.json engines: node >=22.22.0
npm ci             # 按 package-lock.json 安装（lockfileVersion 3）
npm run dev        # Vite 开发服务器，默认 mock 模式
npm run lint       # eslint .
npm run typecheck  # tsc -b
npm run build      # tsc -b && vite build → dist/
npm run preview    # 本地预览 dist/
```

浏览器里的小技巧：
- 任意页面 URL 加 `?mockError=1`，mock 的 **GET** 请求会返回 `500 INTERNAL_ERROR`，用来看错误状态。
- mock 数据存在内存里，刷新页面就重置。
- 登录：mock 模式下任意格式正确的邮箱 + 任意非空密码都能登录。登录状态存在 sessionStorage，关闭标签页即退出；侧边栏右下 “…” → Sign out 退出。

---

## 4.1 测试（给负责测试的同学）

目前没有任何测试，也没装测试框架。**TBD（测试负责人）：** 选用的框架和配置，例如 Vitest + Testing Library + `msw/node`；是否加端到端测试工具（例如 Playwright）。不管选什么，请加一个 `npm run test` 脚本，方便 CI 调用（§4.2）。

### 在测试里复用 mock 后端

```ts
// 测试 setup（Node 环境）
import { setupServer } from "msw/node";
import { handlers, resetMockData } from "@/mocks/handlers";
const server = setupServer(...handlers);
beforeAll(() => server.listen());
afterEach(() => { server.resetHandlers(); resetMockData(); });
afterAll(() => server.close());
```

- `handlers` 和浏览器用的是同一套，按 `docs/ms4/openapi.yaml` 实现。
- `resetMockData()` 把内存数据库恢复成种子数据。
- 种子数据：`src/mocks/fixtures/index.ts` 导出 `animals`、`breed` 和 `MODEL_CATALOG`。
- handlers 有人为延迟（普通 300 ms；评分 / 估计 / 上传照片 1,500 ms）。请用假计时器或加长超时。
- `?mockError` 读的是 `window.location`，在 Node 里不生效。要测错误情况，用 `server.use(http.get(..., () => HttpResponse.json({error:{code:"INTERNAL_ERROR",message:"x"}}, {status:500})))`。

### 种子动物（`src/mocks/fixtures/animals.ts`）

Austin 预测值是一条样例记录的 Cloud Run **真实**输出（README §2.4）。所有种子动物都用这条记录，区别只在在所天数。

| id | 名字 | 在所天数 | adoption30d | remainingStay | 备注 |
|---|---|---|---|---|---|
| 4944 | Sunny | 0 | ok，0.218804（22%） | ok，28 天 | — |
| 4810 | Luna | 14 | ok，0.2596…（26%） | ok，47 天 | 没有描述 |
| 4122 | Biscuit | 30 | ok，0.243357（24%） | ok，46 天 | — |
| 3987 | Bruno | 60 | ok，0.229983（23%） | 只有下限，“At least 30 days” | — |
| 4902 | Pepper | 15 | **model_error**，保留第 14 天的结果 | model_error，保留第 14 天的结果 | 照片评分 model_error |
| 4309 | Shadow | 75 | **outside_model_window** | outside_model_window | 猫 |
| 4056 | Oliver | 70 | outside_model_window | outside_model_window | **没有照片** |
| 4911 | Mochi | 3 | **model_error**（超时） | model_error | 年龄未知，品种未知 |

### 单元测试：纯函数（建议用例和预期结果）

| # | 函数（文件） | 输入 → 预期 |
|---|---|---|
| U1 | `ageDaysFromValue`（`src/lib/rules.ts`） | `("2","years")→730`，`("3","months")→90`，`("10","days")→10`，`("", …)→null`，`(undefined, …)→null`，非数字 → null |
| U2 | `ageValueFromDays` | `730→{2,"years"}`，`90→{3,"months"}`，`45→{45,"days"}`，`null→{"","years"}` |
| U3 | `ageGroupFromDays` | 狗 179→Puppy，猫 179→Kitten，180→Young，364→Young，365→Adult，2554→Adult，2555→Senior，`null`→null |
| U4 | `speciesFromOxfordClass` | `"Siamese"→Cat`，`"beagle"→Dog`，未知 / null → null（附录 A：12 种猫、25 种狗） |
| U5 | `austinBreedFor` | 只有附录 B 的 7 个类别有映射；**只有** assessment 为 `candidate` 时才预填；其他情况 → null |
| U6 | `missingModelInputs` | `null` 和 `"__MISSING__"` 会触发；`sexAtIntake: "Unknown"` **不**触发 |
| U7 | `highestScoringPhoto` | 分数最高的胜出；忽略 null 分数；空数组 → null |
| U8 | `todayInChicago`、`daysBetween`、`addDays`（`src/lib/chicagoDate.ts`） | 按 America/Chicago 划分日期，例如 `2026-11-29T05:30Z` 仍是 `2026-11-28` |
| U9 | `formatPercent`、`formatRemaining`、`statusDisplay`（`src/lib/predictionDisplay.ts`） | 0.218804→"22%"；中位数 47 → "47 days"（不带 “≈”）；只有下限 → "At least 30 days"；`outside_model_window` → "Outside model range" + "Over 60 days in shelter"；`no_photo` → "No photo" |
| U10 | 通过 `loadDraft` 调用 `normalizeDraft`（`src/lib/draftStorage.ts`） | 含 `ageYears`/`ageMonths` 的旧草稿能正常加载、不报错，并转换成“数值 + 单位”（commit `ed60f52` 修复的回归问题） |
| U11 | `animalToDraft` / `draftToAnimalUpdate`（`src/lib/editAnimal.ts`） | 不做修改来回转换 → PATCH 请求体为空；只改名字 → `{name}` |
| U12 | `buildIntakeSubmission`、`buildEditLog`（`src/lib/modelFeedback.ts`） | `edits` 只包含 `coverPhoto`、`species`、`breed`、`isMixed`；改过的字段被标记 |
| U13 | `getPublishBlockers`（`src/lib/intake.ts`） | 缺名字 / 照片 / 必填项 → 列出阻止发布的原因；草稿完整 → `[]` |

### 组件 / 集成测试（配合 MSW）

| # | 范围（文件） | 行为 → 预期 |
|---|---|---|
| C1 | Dashboard（`src/pages/DashboardPage.tsx`） | 加载 8 只在所动物，每页 6 只（共 2 页）；“Animals available for adoption” = 8 |
| C2 | Dashboard 排序 | 按 “Adoption in next 30 days” 排序：null / 非 ok 的值无论升序降序都排在**最后** |
| C3 | Dashboard 筛选 | `/?predictionStatus=outside_model_window,model_error` → Shadow、Oliver、Pepper、Mochi，并显示筛选标签 “No prediction (over 60 days in shelter, or the model failed)”；`/?hasPhoto=false` → 只有 Oliver；点标签上的 × 清除筛选 |
| C4 | Dashboard 搜索 | 输入 “lun” → Luna；按名字、id、品种搜索，不区分大小写 |
| C5 | 来源角标 | 表格里**没有**角标；详情面板里**有**（`src/components/detail/AnimalDetailPanel.tsx`） |
| C6 | 详情面板的预测状态 | Bruno：“At least 30 days”；Pepper：显示第 14 天的值 + “latest update failed”；Shadow：“Outside model range”；Oliver：“No photo” |
| C7 | 建议 | 标记完成 / 忽略 → 列表更新；用过期的 `expectedStatus` 发 PATCH → 409，界面显示提示 |
| C8 | 在详情面板设封面 | PATCH `coverPhotoId`；缩略图的 aria-label 变成 “Current cover photo” |
| C9 | New Intake（`src/pages/NewIntakePage.tsx`、`src/components/intake/IntakeEditor.tsx`） | 上传后自动评分（只评新上传的照片），第一次上传后自动用得分最高的照片估计品种；之后换了封面会出现 “Re-estimate breed from this cover”（不会自动重估，以免覆盖员工改过的物种 / 品种）；失败时显示 “Try again”；封面标签显示在照片上；物种 / 品种按附录 A/B 预填并带 `model`/`rule` 角标；第 2–4 步在点 **Edit** 前只读；只有 “Looks good” 能进入下一步 |
| C10 | 草稿保存 | 点 Save Draft 后刷新 → 草稿恢复；发布后 → 草稿清除。mock 模式下 mock 数据随刷新清空，所以恢复的草稿会去掉照片并显示提示，其余内容保留，重新上传照片后可以发布（`src/pages/NewIntakePage.tsx`）。发布时如果服务器返回 `404 INTAKE_NOT_FOUND`，同样清掉照片、跳回第 1 步，不直接报 404（`src/components/intake/IntakeEditor.tsx`） |
| C11 | 未保存提醒 | 在 New Intake / 编辑页有改动时离开 → 弹出确认框（`useBlocker`、`beforeunload`） |
| C12 | 编辑档案（`src/pages/EditIntakePage.tsx`） | `/animals/4810/edit` 打开 Luna；保存时只发送改过的字段；保存后回到 dashboard 并打开该动物的详情面板 |
| C13 | 年龄输入 | 一个数值 + 单位；年龄段下拉框由规则预填，员工选择优先（`ageGroupSource: "staff"`） |
| C14 | Monitoring（`src/pages/MonitoringPage.tsx`） | 状态卡片：在所 8 / 有预测 4 / 无预测 4 / 无照片 1；每个数字链接到筛选后的 dashboard；三张分布图只显示图表（没有表格）；每张图可以左右移动、调大小（S/M/L）、隐藏，隐藏后可从 “Hidden:” 标签恢复，布局只存在本浏览器（localStorage 键 `furcast:monitoring-charts:v1`），“Reset layout” 恢复默认；模型卡片显示三行白话说明，“Technical details” 默认折叠；页面上**没有**服务健康部分（2026-11-28 删除） |
| C15 | Shelter（`src/pages/ShelterPage.tsx`） | 先 GET 再 PUT `/shelter`；`fields` 里的校验错误显示在对应输入框旁 |
| C16 | 错误状态 | 任一 GET 返回 500 → 显示错误信息 + Retry 按钮；网络失败 → `ApiError` 的 code 为 `NETWORK_ERROR`；超时 → `TIMEOUT`（默认 30 秒，模型调用 155 秒，见 `src/services/api.ts`） |
| C18 | 登录（`src/pages/LoginPage.tsx`、`src/lib/session.ts`） | 未登录访问任意页面 → 跳到 `/login?next=<原路径>`；空邮箱 / 空密码 → 输入框下方报错，不发请求；登录成功 → 回到 `next`（只接受站内路径）；接口返回 `401 INVALID_CREDENTIALS` → 显示 “That email and password don’t match”；其他接口返回 `401 UNAUTHORIZED` → 清除会话并回到登录页；Sign out → 调 `POST /auth/logout` 并回到登录页 |
| C17 | 无障碍 | 每个可交互元素都有可访问名称（2026-11-28 用 Chrome 无障碍树手动检查过；建议测试里加 `axe`） |

### 系统测试：用户流程（针对 `docker compose up frontend`，mock 模式）

| # | 流程 | 预期 |
|---|---|---|
| S0 | 打开 `http://localhost:3000/monitoring` → 登录 | 先到登录页，登录后回到 Monitoring；侧边栏显示登录的员工姓名 |
| S1 | 打开 `http://localhost:3000/` → 点一只动物 → 详情面板 → 关闭 | 面板打开并有角标；URL 带 `?animal=<id>` |
| S2 | 深链接刷新：`/monitoring`、`/shelter`、`/intake/new`、`/animals/4810/edit` | 浏览器刷新后都能正常打开（nginx 的 SPA 回退） |
| S3 | New Intake 完整流程：上传 2 张照片 → 选定封面 → Edit 物种 / 品种 → Looks good → 描述 → Publish | 新动物出现在 dashboard 上，带预测结果 |
| S4 | 编辑档案：Luna → 改名字 → 保存 | dashboard 显示新名字 |
| S5 | Monitoring → 点 “No prediction” | dashboard 筛选出 4 只；清除筛选标签 → 8 只 |
| S6 | 任意页面加 `?mockError=1` | 显示错误信息和 Retry，不崩溃 |
| S7 | Mock 提示条 | 顶部只有一个提示条（“Mock mode: …”）；研究原型免责声明只出现在 “About these predictions” 弹窗里 |

---

## 4.2 CI（给负责 CI 的同学）

按约定，这里不包含 GitHub Actions workflow。CI 需要的信息：

| 项目 | 值 |
|---|---|
| 工作目录 | `src/frontend-app/my-app` |
| Node | 22（`.nvmrc` = `22`；`engines.node` = `>=22.22.0`，react-router 8 要求）。`actions/setup-node` 可以用 `node-version-file: src/frontend-app/my-app/.nvmrc` |
| 包管理器 / 锁文件 | npm，`package-lock.json`（要提交；CI 必须用 `npm ci`） |
| 缓存 key | `src/frontend-app/my-app/package-lock.json` |
| 构建产物 | `src/frontend-app/my-app/dist/` |
| 构建时环境变量 | 不需要；要构建 mock 镜像时设 `VITE_USE_MOCK=true` |

**命令顺序：**

```bash
npm ci
npm run lint
npm run typecheck
npm run test     # TBD：由负责测试的同学添加（§4.1）
npm run build
```

2026-11-28 在干净的 `node:22-alpine` 容器里验证过：`npm ci && npm run lint && npm run typecheck && npm run build` 全部通过。

**Docker 镜像（可选的 CI 任务）：**

```bash
docker build src/frontend-app/my-app \
  --build-arg VITE_USE_MOCK=true \
  --build-arg VITE_API_BASE_URL=/api/v1 \
  -t furcast-frontend:ci
```

| 构建参数 | `Dockerfile` 默认值 | `compose.yaml` 默认值 |
|---|---|---|
| `VITE_USE_MOCK` | `false` | `${FRONTEND_USE_MOCK:-true}` |
| `VITE_API_BASE_URL` | `/api/v1` | `${FRONTEND_API_BASE_URL:-/api/v1}` |

镜像：构建阶段用 `node:22-alpine`（`npm ci`、`npm run build`），运行阶段用 `nginx:1.27-alpine`，监听 80 端口，带 `HEALTHCHECK`（`wget` 访问 `/`）。compose 把它映射到 `127.0.0.1:${FRONTEND_PORT:-3000}`。

**TBD（CI 负责人）：** CI 是否构建 / 推送镜像、推到哪个仓库，以及是否在 CI 里校验契约（`openapi.yaml` 是 OpenAPI 3.1）。

---

## 4.3 BFF（给负责 BFF 的同学）

BFF 按 `docs/ms4/backend_api_contract.md`（v0.3 rev. 9）/ `docs/ms4/openapi.yaml`（`0.3.6-draft`）实现。`src/mocks/db.ts` 里的 mock 可以当作行为参考（规则表、建议规则、状态计数、直方图、反馈计数），但如果和契约不一致，以契约为准。

2026-11-29 录下了前端在各页面实际发出的全部请求，逐条按 `openapi.yaml` 校验，没有不一致。

### 前端调用的接口

| 方法 + 路径（前缀 `/api/v1`） | 前端函数（`src/services/api.ts`） | MSW handler（`src/mocks/handlers.ts`） | 使用位置 |
|---|---|---|---|
| POST `/auth/login`（草案） | `login` | `/auth/login` | 登录页 |
| POST `/auth/logout`（草案） | `logout` | `/auth/logout` | 侧边栏 Sign out |
| GET `/health` | `getHealth` | `/health` | —（存活检查） |
| GET `/dashboard/summary` | `getDashboardSummary` | `/dashboard/summary` | Dashboard |
| GET `/animals` | `listAnimals` | `/animals` | Dashboard |
| GET `/animals/{id}` | `getAnimal` | `/animals/:id` | 详情面板、编辑页 |
| PATCH `/animals/{id}` | `updateAnimal` | `/animals/:id` | 详情面板（封面）、编辑页 |
| POST `/animals/{id}/photo` | `uploadAnimalPhoto` | `/animals/:id/photo` | 编辑页照片 |
| POST `/animals/{id}/suggestions` | `addSuggestion` | `/animals/:id/suggestions` | 详情面板 |
| PATCH `/animals/{id}/suggestions/{sid}` | `updateSuggestion` | `/animals/:id/suggestions/:sid` | 详情面板 |
| POST `/intakes` | `createIntake` | `/intakes` | New Intake |
| POST `/intakes/{id}/photos` | `uploadIntakePhotos` | `/intakes/:id/photos` | New Intake |
| DELETE `/intakes/{id}/photos/{photoId}` | `deleteIntakePhoto` | `/intakes/:id/photos/:photoId` | New Intake |
| POST `/intakes/{id}/photos/rate` | `rateIntakePhotos` | `/intakes/:id/photos/rate` | New Intake |
| POST `/intakes/{id}/estimate` | `estimateIntake` | `/intakes/:id/estimate` | New Intake |
| POST `/intakes/{id}/publish` | `publishIntake` | `/intakes/:id/publish` | New Intake |
| GET `/models` | `getModels` | `/models`（返回 `fixtures/modelCatalog.json`） | Monitoring、“About these predictions” 弹窗 |
| GET `/monitoring/services` | `getServiceHealth` | `/monitoring/services` | **界面不再使用**（2026-11-28 从 Monitoring 页删除；接口仍保留在契约里，见 H6） |
| GET `/monitoring/predictions` | `getPredictionDistribution` | `/monitoring/predictions` | Monitoring |
| GET `/monitoring/feedback?window=` | `getStaffFeedback` | `/monitoring/feedback` | Monitoring |
| GET `/shelter` | `getShelter` | `/shelter` | Shelter |
| PUT `/shelter` | `putShelter` | `/shelter` | Shelter |

`listAnimals` 的查询参数编码：数组用逗号连接（`species=Dog,Cat`、`predictionStatus=outside_model_window,model_error`），布尔值写成 `true`/`false`（`hasPhoto=false`）。

### BFF 需要知道的前端行为

- 超时：默认 30 秒；上传照片、评分（× 照片张数）和估计为 **155 秒**。契约允许 BFF 每次模型调用最多 150 秒。
- 错误：前端期望 `{"error":{"code","message","fields?"}}`，code 用大写下划线格式（契约 §3.1）。`fields` 会显示在对应输入框旁边。任何接口都可能返回 `500 INTERNAL_ERROR`。
- 建议的 PATCH 若 `expectedStatus` 已过期返回 `409`，前端会处理（契约 §5.5）。
- 上传使用 `multipart/form-data`，每个文件 ≤ 8 MiB（契约 §4.2）。
- 登录后每个请求都带 `Authorization: Bearer <token>`（契约 §3.3 草案）；MS4 的 BFF 可以忽略它，但一旦启用认证，过期或缺失的 token 要返回 `401 UNAUTHORIZED`，前端会自动退出到登录页。
- 描述的来源：模板生成时 `description.sourceInfo` = `{"source": "template", "ruleId": "description_template_v1"}`，员工改过则为 `{"source": "staff"}`（契约 §4.5）。
- 照片 URL：mock 里是本地文件（`/animals/4810.jpg`）或浏览器的 `blob:` 地址；真实 BFF 按契约返回 `/api/v1/photos/{id}`。前端直接显示返回的 URL，不需要改。

### 前端与 BFF 的连接方式：**TBD（BFF 负责人 + 团队）**

两种方案，选一种：

| 方案 | 前端构建 | BFF / nginx |
|---|---|---|
| **A. nginx 反向代理（同源）** | `VITE_API_BASE_URL=/api/v1`（默认） | 取消 `src/frontend-app/my-app/nginx.conf` 里 `location /api/` 的注释（`proxy_pass http://bff:8000;`、`proxy_read_timeout 180s;`、`client_max_body_size 8m;`）。不需要 CORS。 |
| **B. CORS** | `VITE_API_BASE_URL=http://localhost:8000/api/v1` | BFF 允许来源 `http://localhost:3000`（方法 GET/POST/PATCH/PUT/DELETE，请求头 `Content-Type`） |

服务名 `bff` 和端口 `8000` 都是**占位**（`compose.yaml` → `x-furcast-bff`，“待 BFF 同学确认”）。BFF 服务加进 `compose.yaml` 后，用 `FRONTEND_USE_MOCK=false` 重新构建前端：

```bash
FRONTEND_USE_MOCK=false docker compose up --build frontend
```

---

## 5. 全部 TBD

| # | 事项 | 负责人 |
|---|---|---|
| H1 | 测试框架和 `npm run test` 脚本；端到端测试工具 | 测试 |
| H2 | CI workflow、镜像构建 / 推送目标、CI 里是否校验契约 | CI |
| H3 | BFF 在 compose 里的服务名和端口（占位 `bff:8000`） | BFF |
| H4 | 前端 ↔ BFF 的连接方式：nginx 代理还是 CORS（§4.3） | BFF + 团队 |
| H5 | 真实模式的测试环境：CI / 系统测试里跑哪些 BFF 和模型服务（**不要**对 Austin Cloud Run 做压测） | 测试 + BFF |
| H6 | 界面已不显示服务健康，`GET /monitoring/services` 是否还留在契约里？ | BFF + 负责人 |
| 契约 T1 | 存储（Firestore 或 SQLite）；照片文件存在哪里 | API 负责人 |
| 契约 T4 | 预测刷新：读取时后台刷新，还是每晚定时任务 | API 负责人 |
| 契约 T5 | 慢的模型调用：同步（150 秒）还是 `202` + 轮询 | API 负责人 |
| 契约 T6 | 离所原因字段 | 团队 |
| 契约 T8 | `lgbm` 对未知类别值的缺失处理 | 模型负责人 |
| 契约 T9 | Module API 容器；`/models` 里的镜像引用 | API 负责人 |
| 契约 T11 | 训练队列之外的动物（Euthanasia Request、DOA） | 团队 |
| 契约 T12 | compose 端口（前端已用 `3000`；BFF 用 `8000`？） | 团队 |
| 契约 T13 | 忽略建议时的 `reason` 是否改成必填下拉框；MS4 之后的员工身份 | 负责人 |
| 契约 T15 | 员工登录（§3.3 草案）：账号由谁创建、密码怎么存和重置、会话时长、角色是否限制页面、其他接口何时开始要求 token | BFF 负责人 / 团队 |
| 契约 T14 | 下拉框是否提供 lgbm 才有的取值（`Other`、`Unknown`） | 模型负责人 / 负责人 |
| 附录 E | 拍照建议文字，等负责人回复 | 负责人 |
| 附录 G | 前 10 种毛色列表，待确认 | 负责人 |
