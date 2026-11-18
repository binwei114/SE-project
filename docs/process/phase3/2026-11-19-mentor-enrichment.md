# 导师信息采集与资料补全工具（Issue #85）

- 日期：2026-11-19
- 关联：Issue #85（导师库替换为真实导师信息）
- 交付形态：本地 Python 工具，输出待复核候选批次，不连数据库、不改演示库
- 状态：工具可用，20 人验证批次与 975 条全量粗跑均已完成；**独立人工复核尚未进行**

## 1. 做了什么

围绕"把虚构导师库换成真实数据"这件事，做了两个工具，它们在同一个仓库、共用证据格式：

| 工具 | 入口 | 作用 |
| --- | --- | --- |
| 采集器 | `tools/mentor_collector/` | 按**站点**适配：从院系目录分页发现教师，抓个人页、招生页、论文页，抽字段、留证据、生成复核报告 |
| 补全 agent | `tools/mentor_agent/` | 按**人物**驱动：输入姓名／学院／官网条目，补研究方向、个人主页、论文集、联系方式 |

采集器解决"人找到了、页面结构各异"；补全 agent 解决"人有名字但没资料"——975 条目录记录里有 182 条压根没有个人页链接。

## 2. 数据与来源

输入是八个院系的官方师资目录快照（`collection_output/entrances-complete/entrances.json`，
975 条目录记录），由采集器的 `entrances` 子命令从官网遍历得到。

来源按可信度分层，每条记录都保留来源层级：

| 层 | 来源 | 用途 |
| --- | --- | --- |
| T1 | 院系官网条目页 | 身份、职称的权威来源 |
| T2 | 官网明确标注为"个人主页"的链接 | 个人主页 |
| T3 | 搜索发现并经身份验证的页面 | 个人主页（需至少两条独立证据） |
| T4 | 学术索引（OpenAlex／DBLP／arXiv） | 仅论文 |

**搜索结果是线索，不是事实**：模型或搜索接口给出的每个地址，都必须本地真实抓取成功、
且页面确实包含此人信息，才会写入字段。

## 3. 关键设计

**确定性骨架 + 受限回退。** 每个人走同一套固定步骤（抓条目页 → 规则抽取 → 主页发现 →
论文补全 → 落盘），只有三个**由规则判定**的触发点（主页缺失、内容读不出、字段冲突）才开启
有步数上限的模型决策循环。规则负责"要不要深挖"，模型只负责"怎么挖"。

**访问阶梯**：静态请求 → Playwright 渲染取 DOM → 正文容器截图交多模态识别 → 人工清单。
每次升级都记录原因。不截全页，避免把导航噪声读进字段。

**搜索可插拔**：`SearchProvider` 只约定 `{url, title, snippet}`，已实现博查 API、自建
SearXNG、模型内置搜索三种适配器。换搜索不影响抓取与证据规则。

**字段语义**：官网条目（`entry_url`）与个人主页（`homepage_url`）是两个字段；
任职单位与招生依托单位分开记录（`unit_role`）；论文按来源分 `papers_from_homepage` 与
`papers_from_index` 两层，不合并成"论文总数"。

## 4. 结果

### 20 人验证批次

| 指标 | 结果 |
| --- | --- |
| 目录记录 → 自然人 | 20 → 18（两组跨院系重复由共享邮箱合并） |
| 有官网页者主页命中 | 14/16（87.5%） |
| 无链接者主页命中 | 2/4 |
| 邮箱覆盖 | 14/20（70%） |
| 无需人工介入 | 17/20（85%） |

![20 人批次预览](evidence/mentor-enrichment/preview-20.png)

### 975 条全量粗跑（70 分钟）

| 项 | 数量 |
| --- | ---: |
| 目录记录 → 自然人 | 975 → 910 |
| 已完成 / 闸门拦截 / 待人工 / 空 | 742 / 118 / 101 / 14 |
| 个人主页 | 567 |
| 邮箱 | 583 |
| 论文（页面来源） | 2,227 篇 |

![全量批次预览](evidence/mentor-enrichment/preview-975.png)

分学院差异很大：智能学院 36/36 全成、主页邮箱双 100%；前沿交叉邮箱 253/254；
集成电路邮箱 90/91 但主页只有 20/91；电子学院邮箱仅 14/84。

**成本**：博查 1,247 次查询（目录价 ¥44.9，用完 1000 次免费额度后实付 ¥8.9），
模型调用 182 次（全部是图片邮箱识别）< ¥0.1。查询结果落盘缓存，重跑不再产生费用。

## 5. 过程中发现并修复的问题

这些问题都是接入真实搜索后才暴露的，共同点是"有证据的错值"比"没有值"更危险：

1. **搜索接口不返回 URL**：模型内置搜索只给网页文本，要求它"给出主页地址"时会按格式编造
   （`www.cs.pku.edu.cn/teacher/wangtengjiao` 这类地址从未存在）。改成"只输出原文出现过的
   链接"后编造消失，但召回也归零——这是必须换结构化搜索接口的原因。
2. **名录页冒充个人主页**：`ss.pku.edu.cn/sztd/index.htm`（师资队伍列表）含姓名，凑够两条
   证据就能通过。现在按标题关键词拒收。
3. **新闻页、招聘页混进来**：只要求"姓名出现在页面上"时，新闻稿和人才招聘公告都会通过。
   现在要求姓名出现在 `<title>` 或一级标题，且页面至少含两个资料页标记。
4. **同一人多页时选了子页面**：`faculty.pku.edu.cn` 会返回"授课信息""科研项目"等子页。
   现在验证全部候选后按"标题命中 → 路径最浅 → URL 最短"挑。
5. **页脚管理员邮箱被当成教师邮箱**：全量污染 13 条（全部在软微）。现在排除
   `webmaster/admin/postmaster/...` 并优先取"电子邮箱："标签后面那个。
6. **图片邮箱被丢弃**：`restore_images` 把 `@` 图片替换成文字后，抽取仍在用替换前的页面
   文本。已改为替换后重新取文本。
7. **招生名录被当成师资名录**：软微 201 条来自"电子信息博士""工程管理硕士"等招生栏目，
   201 人中有 76 人同时出现在其他学院的师资名录里（例如校长龚旗煌只出现在软微的招生目录）。
   现在按目录分类标记 `unit_role`，界面显示为「招生依托单位」而不是「任职单位」。

![招生依托单位标注](evidence/mentor-enrichment/card-unit-role.png)

## 6. 已知限制

- **个人主页来源仍以官方资料页为主**：567 个"主页"里，真正的外部个人主页只有 139 个
  （外部域名 87 + 教师主页平台 52），其余是院系官方资料页。按字段定义它们应归入
  `entry_url` 而非 `homepage_url`，这个拆分尚未完成。
- **软微 167 条无个人页链接的记录**是最大缺口：89 条待人工全部集中在这里。搜索引擎解决
  不了，需要从学院自己的教师列表页补入口。
- **部分校内站点证书链不完整**（如 `ir.pku.edu.cn` 只发叶子证书），Python 严格校验失败，
  浏览器会走 AIA 补链。按规范不关闭 TLS 校验，只能留给人工。
- **英文名回退实测无效**：从 276 条无主页记录随机取 20 条，英文查询新增主页 0 条；
  候选几乎都是他校同名者。语言不是杠杆，候选质量才是。
- **独立人工复核未做**：913 人的字段与来源需要组员逐条核对，机器结果不能充当复核人。

## 7. 依赖的 API 平台（都可替换）

工具本身不绑定任何一家服务，只有两个外部依赖，都通过 `.env` 配置：

| 用途 | 当前使用 | 环境变量 | 能不能换 |
| --- | --- | --- | --- |
| 模型（图片邮箱识别、截图 OCR） | 千问兼容接口，`qwen3.5-flash` | `API_KEY`、`QWEN_URL`、`QWEN_MODEL` | 任何 OpenAI 兼容服务，改三行配置即可 |
| 搜索（发现个人主页） | 博查 Web Search API | `BOCHA_KEY` | 自建 SearXNG、模型内置搜索，或自己写适配器 |

**模型只做一件重活**：识别邮箱里被换成图片的 `@`、以及渲染后仍读不出的正文截图。
字段抽取全部是正则与 CSS 选择器，不烧模型。975 条全量只用了 182 次模型调用。

**搜索是可插拔的**。`tools/mentor_agent/search_providers.py` 里只约定
`search(query, limit) -> [{url, title, snippet}]`，已实现三种：

| 供应商 | 配置 | 特点 |
| --- | --- | --- |
| 博查 | `SEARCH_PROVIDER=bocha` + `BOCHA_KEY` | 返回结构化 URL，最稳；¥0.036/次，新用户 1000 次免费 |
| SearXNG | `SEARCH_PROVIDER=searxng` + `SEARCH_URL` | 自建免费，但免费引擎容易被限流，需要自己开 JSON 输出 |
| 模型内置 | `SEARCH_PROVIDER=qwen` | 只给网页文本不给 URL，覆盖差，仅作保底 |

接入新的搜索服务只要继承 `SearchProvider` 实现 `search()`，在 `build()` 里注册，
再在 CLI 的 `--search` 选项加上名字；抓取、验证、证据规则完全不用动。

## 8. 部署与运行

推荐 Python 3.11（3.8 也能跑基础功能，但 Playwright 与 PyMuPDF 的可选依赖装不上）。

```sh
# 1. 依赖
python3.11 -m venv .venv
.venv/bin/python -m pip install -r tools/mentor_collector/requirements.txt
.venv/bin/python -m pip install pypinyin                      # 英文名回退（可选）
.venv/bin/python -m pip install -r tools/mentor_collector/requirements-optional.txt
.venv/bin/python -m playwright install chromium               # 渲染回退（可选）

# 2. 配置：复制示例后填入自己的 key，.env 已被忽略，不会入库
cp .env.example .env

# 3. 全量批次
python -m tools.mentor_agent.sample \
  --entrances collection_output/entrances-complete/entrances.json \
  --output tools/mentor_agent/samples.all.json --all

python -m tools.mentor_agent run \
  --samples tools/mentor_agent/samples.all.json \
  --output collection_output/enrichment-all \
  --workers 16 --max-candidates 2 --search bocha --no-openalex

# 4. 结果渲染成可复核的 HTML（自包含，双击即开）
python -m tools.mentor_agent preview --batch collection_output/enrichment-all

# 5. 测试
python -m unittest discover -s tests -t .
```

产出结构：

```
<批次>/
├── people/<学院>__<姓名>.json   # 每人一个原子结果，可单独复核、可断点续跑
├── evidence/                    # 图片等原始材料
├── search_cache.json            # 查询缓存，重跑不重复计费
├── index.json                   # 批次索引与归并结果
├── report.md                    # 复核报告：人物表、待人工、未采信候选
├── acceptance.json              # 6 条硬门槛 + 软指标
└── preview.html                 # 可视化复核页
```

975 条在 16 并发下约 70 分钟跑完；中断后重跑会自动跳过已完成的人，
`--retry-failed` 只重跑失败或空白的人，`--retry-network` 只重跑网络类失败的人。
