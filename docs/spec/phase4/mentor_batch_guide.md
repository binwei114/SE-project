# 导师数据采集、批次文件格式与入库展示指南（P4-L1 / PR #113）

> 本文档面向团队开发、联调测试与课程演示，集中说明：
> 1. **不跑爬虫时**，如何直接用仓库自带的定稿清单导入数据库、运行测试与展示页面；
> 2. 仓库内**哪些文件受 Git 跟踪、哪些在 `.gitignore` 中忽略**及其原因；
> 3. 采集 → 细化 → 导出 → 入库全链路的**各类 JSON 文件格式（Schema）与前端详情页展示协议**；
> 4. 当本地没有 `/collection_output/` 等被忽略目录时，**如何从零构建中间产物、静态预览页与批次清单**。

---

## 1. 开箱即用：导入、测试与展示指南（无需运行爬虫）

PR 已将定稿的首批八院系真实导师清单归档至受版本控制的 `backend/data/batches/p4-l1-20261125/manifest.json`（476 位合格导师 + 418 条暂缓记录）。拉取代码后无需安装爬虫或配置搜索 Key，即可直接完成校验、入库与前后端演示。

### 1.1 离线校验清单（零外部依赖）

在 `backend/` 目录下执行，不连接 PostgreSQL、不调用任何模型 API，直接校验必填字段、14 个标准方向枚举、URL 合法性与批次内去重：

```bash
cd backend
python -m app.db.import_batch import \
  --manifest data/batches/p4-l1-20261125/manifest.json \
  --dry-run --offline
```

期望输出末尾 `counts` 为 `manifest_items: 476, inserted: 476, invalid_rows: 0` 且 `"failures": []`。

### 1.2 导入 PostgreSQL 数据库（支持无 Key 模式与真实向量模式）

前置：PostgreSQL 16 + `pgvector` 已启动，且已在 `backend/` 下执行过 `python -m alembic upgrade head`（确保 `backend/.env` 中 `USE_SEED_DATA=false`）。

- **方式 A：本地联调 / 无外部 Embedding Key（最快，推荐队友测试用）**
  使用 `EMBEDDING_PROVIDER=mock` 生成确定性本地向量（或设 `EMBEDDING_PROVIDER=none` 跳过向量走关键词检索）：
  ```bash
  cd backend
  EMBEDDING_PROVIDER=mock python -m app.db.import_batch import \
    --manifest data/batches/p4-l1-20261125/manifest.json \
    --batch-id p4-l1-20261125 \
    --withdraw-seed
  ```
- **方式 B：正式演示 / 真实 1024 维语义向量召回**
  在 `backend/.env` 配置 `EMBEDDING_PROVIDER=openai` 及兼容接口参数（如阿里云百炼 `text-embedding-v3`，建议设 `EMBEDDING_BATCH_SIZE=10`）：
  ```bash
  cd backend
  EMBEDDING_BATCH_SIZE=10 python -m app.db.import_batch import \
    --manifest data/batches/p4-l1-20261125/manifest.json \
    --batch-id p4-l1-20261125 \
    --withdraw-seed \
    --ledger-out /tmp/p4-l1-import-ledger.json
  ```
- **方式 C：待审模式导入（供 `/admin/review` 管理员审核后台联调）**
  将 `--mode pending` 传入即可把条目置为 `pending` 状态（不建向量、不公开）：
  ```bash
  python -m app.db.import_batch import \
    --manifest data/batches/p4-l1-20261125/manifest.json \
    --batch-id p4-l1-pending-demo \
    --mode pending
  ```

### 1.3 状态核对与一键级联回滚

```bash
cd backend

# 按来源（batch:<id> / seed / user:*）分组查看 mentors 状态与向量索引总数
python -m app.db.import_batch status

# 按批次回滚：级联删除该批次的 mentors / review_records / mentor_embeddings，并恢复 13 条虚构种子
python -m app.db.import_batch rollback \
  --batch-id p4-l1-20261125 \
  --restore-seed
```

### 1.4 前后端展示路径与看点

启动后端（`cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`）与前端（`cd frontend && npm run dev`）后，可按以下四步演示：

1. **导师库多维筛选（`/mentors`）**
   - 切换院系（如 `计算机学院`、`集成电路学院`、`软件与微电子学院`）并组合 14 个标准研究方向（如 `人工智能`、`集成电路`）。
   - **跨院兼聘与招生依托展示**：`college` 字段形如 `计算机学院（兼软件与微电子学院招生依托）`，筛选主聘院系或招生依托院系均可命中。
2. **导师详情页模块化拆分展示（`/mentors/:id`）**
   - 打开任意含丰富信息的导师详情页，前端 `frontend/mentors/MentorDetail.vue` 会自动将结构化 `description` 拆分为独立区块：
     - **关于导师**：清洗后的纯客观学术简介（无主观褒贬词）；
     - **研究课题**：有序列表展示科研项目/基金课题（已剥离重复前导序号）；
     - **学术任职与兼职**（存在 `【学术任职】` 时渲染）：独立无序列表；
     - **讲授课程**（存在 `【讲授课程】` 时渲染）：独立段落；
     - **基本信息与学术主页**：解析 `【公开信息】` 中的键值对（如反混淆后的电子邮箱、办公电话、来源核验），并提供经校验的独立个人/课题组主页外链（`homepage_url`）；
     - **信息来源**：底部展示权威北大官网条目页外链（`source_url`），确保每条记录可溯源。
3. **AI 对话窗口 RAG 导师推荐（`/`，需登录）**
   - 输入自然语言科研诉求（如 *“我想做大语言模型与自然语言处理方向的科研，请推荐计算机学院或智能学院合适的导师”* 或 *“集成电路设计自动化（EDA）与芯片硬件加速方向有哪些导师？”*），验证回答附带知识库内真实导师引用卡片，且点击卡片可跳往对应 `/mentors/:id` 详情页。
4. **采集阶段静态 HTML 可视化页（可选，本地构建批次后生成）**
   - `preview.html`：面向人工复核的双栏证据对照页（展示每人原文片段、采信依据、未采信候选及原因）；
   - `directory.html`：纯静态可搜索、可按院系/方向过滤的离线导师名录总览页。

---

## 2. 目录职责与 `.gitignore` 边界说明

为避免将数十 MB 的原始网页快照、搜索引擎缓存、浏览器内核与本地密钥提交进仓库，项目严格区分**入库资产**与**本地构建/运行目录**：

### 2.1 已纳入 Git 跟踪的核心文件（拉取仓库即有）

| 路径 | 作用 |
| --- | --- |
| `backend/data/batches/p4-l1-20261125/manifest.json` | **定稿批次入库清单**（476 位合格导师 + 418 条暂缓记录 + 证据溯源），供直接导入与测试 |
| `backend/app/db/import_batch.py` | 后端受控批次导入、状态对账与级联回滚 CLI 模块 |
| `frontend/mentors/MentorDetail.vue` | 导师详情页组件（解析结构化 `description` 拆分学术任职/课程/公开信息） |
| `tools/mentor_collector/` | 第一阶段采集器源码及院系目录源配置（`sources.entrances.json`、`sources.pilot.json`、`sources.example.json`） |
| `tools/mentor_agent/` | 第二阶段资料补全、两阶段细化、14 方向映射、去重归并、导出及 HTML 渲染工具 |
| `tools/mentor_agent/samples.enrichment.json` | 20 人代表性验证样本集（覆盖无链接、JS 渲染、图片邮箱、纯英文页、外站主页、跨院重复） |
| `tools/mentor_agent/samples.all.json` | 八院系全量 975 条目录记录生成的标准输入样本集（可直接用于跑 `mentor_agent run`） |
| `.env.example` / `backend/.env.example` | 采集工具与后端服务的环境变量模板（不含真实密钥） |

### 2.2 被 `.gitignore` 忽略的路径及重建方式

| `.gitignore` 规则 | 为什么不入库 | 本地缺失时如何处理 / 如何构建 |
| --- | --- | --- |
| `/collection_output/` | 存放抓取过程中的原始 HTML/图片快照（`evidence/`）、975 份单人中间 JSON（`people/`）、搜索缓存与预览 HTML，体积大且属过程产物 | **仅做入库/前后端联调时无需此目录**（直接用 `backend/data/batches/.../manifest.json`）；若需复现抓取或生成 `preview.html`，按本文 **§4** 命令一键生成 |
| `.playwright-browsers/` | Playwright 下载的 Chromium 浏览器二进制（数百 MB，平台相关） | 默认抓取不依赖；仅当启用 `--browser` 渲染动态 JS 页面时执行 `.venv/bin/python -m playwright install chromium` |
| `.searxng/` | 本地自建 SearXNG 元搜索引擎容器配置与运行态 | 可选组件；可使用博查 API（`SEARCH_PROVIDER=bocha`）、离线模式（`--search none`）或按 `docs/mentor_search_provider.md` 启动 SearXNG |
| `.env` / `*.env` | 存放模型 API Key、搜索 Key、数据库连接串、`ADMIN_TOKEN` 等敏感凭据 | 根目录采集：`cp .env.example .env`；后端服务：`cp backend/.env.example backend/.env`，按需填入本机配置 |
| `.venv/` / `venv/` | 本地 Python 虚拟环境 | 根目录：`python3 -m venv .venv && .venv/bin/pip install -r tools/mentor_collector/requirements.txt`；后端见 `backend/requirements.txt` |
| `*.log` | 服务与脚本运行日志 | 运行时自动生成，无需手动创建 |

---

## 3. 全链路数据流与各类文件格式规范（Schema 速查）

```mermaid
flowchart LR
  S["sources.*.json<br/>(院系目录选择器配置)"] -->|"mentor_collector.entrances"| E["entrances.json<br/>(八院系师资入口快照)"]
  E -->|"mentor_agent sample --all"| SA["samples.all.json<br/>(待补全人物样本清单)"]
  SA -->|"mentor_agent run + refine"| B["collection_output/&lt;batch&gt;/<br/>people/*.json + index.json"]
  B -->|"mentor_agent preview / directory"| H["preview.html / directory.html<br/>(本地可视化复核与名录)"]
  B -->|"mentor_agent export"| M["manifest.json<br/>(归档至 backend/data/batches/)"]
  M -->|"app.db.import_batch"| DB[("PostgreSQL 16 + pgvector<br/>mentors / review_records / embeddings")]
  DB -->|"导出对账"| L["ledger.json<br/>(导入/回滚对账账本)"]
```

### 3.1 院系目录源配置：`tools/mentor_collector/sources.entrances.json`

定义各院系公开师资列表页 URL 与 DOM CSS 选择器，供入口遍历器使用：

```json
{
  "scope": "PRD 八院系公开在职师资入口；本轮不按研究方向筛选，不推断招生资格。",
  "sources": [
    {
      "college_id": "computer",
      "unit": "计算机学院",
      "url": "https://cs.pku.edu.cn/szdw/jyxl/amz/ALL.htm",
      "category_path": ["教研系列"],
      "person_selector": ".list15s > li > a",
      "max_pages": 100,
      "name_selector": "h3 big",
      "pagination_selector": ".p_next a"
    }
  ]
}
```

### 3.2 八院系目录入口快照：`entrances.json`

由 `tools.mentor_collector.entrances` 产出（默认写至 `collection_output/entrances-complete/entrances.json`），记录院系内按姓名聚合的原始官网入口与目录快照哈希：

```json
{
  "collected_at": "2026-11-18T12:04:18.871407+00:00",
  "scope": "PRD 八院系公开在职师资入口；本轮不按研究方向筛选，不推断招生资格。",
  "entries": [
    {
      "id": "45750b6c38d6ed7357be",
      "name": "边凯归",
      "college_id": "computer",
      "unit": "计算机学院",
      "profile_urls": ["https://cs.pku.edu.cn/info/1061/1602.htm"],
      "directories": [
        {
          "url": "https://cs.pku.edu.cn/szdw/jyxl/amz/ALL.htm",
          "category_path": ["教研系列"],
          "artifact": "evidence/e35ba43963809f3bfb5ed915c6727ba0d34e2f0558b5e09ddd2d34ad823e34c9.html"
        }
      ]
    }
  ]
}
```

### 3.3 待补全人物样本清单：`tools/mentor_agent/samples.*.json`

`mentor_agent run` 的输入文件（仓库已内置 `samples.enrichment.json` 与 `samples.all.json`）：

```json
{
  "schema_version": 1,
  "scope": "八院系全量目录记录",
  "source": "collection_output/entrances-complete/entrances.json",
  "people": [
    {
      "sample_id": "computer/边凯归",
      "entrance_id": "45750b6c38d6ed7357be",
      "name": "边凯归",
      "college_id": "computer",
      "unit": "计算机学院",
      "entry_urls": ["https://cs.pku.edu.cn/info/1061/1602.htm"],
      "directories": [{ "url": "...", "category_path": ["教研系列"], "artifact": "evidence/..." }]
    }
  ]
}
```

### 3.4 单人原子证据与批次索引：`<batch>/people/<college_id>__<name>.json` & `index.json`

在 `collection_output/<batch>/` 下，每位候选人独立存为一个原子 JSON，便于增量断点续跑（`resume`）和单人复核：

- **单人文件关键字段**：
  - 身份与单位：`sample_id`、`entrance_id`、`name`、`raw_name`、`unit`、`unit_role`（`employer` 主聘单位 / `host` 招生依托单位）、`employer_unit`、`entry_url`；
  - 准入状态：`status`（`done` / `empty` / `manual` / `skipped`）、`gate`（相关性闸门结论、原文 `quote` 与命中专业词 `terms`）；
  - 带证据业务字段：`title`、`major`、`research_directions`（原始细粒度方向）、`standard_directions`（映射后的 14 个标准方向）、`topics`（科研课题）、`academic_services`（学术任职）、`courses`（讲授课程）、`description`、`email`、`phone`、`office`；
  - 外链与论文：`homepage`（含分级 `tier` 与核验依据 `evidence`）、`homepage_candidates`、`papers_from_homepage`、`papers_from_index`；
  - 审计与异常：`failures`、`traces`、`model_calls`、`model_usage`。
- **`index.json` 关键字段**：`schema_version`、`generated_at`、`sample_count`、`status_counts`、`model_calls`、`people`（摘要列表）、`merge`（跨院系强身份链接归并结果）。

### 3.5 受控批次入库清单契约：`manifest.json`（核心交接格式）

由 `tools.mentor_agent export` 生成并归档至 `backend/data/batches/<batch_id>/manifest.json`，是采集工具与后端 `app.db.import_batch` 之间的**唯一数据契约**：

```json
{
  "schema_version": 1,
  "batch_id": "p4-l1-20261125",
  "generated_at": "2026-11-25T05:49:40+00:00",
  "scope": "八院系全量目录记录（粗跑）；按目录记录计数，含跨院系重复",
  "summary": {
    "source_records": 975,
    "natural_people": 894,
    "ready_count": 476,
    "excluded_count": 418,
    "excluded_reasons": {
      "missing_title": 247,
      "gate_rejected": 91,
      "unmapped_direction": 79,
      "missing_source_url": 1
    },
    "by_college": { "计算机学院": 84 },
    "by_direction": { "人工智能": 196 }
  },
  "items": [
    {
      "person_key": "computer/仉尚航",
      "sample_ids": ["computer/仉尚航"],
      "name": "仉尚航",
      "title": "助理教授",
      "college": "计算机学院",
      "major": "视频与视觉技术研究所",
      "research_directions": ["人工智能", "控制、智能系统与机器人"],
      "topics": ["自主意识学习，国家自然科学基金委员会专项项目"],
      "description": "客观学术简介正文...\n\n【学术任职】\n国际期刊编委...\n\n【讲授课程】\n计算机视觉导论\n\n【公开信息】电子邮箱：xxx@pku.edu.cn；来源核验：北大官方条目",
      "source_url": "https://cs.pku.edu.cn/info/1086/1735.htm",
      "homepage_url": "https://pkuhmi.com/lab",
      "papers": [
        { "title": "Paper Title", "url": "https://cs.pku.edu.cn/info/1086/1735.htm" }
      ],
      "tags": ["开放世界机器学习", "具身智能"],
      "provenance": [
        {
          "sample_id": "computer/仉尚航",
          "unit": "计算机学院",
          "unit_role": "employer",
          "entry_url": "https://cs.pku.edu.cn/info/1086/1735.htm",
          "gate": { "status": "pass", "quote": "...", "terms": ["人工智能"] }
        }
      ]
    }
  ],
  "excluded": [
    {
      "person_key": "circuits/何进",
      "sample_ids": ["circuits/何进"],
      "name": "何进",
      "unit": "集成电路学院",
      "reason": "unmapped_direction",
      "detail": "缺少可归入标准目录的研究方向",
      "source_url": "https://ic.pku.edu.cn/szdw/zzjs/jcdlxjzzjsyjzx1/hj/index.htm"
    }
  ]
}
```

#### `items[]` 字段校验规则与前后端展示映射

| 字段 | 类型与必填 | 后端入库校验规则（`validate_manifest_item`） | 前端展示位置 |
| --- | --- | --- | --- |
| `person_key` | `string` 必填 | 非空白且批次内唯一（仅用于对账，不落业务列） | 不展示 |
| `name` | `string` 必填 | 去首尾空白后 `1..100` 字，不含 `\x00` | 列表卡片标题、详情页左侧档案名 |
| `title` | `string` 必填 | `1..50` 字（无原文依据者进入 `excluded.missing_title`） | 列表卡片副标题、详情页院系旁 |
| `college` | `string` 必填 | `1..100` 字；跨院兼聘拼为 `主院系（兼XX / XX招生依托）` | 院系筛选匹配、卡片与详情页头部 |
| `major` | `string` 选填 | `0..100` 字，默认 `""` | 详情页「基本信息 → 专业」 |
| `research_directions` | `string[]` 必填 | 非空，且每项必须属于 `backend/app/data/directions.py` 的 **14 个标准方向** | 方向多选筛选、详情页「研究方向」 |
| `topics` | `string[]` 选填 | 最多 10 项，单项 `≤ 200` 字 | 详情页「研究课题」有序列表 |
| `description` | `string` 选填 | `0..2000` 字；支持内嵌三类可选结构化标记块（见下表） | 详情页自动拆分为 4 个展示区块 |
| `source_url` | `HttpUrl` 必填 | 必须为 `http://` 或 `https://` 合法链接且批次内唯一 | 详情页底部「信息来源」可点击外链 |
| `homepage_url` | `HttpUrl \| null` | 可为 `null` 或合法 `http(s)` 独立个人/课题组主页（不含院系内页） | 详情页「学术主页 ↗」按钮 |
| `papers` | `{title, url}[]` | 标题非空、`url` 为合法 `http(s)` 链接 | 详情页「代表研究」编号列表 |
| `tags` | `string[]` 选填 | 单项 `≤ 50` 字，自由细粒度研究标签 | 详情页标签展示、RAG 检索召回字段 |
| `provenance` | `array/object` | 采集审计元数据，后端忽略不落库 | 供人工抽检与溯源 |

> **`description` 零 DDL 结构化标记协议（`export_batch.py` ↔ `MentorDetail.vue`）**：
> 在不改动冻结 `mentors` 表结构的前提下，导出器将附加客观维度按固定标题拼在 `description` 尾部，`MentorDetail.vue` 按正则 `/\n*【(学术任职|讲授课程|公开信息)】\s*/g` 自动解析拆分：
> - 标记块之前的正文 → 渲染为 **「关于导师」**；
> - `【学术任职】\n条目1\n条目2` → 按行拆分为 **「学术任职与兼职」** 列表；
> - `【讲授课程】\n课程文本` → 渲染为 **「讲授课程」** 段落；
> - `【公开信息】键1：值1；键2：值2`（全角分号 `；` 与全角冒号 `：` 分隔）→ 逐行渲染在 **「基本信息与学术主页」** 中（如电子邮箱、办公电话）。

### 3.6 导入与回滚对账账本：`ledger.json`

执行 `import_batch import` 或 `rollback` 时标准输出（及 `--ledger-out <path>` 文件）的 JSON 格式：

```json
{
  "batch_id": "p4-l1-20261125",
  "actor": "batch:p4-l1-20261125",
  "dry_run": false,
  "database": "postgresql+asyncpg://group6:***@127.0.0.1:55432/mentor_db",
  "embedding_provider": "openai",
  "embedding_model": "text-embedding-v3",
  "mode": "approved",
  "offline": false,
  "counts": {
    "manifest_items": 476,
    "inserted": 476,
    "updated": 0,
    "skipped_conflict": 0,
    "invalid_rows": 0,
    "seed_withdrawn": 13,
    "embedding_ready": 476,
    "embedding_failed": 0,
    "embedding_not_applicable": 0
  },
  "succeeded": [
    {
      "person_key": "circuits/于敦山",
      "mentor_id": 14,
      "name": "于敦山",
      "college": "集成电路学院",
      "status": "approved",
      "embedding_status": "ready",
      "source_url": "https://ic.pku.edu.cn/szdw/zzjs/jcdlsjx1/yds/index.htm",
      "homepage_url": null,
      "action": "inserted"
    }
  ],
  "failures": []
}
```

---

## 4. 当 `.gitignore` 目录不存在时：从零构建完整流程

如果需要在新机器上重跑网页采集、细化抽取或重新生成 `preview.html` / `directory.html` / `manifest.json`，按以下步骤在**仓库根目录**构建。

### 4.1 准备采集虚拟环境与配置

```bash
# 1. 创建根目录虚拟环境并安装采集基础依赖
python3 -m venv .venv
.venv/bin/pip install -r tools/mentor_collector/requirements.txt

# 2. （可选）如需渲染动态 JS 页面或解析 PDF，安装可选依赖与 Chromium（会生成被忽略的浏览器缓存）
.venv/bin/pip install -r tools/mentor_collector/requirements-optional.txt
.venv/bin/python -m playwright install chromium

# 3. 复制根目录采集环境变量模板（仅在启用 LLM 补抽或外部搜索时需要填写）
cp .env.example .env
#   - 仅规则抽取（零 API 费用）：无需填 Key，后续命令加 --no-model --search none
#   - 启用模型与搜索：在 .env 中填入 API_KEY、QWEN_URL 及 BOCHA_KEY（或配置本地 SearXNG，见 docs/mentor_search_provider.md）
```

### 4.2 路线 A（推荐）：直接基于仓库内置样本集构建批次与预览页

仓库已内置 `tools/mentor_agent/samples.enrichment.json`（20 人快速验证集）与 `tools/mentor_agent/samples.all.json`（975 条八院系全量样本），**无需重爬院系目录页即可直接构建 `/collection_output/`**：

```bash
# 1) 快速跑通 20 人验证集（纯规则离线搜索示例，约十余秒完成，自动创建 collection_output/demo-20/）
.venv/bin/python -m tools.mentor_agent run \
  --samples tools/mentor_agent/samples.enrichment.json \
  --output collection_output/demo-20 \
  --no-model --search none --no-openalex --workers 8

# 2) 对批次执行两阶段细化（拆分官网条目/个人主页、提取学术任职与课程、映射 14 标准方向）
#    （如已配置 .env 模型 Key，可将 --no-model 换为 --use-llm）
.venv/bin/python -m tools.mentor_agent refine \
  --batch collection_output/demo-20 \
  --output collection_output/demo-20-refined \
  --workers 8

# 3) 生成本地可视化复核页（preview.html）与可搜索名录页（directory.html）
.venv/bin/python -m tools.mentor_agent preview --batch collection_output/demo-20-refined
.venv/bin/python -m tools.mentor_agent directory --batch collection_output/demo-20-refined
#    用浏览器直接打开 collection_output/demo-20-refined/preview.html 和 directory.html 即可查看

# 4) 导出符合后端入库契约的 manifest.json
.venv/bin/python -m tools.mentor_agent export \
  --batch collection_output/demo-20-refined \
  --batch-id demo-20 \
  --output collection_output/demo-20-refined/manifest.json
```

> 若要重跑八院系全量 975 条记录，只需把第 1 步的 `--samples` 换成 `tools/mentor_agent/samples.all.json`，输出目录换成 `collection_output/enrichment-all` 即可。

### 4.3 路线 B（完全从零）：重新抓取八院系官网目录并跑完整流水线

当院系官网师资名录更新、需要连同目录入口一起刷新时执行：

```bash
# Step 1：遍历八院系官方师资目录，生成 collection_output/entrances-complete/entrances.json
.venv/bin/python -m tools.mentor_collector.entrances \
  --sources tools/mentor_collector/sources.entrances.json \
  --output collection_output/entrances-complete

# Step 2：一键执行「生成全量样本 → 抓取补全 → 跨院归并导出」流水线
.venv/bin/python -m tools.mentor_agent pipeline \
  --entrances collection_output/entrances-complete/entrances.json \
  --output collection_output/p4-l1-raw \
  --batch-id p4-l1-rebuild \
  --workers 16 --search bocha --no-openalex

# Step 3：两阶段证据细化与最终导出
.venv/bin/python -m tools.mentor_agent refine \
  --batch collection_output/p4-l1-raw \
  --entrances collection_output/entrances-complete/entrances.json \
  --output collection_output/p4-l1-refined \
  --use-llm --workers 24 --delay 0.12 --fetch-timeout 10

.venv/bin/python -m tools.mentor_agent export \
  --batch collection_output/p4-l1-refined \
  --batch-id p4-l1-rebuild \
  --entrances collection_output/entrances-complete/entrances.json \
  --output collection_output/p4-l1-refined/manifest.json

# Step 4：离线校验无误后，归档至 backend/data/batches/<batch_id>/manifest.json 纳入版本控制
mkdir -p backend/data/batches/p4-l1-rebuild
cp collection_output/p4-l1-refined/manifest.json backend/data/batches/p4-l1-rebuild/manifest.json
```

---

## 5. 自动化测试与回归验证命令

```bash
# 1. 采集、细化、14 方向映射与批次导出单元测试（不访问公网、不依赖数据库）
.venv/bin/python -m unittest discover -s tests -t .

# 2. 后端受控批次导入测试（含定稿 manifest 离线校验 + PostgreSQL 实库事务/幂等/回滚测试）
cd backend && python -m pytest tests/test_import_batch.py -q

# 3. 前端类型检查（验证 MentorDetail.vue 结构化区块拆分逻辑）
cd frontend && npm run type-check
```
