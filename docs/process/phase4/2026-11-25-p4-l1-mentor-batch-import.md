# P4-L1 首批真实导师数据细化、受控入库与检索验收记录（Issue #85）

- 日期：2026-11-25
- 关联：Issue #85（`[P4-L1] 首批真实导师数据完善、入库与检索验收`）
- 批次标识：`p4-l1-20261125`（`mentors.created_by = 'batch:p4-l1-20261125'`；定稿批次清单已归档于 `backend/data/batches/p4-l1-20261125/manifest.json`）
- 相关规范与决策：`GLOSSARY.md`、`docs/adr/0001-zero-ddl-controlled-batch-import.md`、`docs/adr/0002-evidenced-hybrid-mentor-extraction.md`、`docs/spec/phase4/mentor_batch_guide.md`、`docs/spec/database_schema.md`（v1.1）

---

## 1. 首批范围与准入规则

本次候选池覆盖八大院系公开师资与研究生导师目录（计算机学院、智能学院、电子学院、集成电路学院、软件与微电子学院、数学科学学院、未来技术学院、前沿交叉学科研究院），共 **975 条目录记录**，经姓名清洗与跨院系强身份链接归并后为 **894 位自然人**。

准入硬门槛（严进宽出，不编造任何缺省值）：
1. **相关性闸门**：公开来源正文具有明确的 CS / DS / EE / AI 或相关交叉学科（计算生物、医学成像、光电子、统计学习等）客观依据；
2. **必填客观字段齐全**：姓名（`name`）、院系（`college`）、有原文证据的学术职称（`title`）齐全；
3. **权威来源可追溯**：具备北大院系/研究机构官网条目页（`entry_url`）或经多重身份核验的北大个人主页作为 `source_url`；
4. **标准研究方向可映射**：至少命中 `backend/app/data/directions.py` 规定的 14 个标准研究方向中的 1 项；
5. **客观性过滤**：剔除主观褒贬评价词、页脚版权/导航噪声与无原文片段支撑的模型输出。

### 批次漏斗与未入库原因对账

| 统计项 | 数量 | 说明 |
| --- | ---: | --- |
| 原始目录记录 | 975 | 八院系官方目录快照 |
| 归并后自然人 | 894 | 跨院系兼聘与招生依托合并（81 条跨院重复合并） |
| **首批合格入库（`ready_count`）** | **476** | 满足全部必填约束、14 方向枚举与来源校验（首次导出 481 人；将学术任职从研究课题剥离后精准收敛为 476 人） |
| 未入库暂缓（`excluded_count`） | 418 | 明细全部保留在 `manifest.json` 的 `excluded` 列表 |
| — 其中 `missing_title` | 247 | 主要为前沿交叉未公开列明职称的页面（131）及软微仅列名无详情页的校外/跨院导师（103） |
| — 其中 `gate_rejected` | 91 | 纯基础数学（62）及其他非 CS/DS/EE/AI 方向教师 |
| — 其中 `unmapped_direction` | 74 | 页面仅含行政/课程信息，缺乏可映射到 14 个标准方向的研究描述 |
| — 其中 `missing_source_url` | 1 | 无可访问的北大官方条目或核验主页 |

在合格入库的 **481 位真实导师**中：
- 含公开电子邮箱：**440 人（91.5%）**（通过 `[at]/at` 反混淆与图片邮箱识别补齐）；
- 含代表性论文：**252 人（52.4%）**；
- 含细化科研课题/项目（`topics`）：**164 人**；
- 含独立个人/课题组主页（`homepage_url`，严格剥离院系官网内页）：**161 人**。

### 按标准研究方向分布（多选，共覆盖全部 14 个方向）

| 标准研究方向 | 导师数 | 标准研究方向 | 导师数 |
| --- | ---: | --- | ---: |
| 人工智能 | 199 | 信号处理 | 44 |
| 信息、数据、网络与通信科学 | 167 | 程序设计系统 | 41 |
| 集成电路 | 165 | 计算机体系结构与工程 | 33 |
| 生物系统与计算生物学 | 94 | 数据库管理系统 | 31 |
| 理论 | 59 | 安全 | 21 |
| 控制、智能系统与机器人 | 54 | 人机交互 | 17 |
| 操作系统与网络 | 45 | 计算机图形学 | 17 |

---

## 2. 字段映射与去重规则

### 2.1 采集产出 → `mentors` 表字段映射（零 DDL 变更）

| 数据库列 | 采集/细化来源与组装规则 | 校验边界 |
| --- | --- | --- |
| `name` | `clean_person_name` 去除汉字内空格（如 `严 伟 → 严伟`）、末尾句点及粘连头衔（保留拉丁姓名空格） | 非空，`≤ 100` 字 |
| `title` | 优先取 `职称` 键值/表格行，回退匹配姓名邻近行与简介首句现任学术头衔 | 非空，`≤ 50` 字 |
| `college` | 主任职院系优先；跨院兼聘或软微等招生依托拼为 `主任职院系（兼XX / XX招生依托）`，前后端包含匹配均可命中 | 非空，`≤ 100` 字 |
| `major` | 研究所 / 所在系 / 教研室 / 中心 | `≤ 100` 字，缺省 `""` |
| `research_directions` | `directions_map.py` 双语词典加权匹配 + 原文子串校验的受限模型标准方向 | 非空数组，子集于 14 标准方向 |
| `topics` | 科研项目、基金课题及编号研究子方向（剥离前导重复序号，严格排除学术任职与课程） | 单项 `≤ 200` 字，最多 10 项 |
| `tags` | 清洗后的细粒度原始研究方向词 + 兼聘/招生依托短标签（剔除页脚、电话、网址噪声） | 单项 `≤ 50` 字，最多 12 项 |
| `description` | 客观学术与研究方向简介（自动拼接富文本跨段断句，过滤主观褒贬词）+ 结构化区块 `【学术任职】`、`【讲授课程】`、`【公开信息】`（前端 `MentorDetail.vue` 自动拆分为独立模块展示） | `≤ 2000` 字 |
| `source_url` | 权威院系官网条目页（`entry_url`）；无条目页时仅接受已核验的北大域内主页 | 必填合法 `HttpUrl` |
| `homepage_url` | 仅限外部域名、`faculty/scholar.pku.edu.cn`、`/~user` 个人目录及独立课题组子站；院系 CMS 详情页一律不入此列 | 可空合法 `HttpUrl` |
| `papers` | 优先主页/条目页代表作，次选 OpenAlex 机构匹配论文（最多 10 篇，去除前导 `[1]` 重复编号，保留完整引文不腰斩单词）；无独立链接的论文回退填来源页 URL | `JSONB`（`{title, url}`） |
| `created_by` | 固定格式 `'batch:<batch_id>'`（本批为 `'batch:p4-l1-20261125'`） | 与 `'seed'`、`'user:<UUID>'` 隔离 |

### 2.2 跨院系去重与批次内/跨批次冲突规则

1. **采集归并层（`tools/mentor_agent/merge.py`）**：仅当同名记录共享**强身份链接**（归一化后的 `entry_url`、`homepage_url` 或小写 `email`）时归并为同一自然人；软微无链接招生导师在 `entrances.json` 中存在唯一同名他院师资页时经身份核验后继承 `entry_url` 并自动归并；仅同名无共享强证据者绝不强行合并。
2. **入库幂等与冲突层（`backend/app/db/import_batch.py`）**：
   - 清单内重复 `person_key` 或 `source_url` 自动拦截记入对账账本 `failures`；
   - 同一 `batch:<batch_id>` 重跑按 `source_url`（及同批次 `(name, college)`）原地幂等更新，保持 `mentor_id` 不变，不产生重复 `review_records`；
   - 若其他批次或用户提交已存在相同 `source_url` 或同名同 `homepage_url` 的有效记录，跳过并标记 `conflict_existing_mentor`（附 `existing_mentor_id`）。

---

## 3. 可复用执行方法

完整 CLI 参数见 `backend/README.md` 与 `tools/mentor_agent/README.md`：

```bash
# 1. 本地细化与导出受控批次清单（仓库根目录）
.venv/bin/python -m tools.mentor_agent refine \
  --batch collection_output/enrichment-all \
  --entrances collection_output/entrances-complete/entrances.json \
  --output collection_output/p4-l1-refined \
  --use-llm --workers 24 --delay 0.12 --fetch-timeout 10

.venv/bin/python -m tools.mentor_agent export \
  --batch collection_output/p4-l1-refined \
  --batch-id p4-l1-20261125 \
  --entrances collection_output/entrances-complete/entrances.json \
  --output collection_output/p4-l1-refined/manifest.json

# 2. 受控批次导入 + 隔离虚构种子 + 构建 1024 维向量索引（backend 目录，直接使用仓库归档清单）
cd backend
python -m app.db.import_batch import \
  --manifest data/batches/p4-l1-20261125/manifest.json \
  --batch-id p4-l1-20261125 \
  --withdraw-seed \
  --ledger-out /tmp/p4-l1-import-ledger.json

# 3. 状态核对与按批次回滚
python -m app.db.import_batch status
python -m app.db.import_batch rollback --batch-id p4-l1-20261125 --restore-seed
```

---

## 4. 实库导入、检索与回滚验收结果

验证环境：PostgreSQL 16 + `pgvector`（`mentor_db`，Alembic 迁移至 `20261114_0002` head），向量模型使用阿里云百炼 OpenAI 兼容接口 `text-embedding-v3`（实测返回 `1024` 维，`EMBEDDING_BATCH_SIZE=10`）。

### 4.1 导入、幂等重跑与演示数据隔离结果

| 阶段 | 执行动作 | 结果对账 |
| --- | --- | --- |
| 初始种子 | `python -m app.db.seed` | `seed` 共 13 条（`approved`），`mentors` 总数 13 |
| 首次受控导入 | `import --batch-id p4-l1-20261125 --withdraw-seed` | `inserted=481, updated=0, skipped_conflict=0, invalid_rows=0, seed_withdrawn=13, embedding_ready=481, embedding_failed=0` |
| 状态核对 | `import_batch status` | `batch:p4-l1-20261125`：`approved / ready = 481`；`seed`：`withdrawn / not_applicable = 13`；`mentor_embeddings` 总数 = `481`；访问 `GET /api/mentors/1..13` 全部返回 `404` |
| 幂等重跑 | 再次执行相同 `import` 命令 | `inserted=0, updated=481, seed_withdrawn=0, embedding_ready=481`；主键 ID 与审核记录条数完全不变 |
| 审核流兼容 | `GET /api/review/{id}` 及 `withdraw → restore → approve` | 管理员双凭证正常查看批次审计记录，下架、恢复、重批全链路 200 通过（无本人自审 403 冲突） |
| 按批次回滚演练 | `rollback --batch-id p4-l1-20261125 --restore-seed` | `mentors_deleted=481, review_records_deleted=481, mentor_embeddings_deleted=481, seed_restored=13`；批次数据 0 残留，虚构种子恢复 `200` 可见 |
| 终态重导 | 重新导入 `p4-l1-20261125` 并隔离 `seed` | 恢复为 481 位真实导师 + 481 条 `ready` 语义向量的正式状态 |

### 4.2 公开筛选、详情与真实语义 RAG 抽样核验

1. **公开筛选与详情（`GET /api/mentors` & `GET /api/mentors/{id}`）**：
   - `college=计算机学院&research_direction=人工智能`：返回 **69** 位导师（抽样：仉尚航，`id=96`，详情 `200`，个人主页与官网条目均正常）；
   - `college=集成电路学院&research_direction=集成电路`：返回 **74** 位导师（抽样：于敦山，`id=14`，详情 `200`）；
   - `college=前沿交叉学科研究院&research_direction=生物系统与计算生物学`：返回 **61** 位导师（抽样：何爱彬，`id=300`，`未来技术学院（兼前沿交叉学科研究院）`，详情 `200`）；
   - `college=软件与微电子学院`：返回 **82** 位导师（含本院与跨院招生依托导师，如孙广宇 `id=34`，详情 `200`）。
2. **代表性 AI 对话引用核验（`POST /api/chat` + `text-embedding-v3` 向量召回）**：
   - 查询 1：「我想做大语言模型与自然语言处理方向的科研，请推荐计算机学院或智能学院合适的导师」→ 返回引用 **吴云芳（`/mentors/106`）、王厚峰（`/mentors/151`）、潘亮铭（`/mentors/146`）**，点开详情全部 `200`；
   - 查询 2：「我对集成电路设计自动化（EDA）和芯片硬件加速感兴趣，北大有哪些相关导师？」→ 返回引用 **郭冠男（`/mentors/83`）、林亦波（`/mentors/52`）、崔莹莹（`/mentors/39`）**，点开详情全部 `200`；
   - 查询 3：「我想了解无线网络与移动计算方向的导师和研究内容」→ 返回引用 **郭耀（`/mentors/190`）、马猛（`/mentors/294`）、李斗（`/mentors/255`）**，点开详情全部 `200`。

### 4.3 自动化测试覆盖

- 采集、细化与导出套件（`.venv/bin/python -m unittest discover -s tests -t .`）：**143 passed, 1 skipped**（覆盖姓名清洗、URL 分层、混淆邮箱提取、小标题/表格抽取、学术任职与课程拆分、原文子串模型校验、14 方向映射、跨院归并与 `pipeline/refine/export` CLI）。
- 后端全量测试套件（`backend/.venv/bin/pytest backend/tests`）：**168 passed**（其中 `tests/test_import_batch.py` 新增 **16** 项离线与实库测试，覆盖异常行容错、批次内与跨批次冲突、`approved/pending` 双模式、种子隔离恢复、向量分块失败重试、RAG 引用与级联回滚）。
- 前端类型校验（`cd frontend && npm run type-check`）：**0 errors**。

---

## 5. AI 辅助开发与人工评审修正记录（供 P4-Q1 归档）

本任务采用「主控 Agent 契约编排 + 双路 `codex exec` 并行实现隔离模块 + 人工实机审查修订」流程，保留三处典型评审修正案例：

1. **原案缺口 1（页脚噪声混入标签 & 集成电路主页漏识）**：初版规则抽取在前沿交叉（BIOPIC 等页面）未及时截断 `研究方向` 区块，导致页脚电话/地址落入 `tags`；同时集成电路学院采用 `课题组网站：` 标签而非 `个人主页：`，导致 31 个真实课题组主页混入原始方向文本。**评审修订**：扩充区块终止词与标签噪声正则，并将 `课题组网站：` 链接提升为 `T2` 级验证个人主页，独立主页数由 139 提升至 161，噪声标签清零。
2. **原案缺口 2（宽泛关键词导致跨学科误映射）**：初版 14 方向词典以裸词 `安全` 匹配，将碳中和/国际关系领域的「气候安全」误映射至计算机「安全」方向。**评审修订**：收紧为 `网络安全 / 信息安全 / 系统安全 / 硬件安全 / 密码 / 隐私计算` 等精确专业词组，消除跨学科假阳性。
3. **原案缺口 3（详情页「主要学术任职」混入「研究课题」及引文腰斩）**：实机浏览 `/mentors/96`（仉尚航）时人工走查发现，`主要学术任职` 紧跟在 `主要科研项目` 后被一并归入 `<ol>` 研究课题列表，且自带序号造成 `1. 1.` 重复、代表作在 200 字符处切断英文单词、CMS 富文本段内换行导致简介断在 `(Robot`。**评审修订**：在抽取器新增 `academic_services` 与 `courses` 独立分类并拼接未闭合括号段落，导出为结构化标记块，前端 `MentorDetail.vue` 自动拆分为独立的「学术任职与兼职」「讲授课程」模块展示，解除代表作 200 字硬截断并补齐单测回归验证。

