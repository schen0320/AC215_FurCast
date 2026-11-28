# MS4 前端盘点（Phase 0）

> 状态：只读盘点，未修改任何代码。日期：2026-11-28。分支：`ms4-FE`。
> **更新（2026-11-28）**：第 7 节的问题已由负责人回复，决定写入 [`backend_api_contract.md`](backend_api_contract.md) v0.2：不使用 Adoption Speed；保留 Pawpularity（标注 PetFinder.my 人群）；BFF 由负责 API 的同学用 FastAPI 在 compose 中实现；module API 不部署，作为 compose 服务；按 America/Chicago 日历日计算；缺失类别值按数据处理代码发送 `"__MISSING__"`；原型中的档案/建议等功能前端先保留；mock-up 图片不恢复；在 `ms4-FE` 分支提交。本文件保留为 Phase 0 的原始记录。
> 所有字段名、取值、指标都标注了出处；读不到的写 `TBD`，并列进第 7 节"待确认问题"。

---

## 1. React dashboard 原型

### 1.1 位置与技术栈

| 项目 | 内容 | 出处 |
|---|---|---|
| 路径 | `src/frontend-app/my-app/`（目前在 git 中**未跟踪**） | `git status` |
| React | `react` / `react-dom` ^19.2.8 | `package.json` |
| 构建工具 | Vite ^8.3（`@vitejs/plugin-react`），TypeScript ~6.0，`tsc -b && vite build` | `package.json`、`vite.config.ts` |
| UI 库 | Tailwind CSS v4（`@tailwindcss/vite`）+ shadcn（style `base-nova`，基于 `@base-ui/react`）+ `lucide-react` 图标 + Geist 字体 | `components.json`、`package.json` |
| 路由 | `react-router` ^8.4，`createBrowserRouter` 数据路由（为了用 `useBlocker`） | `src/App.tsx` |
| 状态管理 | 无全局 store。Dashboard 用 `useState` + 自写的 `usePersistentState`（localStorage）；New Intake 用 `useReducer`（`lib/intakeReducer.ts`）+ 手动保存草稿到 localStorage | `hooks/usePersistentState.ts`、`lib/draftStorage.ts` |
| 测试 | **没有**任何测试框架或测试文件 | `package.json` |
| 别名 | `@` → `src/` | `vite.config.ts` |
| README | `my-app/README.md` 是 Vite 模板原文，没有项目说明 | |

### 1.2 页面 / 组件清单与字段

路由（`src/App.tsx`）：

| 路由 | 页面 | 状态 |
|---|---|---|
| `/` | `DashboardPage` — "Today's Priorities" | 已实现 |
| `/intake/new` | `NewIntakePage` — 5 步入所流程 | 已实现 |
| `/animals` | `PlaceholderPage "Animals"` | 占位 |
| `/monitoring` | `PlaceholderPage "Model Monitoring"` | 占位 |
| `/shelter` | `PlaceholderPage "Shelter Profile"` | 占位 |

**Dashboard（`pages/DashboardPage.tsx` + `components/dashboard/*` + `components/detail/AnimalDetailPanel.tsx`）**

| 区块 | 展示的字段 |
|---|---|
| 顶部 | 标题 "Today's Priorities"、日期 `mockSummary.date`、搜索框（名字/ID/品种） |
| `InfoBanner` | "These are suggestions to help prioritize promotion. Staff make all final decisions…"、当前筛选的动物数和建议数、"About these predictions"（链接是 `#`，没有内容） |
| 4 张 `StatCard` | Animals available for adoption / **Attention Needed** / **Priorities today** / Suggestions acted on this week（都来自 `mockSummary` 写死的数字） |
| `TierFilter` | 三个分层按钮：Attention Needed (20+ days est) / Moderate (10-20) / Likely soon (<10)（`lib/tiers.ts`） |
| `AnimalTable` 列 | Animal Name（照片、名字、`#id`）、Breed & Age（`species • breed / ageGroup`，带物种/年龄段筛选）、Days in Shelter、Est. Remaining Stay（`~N days`）、**Priority Tier**；可按名字/在所天数/剩余天数/分层排序；每页 6 行 |
| 页脚 | "Suggestions updated daily at 6:00 AM. Model version v1.3." |
| 右侧详情面板 | 名字、ID、在所天数、照片 + "Upload Photo" 按钮（无功能）、**Photo score `N / 100`**（按分数上色）+ 一段 `photoFeedback` 文字、**Estimated stay "~N more days"** + 说明文字、"How we can help {name}"（建议卡片：勾选完成 / Dismiss）、"Recent action history"、"Feature on homepage" 开关 |

数据结构 `types/animal.ts → Animal`：`id, name, species("Dog"|"Cat"), breed, ageGroup("Puppy"|"Kitten"|"Young"|"Adult"|"Senior"), daysInShelter, estimatedRemainingDays, priorityTier, photoScore(0–100), photoFeedback, photoUrl, isFeaturedOnHomepage, suggestions[], actionHistory[]`。

**New Intake（`pages/NewIntakePage.tsx` + `components/intake/**`）**

| 步骤 | 内容 | 后端调用（全部是 mock） |
|---|---|---|
| 1. Upload Photos | 多张照片，缩到 800px 存成 data URL；每张显示分数 + 问题标签（Too dark / Low angle / Blurry / Busy background），"Suggested cover" | `services/intakeAi.ts → ratePhotos()`：用**文件名哈希**生成 30–90 分 |
| 2. AI Rating & Attribute Estimates | Species + "99% confidence"、Breed predictions（3 个）、"Mark as Mixed breed"、Age group、Coat color；可编辑 | `estimateAttributes()`：返回写死的 Pit Bull / Labrador / Boxer |
| 3. Profile Details | Name、Sex(female/male/unknown)、Intake Date、Spayed/Neutered、Vaccination、Good with Kids/Dogs/Cats、Special Needs、Behavior Notes | — |
| 4. Description Draft | AI 生成的介绍文字，可重新生成 / 编辑 | `generateDescription()`：模板拼句 |
| 5. Review & Publish | 汇总 + "Edited" 标记；发布后写进 Dashboard 列表 | `predictLengthOfStay()`：**用几条手写规则凑天数**（Senior +18、Pit Bull +10…），然后用 `tierFromDays()` 分层 |

另外：`lib/modelFeedback.ts` 记录"AI 原值 vs 员工修改值"，并预设了一个将来的端点 `POST /api/v1/intakes/{id}/publish`（目前没有调用）。

### 1.3 数据来源

- **没有任何网络请求**（全仓库 `src/` 下没有 `fetch` / axios）。
- Dashboard：`data/mockAnimals.ts` 里写死 18 只动物 + `mockSummary`；之后的修改存在 localStorage `furcast:animals:v1`。
- 照片：`public/animals/*.jpg`，由 `scripts/download-photos.mjs` 从 dog.ceo / 猫图 API 下载（与 Austin 数据无关）。
- Intake：`services/intakeAi.ts` 全部是假函数（`delay()` + 规则），草稿存 localStorage `furcast:intake-draft:v1`。

### 1.4 能否运行

| 命令 | 结果 |
|---|---|
| `npm install` | ✅ 成功（exit 0） |
| `npm run build`（`tsc -b && vite build`） | ✅ 成功；1 个警告：`vite.config.ts` 使用 `__dirname`，Vite 建议改成 `import.meta.dirname` |
| `npm run dev`（vite，端口 5179 测试） | ✅ 能启动，`/` 和 `/src/main.tsx` 返回 200 |
| `npm run lint` | ❌ 2 个已有错误：`hooks/usePersistentState.ts:15` 空 catch（`no-empty`）；`lib/publishAnimal.ts:61` `no-useless-assignment` |

### 1.5 与 Milestone 1 mock-up 的对应关系

两张 mock-up `src/frontend-app/2e77cabd….png`、`42c19bb6….png` 在工作区里**已被删除**（git 中仍存在，未提交的删除），`src/frontend-app/docs/` 是空目录。MS2 的 `index.html`、`breed-identification.html` 被原样移到了 `previous_demo_html/`（内容逐字节相同）。

| Mock-up | React 对应 | 对应程度 |
|---|---|---|
| `42c19bb6….png`（Dashboard "Today's Priorities"） | `DashboardPage` + `AnimalDetailPanel` | 几乎 1:1：4 张统计卡、三档分层按钮、5 列表格、右侧面板（照片分数 42/100、"~34 more days"、建议、操作记录）、"Model version v1.3"；mock 数据（Luna #4810 等）也一致 |
| `2e77cabd….png`（"New Friend Profile"） | `NewIntakePage` | 1:1：5 个步骤、照片分数 + 问题标签、"99% confidence"、Pit Bull/Labrador/Boxer、档案字段、描述草稿、"All edits are logged…" |

---

## 2. 接口的真实定义（以代码为准）

### 2.1 Austin Cloud Run（`src/deploy/cloud-run/austin/server.py` + `src/model-deploy/austin_los/prediction_schema.py`）

- 路由：`GET /health` → `{"status":"ready"}`；`POST /predict`、`/predict/adoption`、`/predict/remaining-stay`；其他 → 404 `{"error":"not found"}`。
- **CORS：没有设置。** 没有任何 `Access-Control-*` 响应头，也没有 `do_OPTIONS`；浏览器的预检请求（`Content-Type: application/json` 必然触发）会得到 Python `http.server` 默认的 **501**。**结论：浏览器无法直接调用，必须经过后端（BFF）。** 仓库其他服务（`module-api`、`api-service`）也都没有 CORS（全仓库 grep `CORSMiddleware|Access-Control` 为 0 条结果）。
- 请求要求：`Content-Type: application/json`（否则 415）、必须有 `Content-Length`（否则 411）、body ≤ 64 KiB（否则 413）、socket 读超时 15 秒（408）。
- `PredictionInput`（`extra='forbid'`，`allow_inf_nan=False`）：

| 字段 | 类型 | 约束 |
|---|---|---|
| `episode_id` | `str` | `min_length=1` |
| `species`, `intake_type`, `intake_condition`, `sex_at_intake`, `breed_at_intake`, `color_at_intake` | `str \| None` | 必须出现，可为 `null`；schema 不限制取值 |
| `age_days_approx` | `float \| None` | `ge=0`；**非 strict**（会接受可转成数字的值） |
| `intake_month` | `int` | 1–12，`strict=True`（字符串、浮点、布尔都拒绝） |
| `days_in_shelter` | `int` | 0–60，`strict=True` |

- `PredictionOutput`：`episode_id`、`days_in_shelter`、`horizon_days`（恒为 30）、`p_adopt_next30`（[0,1]）、`remaining_stay`。
- `RemainingStay`：`statistic`（恒 `"median"`）、`endpoint`（恒 `"any_exit"`）、`estimated_days`（int|null）、`exceeds_prediction_window`（bool）、`lower_bound_days`（int|null）。代码里有校验器保证**二者互斥**：`exceeds=true` ⇔ `estimated_days=null` 且 `lower_bound_days≠null`。
- 错误：422 `{"error":"invalid prediction input","fields":[...]}`（不回显输入值）；500 `{"error":"prediction failed"}`；非 JSON 方法（PUT 等）返回 501 HTML。
- 运行限制（MS3 README §2.1）：1 vCPU、1 GiB、concurrency 1、0–2 实例、60 秒超时、公开调用。
- 真实结果（README §2.4，同一条 sample 只改 `days_in_shelter`）：d=0 → 0.218804 / 28 天；d=14 → 0.259597 / 47 天；d=30 → 0.243357 / 46 天；d=60 → 0.229983 / "At least 30 days"（即 `lower_bound_days = 90−60 = 30`）。

### 2.2 类别取值（下拉选项的依据）

schema 不枚举取值，文档说"使用数据集规范化后的类别"。仓库里**能读到的唯一真实来源**是 Cox 的训练拟合预处理器特征名 `results/austin_los/austin_current_competing/feature_names.json`（86 个特征，DVC 已拉取）。这里没有列出的值会被编码成 `infrequent_sklearn`：

| 字段 | 模型认识的取值（`cat__<field>_<value>`） |
|---|---|
| `species` | Cat, Dog（训练时 Kitten→Cat、Puppy→Dog，见 `data-processor/austin_los/furcast_data.py`；队列只包含 Cat/Dog） |
| `intake_type` | ACO - Impound, ACO - Owner Surrender, Abandoned, Agency, Ambulance, Community Animal - Program, Owner Surrender, Returns, Shelter Offspring, Stray |
| `intake_condition` | Injured, Neonate, Normal, Sick, `__MISSING__` |
| `sex_at_intake` | Female, Male, Unknown |
| `breed_at_intake` | 28 个，例如 American Pit Bull Terrier, Domestic Shorthair, Labrador Retriever, Chihuahua - Smooth …（完整列表见该文件） |
| `color_at_intake` | 31 个，例如 Black, Brown Tabby, White, Tri Color, BLUE TABBY …（大小写与原始数据一致） |

- **`lgbm`（`dgc7360k`）用的是另一个预处理器**（90 个特征，在合并数据上拟合，存在 GCS `gs://ac215-furcast/models/austin_los/lgbm/dgc7360k/`，本地没有），它的类别列表 **TBD**。
- 品种和毛色是长尾的自由文本，建议做成"可搜索下拉 + 允许自由输入"，不做强制枚举。

### 2.3 Module API（`src/module-api/app.py` + `backends.py`，只在本地 `127.0.0.1:8001`）

响应体是各 CLI 的 stdout JSON 原样透传，因此字段以 CLI 代码为准：

| 路由 | 请求 | 响应字段（出处） |
|---|---|---|
| `GET /health` | — | `{"status":"ok","check":"liveness"}`，**只代表进程存活，不代表模型可用** |
| `POST /predict/adoption-speed` | JSON `{"split":"train"\|"validation","row":int≥0}`，`extra='forbid'`，`row` strict；拒绝 `test` | `split`, `matrix_row`, `p_slow`（6 位小数）, `threshold`（模型包里保存的阈值）, `predicted_slow`（0/1）— `model-deploy/adoption_prediction/predict.py` |
| `POST /predict/pawpularity` | multipart `file`，JPEG/PNG | `pawpularity_prediction_raw`（float，未截断）, `display_score_1_100`（截断到 [1,100]）, `meaning`（固定文字 "Estimated photo/profile engagement; not adoption probability."）— `model-training/pawpularity/pawpularity_baseline.py:279` |
| `POST /predict/breed` | multipart `file`，JPEG/PNG | `model_name`, `model_version`, `model_sha256`, `dataset_version`, `assessment{status("uncertain"\|"candidate"), is_uncertain, requires_human_review, display_label("Possibly mixed breed / uncertain"\|null), reason_codes[("low_top1_confidence","small_top2_margin")], top1_probability, top1_margin, policy{version:"breed-uncertainty-v1", min_top1_probability:0.65, min_top1_margin:0.20}}`, `predictions[{breed, probability}]`×3（`image` 字段被删除）— `model-deploy/breed_identification/predict.py` |

- 图片限制：≤ 8 MiB，≤ 2000 万像素，只接受 `image/jpeg` / `image/png`（同时检查 content-type 和解码后格式）。
- 超时：每次请求启动子进程并**重新加载模型**，子进程超时 120 秒。
- 错误格式是 FastAPI 的 `{"detail": "..."}`（与 Austin 的 `{"error": ...}` **不同**）：422 schema 错误、400 图片无法读取、415 类型不支持、413 太大、503 模型/环境不可用或行号越界、504 超时。
- 品种模型：Oxford-IIIT Pet，**37 个封闭类别**（`results/breed_identification/experiments/product_v1/class_names.json`），测试集 accuracy 0.938、top-3 0.993（`test_metrics.json`，`dataset_version: oxford_clean_split_v1`）。

### 2.4 MS2 照片 API（`src/api-service/server.py`）

- `GET /`（返回旧的 `index.html`）、`GET /health` 和 `GET /api/metrics`（都返回 `{"status":"ready","model":"Frozen EfficientNet-B0 + Ridge","metrics":<metrics.json 的 selected_validation>,"test_evaluated":false,"meaning":...}`）、`POST /api/assess`（**原始图片字节作为 body**，不是 multipart；同一时间只允许一个，否则 429）。
- **复用判断**：功能已被 module API 的 `/predict/pawpularity` 覆盖；只有 `/api/metrics` 读取 Pawpularity 验证集指标这一点可以给 `GET /api/models` 参考。建议 BFF 不调用它。

---

## 3. 代码与文档的差异（以代码为准）

| # | 文档说法 | 代码 / 数据事实 | 影响 |
|---|---|---|---|
| D1 | `austin_model_input_output.md`：`sex_at_intake` 是 "Sex/alteration category" | Cox 预处理器只认识 `Female / Male / Unknown`；`legacy_schema_mapping.py` 把 "Neutered Male" 等合并成 "Male" | 表单只提供三个选项；"已绝育"不是模型输入 |
| D2 | 文档：缺失的类别字段发送 JSON `null` | 训练时缺失值被填成字符串 `"__MISSING__"`（`furcast_data.py`），`intake_condition___MISSING__` 是 Cox 学到的一个类别；`server.py` 把 `null` 转成 NaN 交给预处理器 | `null` 和 `"__MISSING__"` 的编码**可能不同**，需要模型负责人确认（见 Q8） |
| D3 | 计划书："照片分数 → 字段名以 module API 为准" | 实际字段：`display_score_1_100`（展示用）和 `pawpularity_prediction_raw`（原始值，可能超出 1–100） | contract 用 `display_score_1_100` |
| D4 | `austin_api_behavior_contract.md` §10 提到真实模型样例 "约 23.708% / 47 天" | 那是 MS3 之前 Cox-only 版本的值；当前（lgbm）是 0.2596 / 47 天（README §5.1、§2.4） | fixture 只用 §2.4 的 4 个当前值 |
| D5 | module API README："`/health` liveness only" | 一致；但这意味着 BFF 的 `/api/health` 无法通过它判断模型是否可用 | BFF 健康检查需要单独定义（TBD） |
| D6 | 原型 `types/animal.ts` 注释、`intakeAi.ts` 注释："FurCast 的核心模型：slow-track 预测" | MS2 README 已决定"去掉优先级分层，只暴露两个输出：30 天领养概率和剩余停留中位数" | 原型中的分层全部删除 |

---

## 4. 差距表：原型字段 vs 新模型输出

| 原型中的内容 | 出处 | 处理 | 理由 |
|---|---|---|---|
| `priorityTier`（attention/moderate/likely_soon）、`TierBadge`、`TierFilter`、`lib/tiers.ts`、`tierFromDays()`（20/10 天阈值） | dashboard、`publishAnimal.ts` | **删除** | MS2 已取消分层；阈值是编造的 |
| StatCard "Attention Needed"、"Priorities today" | `mockSummary` | **删除** | 依赖分层 |
| StatCard "Animals available for adoption" | `mockSummary` | 替换为 `GET /api/animals?status=in_care` 的总数 | 可以从名单算出 |
| StatCard "Suggestions acted on this week"、"How we can help"、建议卡片、"Recent action history"、"Feature on homepage" | `Animal.suggestions` 等 | **待定（Q10）** | 没有任何模型产生建议；保留的话只能是员工手动操作的功能 |
| "Model version v1.3"、"Suggestions updated daily at 6:00 AM" | `mockSummary` | 替换为 `GET /api/models` 中的模型名 + W&B run，以及每条预测的 `computed_at` | 编造的版本号 |
| `estimatedRemainingDays`（"~34 days"） | 表格、详情 | 替换为 `remaining_stay`：`estimated_days` → "约 N 天"；`exceeds_prediction_window` → "≥ {lower_bound_days} 天"；`> 60 天` → "超出模型范围" | 原值来自手写规则；必须说明是"直到任何方式离所"的中位数 |
| （无） | — | **新增**列/卡片：`p_adopt_next30`（显示百分比）、`horizon_days` | lgbm 输出 |
| `photoScore`（0–100，用颜色区分好坏） | 表格、详情 | 替换为 `display_score_1_100`；**去掉按分数上色**（颜色阈值是编造的） | Pawpularity 输出；PetFinder 人群 |
| `photoFeedback` 文字、`PhotoIssue`（too_dark/low_angle/blurry/cluttered）、"Suggested cover" | 详情、Intake 第 1 步 | **删除**问题标签和反馈文字；"建议封面 = 分数最高"可以保留（只是排序） | 没有模型输出这些标签 |
| Intake 第 2 步 Species + "99% confidence" | `AttributeEstimates.confidence` | **删除**置信度；物种由员工填写 | 没有物种分类模型 |
| Intake 第 2 步 Breed predictions（3 个）+ probability | `BreedPrediction` | 替换为 module API 的 `predictions[{breed, probability}]` + `assessment`（显示 `display_label`、`requires_human_review`） | 字段基本可以对上 |
| "Mark as Mixed breed" | `isMixed` | 改成**展示** `assessment.is_uncertain` / `display_label`，不能自动判定为混种 | 代码注释：该规则 "does not diagnose mixed ancestry" |
| Age group（Puppy/Kitten/Young/Adult/Senior）、Coat color 估计 | `AttributeEstimates` | 删除"AI 估计"；改成员工填写 `age_days_approx`（数字或留空）和 `color_at_intake` | 没有年龄/毛色模型；模型输入是天数 |
| Intake 第 3 步：Vaccination、Spayed/Neutered、Good with Kids/Dogs/Cats、Special Needs、Behavior Notes | `ProfileDetails` | 可以作为 BFF 自己的档案字段保留，但**不送入模型**（Q10） | 不在 `PredictionInput` 中 |
| Intake 缺少：`intake_type`、`intake_condition`、`age_days_approx`、`color_at_intake`（Austin 取值）、`breed_at_intake`（Austin 取值）、`sex_at_intake`（Female/Male/Unknown） | — | **新增** | `PredictionInput` 必须字段 |
| Intake 第 4 步 AI 描述生成 | `generateDescription()` | **待定（Q10）** | 四个模块里没有文本生成模型 |
| `predictLengthOfStay()` 手写规则 | `intakeAi.ts` | **删除**，改为 BFF 返回的 `predictions` | 编造的"模型" |
| `daysInShelter` 用浏览器本地日期计算（`todayIso()` + UTC 差值） | `publishAnimal.ts` | 改为由 BFF 按 America/Chicago 计算（Q7） | 时区不一致 |
| 品种模型输出直接写进 `breed` | `draftToAnimal()` | **不能**把品种模型的结果写进 `breed_at_intake` | Oxford 37 类（如 `american_pit_bull_terrier`、`Siamese`）与 Austin 取值（如 `Domestic Shorthair`、`Chihuahua - Smooth`）是两套词表；品种模型连 Domestic Shorthair 都没有 |
| `modelFeedback.ts`（AI 原值 vs 员工修改值） | Intake | 可以保留给品种结果（员工确认/修改）；其余模型相关项随功能删除 | |
| 随机 4 位 ID | `draftToAnimal()` | 改为 BFF 生成 `animal_id`；`episode_id` 也由 BFF 生成 | |

---

## 5. 关于"前端不直接调用模型服务"的依据

1. Austin 服务和 module API **都没有 CORS**（见 2.1），浏览器无法直接调用。
2. Austin 服务 concurrency 1、最多 2 个实例；列表页如果每行实时调用，会排队或冷启动。
3. module API 每次请求都重新加载模型，单次最长 120 秒，只能离线 / 异步调用并缓存结果。
4. 动物名单需要持久保存（目前只在浏览器 localStorage 里）。

---

## 6. 风险与提醒（供 Phase 1 参考）

- `days_in_shelter > 60` 时，Austin 返回 422 → BFF 不要调用，直接返回 `outside_model_window`。
- 训练队列排除了 `intake_type` 包含 "Euthanasia Request" 和状况为 dead/DOA 的记录，且只包括 Cat/Dog（`furcast_data.py`）。这些动物如果入所，预测是否有意义需要确认（Q9）。
- 品种不确定性的阈值（0.65 / 0.20）以及 Adoption Speed 的 `threshold` **是模型代码里已有的**，可以原样显示，不属于"编造阈值"。
- `lgbm` 的类别取值 TBD；如果和 Cox 不一样，表单下拉以哪一个为准需要确认。
- `my-app/` 目前未被 git 跟踪；mock-up PNG 在工作区被删除（Q11）。

---

## 7. 待确认问题

| # | 问题 | 选项 / 背景 | 谁来定 |
|---|---|---|---|
| Q1 | **Adoption Speed 怎么接？** 输入是预处理矩阵的行号（`{"split","row"}`），没法给一只新动物打分 | (a) 先不在 dashboard 上展示；(b) 单独做一个 demo 页，按行号查看（只能选 train/validation）；(c) 团队补一个"原始字段 → 特征"的推理接口 | 你 |
| Q2 | Adoption Speed 和 Pawpularity 是 PetFinder.my（马来西亚）人群的模型，Austin 动物的分数怎么标注？ | 建议每张卡片都写"训练人群：PetFinder.my（马来西亚）；不是 Austin 的领养概率"，Pawpularity 再加上 `meaning` 原文。是否还需要更强的提示（例如默认折叠）？ | 你 |
| Q3 | 后端存储用什么？ | Firestore / Cloud SQL / SQLite 原型 | 团队 |
| Q4 | 谁来实现 BFF？用什么语言/框架？部署在哪里？ | 例如 FastAPI on Cloud Run | 团队 |
| Q5 | module API 什么时候部署、部署在哪？部署前 BFF 是否直接调 `localhost:8001`？ | 目前它只绑定 127.0.0.1，每次请求加载模型，最长 120 秒；部署前只能本地联调 | 团队 |
| Q6 | BFF 要不要认证？API 版本前缀 `/api/v1`？ | 原型的 `modelFeedback.ts` 里已经使用了 `/api/v1/...` | 你 / 团队 |
| Q7 | `days_in_shelter` 用哪个时区、哪个"今天"计算？ | 训练数据用 `America/Chicago`（`furcast_data.py` 中 `TZ`）；建议 BFF 统一按 America/Chicago 的日历日计算 `floor(今天 − intake_date)`，并且 `intake_month` 也从 `intake_date` 按同一时区计算。是否需要支持入所时间（不只是日期）？ | 你 |
| Q8 | 类别字段未知时发 `null` 还是 `"__MISSING__"`？ | 文档说发 `null`；训练用的是 `"__MISSING__"`（Cox 有这个类别）。两者编码可能不同（D2） | 模型负责人 |
| Q9 | 不在训练队列中的动物（物种不是 Cat/Dog、Euthanasia Request、DOA）怎么处理？ | 建议 BFF 不调用，返回 `not_available`，并说明原因 | 你 |
| Q10 | 原型中没有模型支撑的功能保留哪些？ | 建议卡片、操作记录、"Feature on homepage"、疫苗/性格等档案字段、AI 描述生成 | 你 |
| Q11 | `my-app/` 还未被 git 跟踪；Milestone 1 mock-up PNG 在工作区被删除，旧 HTML 移到了 `previous_demo_html/` | mock-up 要恢复到某个位置（例如 `docs/ms4/mockups/`）作为对照吗？`my-app/` 是否按现在的路径提交？ | 你 |
| Q12 | 分支 | 计划书建议 `ms4-frontend`；当前已在 `ms4-FE`（不是 main）。直接在 `ms4-FE` 上继续？ | 你 |
| Q13 | `lgbm` 预处理器的类别列表（在 GCS 上，本地没有） | 需要的话我可以在获得许可后用 `gcloud storage cp` 下载 `schema.json` 来读取（只读） | 你 |
| Q14 | 仓库现有的 2 个 lint 错误要在 Phase 3 顺手修吗？ | `usePersistentState.ts:15`、`publishAnimal.ts:61` | 你 |
