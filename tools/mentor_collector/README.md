# 本地导师信息采集工具

仅输出待复核候选批次与八院系师资目录快照至本地 `/collection_output/`（被 `.gitignore` 忽略），不连接数据库、不修改演示库。后续两阶段细化、标准方向导出、各类 JSON 格式规范及 `.gitignore` 目录重建步骤详见 [`docs/spec/phase4/mentor_batch_guide.md`](../../docs/spec/phase4/mentor_batch_guide.md)。

## 安装与运行

在项目根目录执行。推荐 Python 3.11+；基础功能也在 Python 3.8 下验证过。

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r tools/mentor_collector/requirements.txt
.venv/bin/python -m tools.mentor_collector collect \
  --sources tools/mentor_collector/sources.example.json \
  --collector wangyubo \
  --limit 20 \
  --output collection_output/batch-001
```

当前工作区已安装基础依赖，可直接执行采集命令。真实配置从根目录 `.env` 的 `API_KEY`、`QWEN_URL` 读取；可选 `QWEN_MODEL`，默认 `qwen3.5-flash`。已有进程环境变量优先于 `.env`；`--env-file` 可指定其他文件，`--model` 优先级最高。Base URL 或完整 `/chat/completions` URL 均可。保留 TLS 校验；自定义受信任 CA 可设置 `SSL_CERT_FILE`。

`--max-model-calls 5` 默认限制每批最多五次实际模型请求，不是费用承诺；重试失败的请求也计入预算。相同模型、格式和图片内容复用转录；使用 `--previous` 可复用上批缓存。`--no-model` 只解析 HTML／替代文本，无法识别的图片保留并标记待核实。采集报告中不包含密钥或请求认证头。

可选依赖（建议 Python 3.11+）：

```sh
.venv/bin/python -m pip install -r tools/mentor_collector/requirements-optional.txt
.venv/bin/python -m playwright install chromium
```

启用 `--browser` 后，仅在检测到空 JavaScript 应用壳时启动 Playwright。缺少浏览器、登录、验证码、robots 拒绝或持续访问失败均进入人工处理清单，不绕过访问限制。正文较多但仍需 JS 的页面可能无法自动识别，需人工核实。PDF 优先读取文字层；无文字层的页面渲染后识别，默认最多三页，超出部分明确进入人工处理。缺少 PyMuPDF 时 PDF 会记录依赖缺失。

## 来源清单

`sources.example.json` 提供已检查页面结构的[计算机学院教研系列目录](https://cs.pku.edu.cn/szdw/jyxl/amz/ALL.htm)。目前只有该单位的适配示例；不是八个单位的全量适配。逐批添加维护者确认的官方来源。`scope` 是声明的目标范围，实际读取范围由 `sources` 决定。

每个来源必填：

| 字段 | 含义 |
| --- | --- |
| `url` | 公开的目录或人物页面 |
| `type` | `directory` 或 `profile` |
| `unit` | 官方目录所属单位；记录为目录证据，不推断招生依托单位 |
| `category_path` | 来源官网原始分类层级数组，顺序有意义 |
| `teacher_selector` | 目录中人物链接的 CSS 选择器；仅 directory 必填 |

按站点配置的可选字段：

| 字段 | 含义 |
| --- | --- |
| `pagination_selector` | 下一页链接选择器；不遍历其他分类或全网 |
| `max_pages` | 目录页上限，默认 20，允许 1–100；示例为两页 |
| `name_selector` | 人物姓名选择器；默认 h1，失配时使用目录链接文字，须人工复核 |
| `content_selector` | 人物正文范围；失配记为异常，不当成资料删除 |
| `homepage_selector` | 官方人物页明确链接的个人主页；最多读取一个，不按域名猜真实性 |
| `image_selector` | 邮箱／招生图片选择器；默认只处理上下文涉及邮箱或招生的 img |
| `paper_selector` | 论文条目选择器，条目中首个有文字的链接作为论文链接 |
| `field_selectors` | `title`、`major`、`research_directions`、`description`、`topics` 的 CSS 选择器映射 |
| `refresh` | 来源维护类别，建议 `profile` 或 `admissions`，用于记录维护计划 |

顶层 `max_pdf_pages` 可设为 1–20。目录页面及其快照保存到 `evidence/`。工具最多读取一个明确链接的外部主页，并读取官方人物页或个人主页中直接标为论文／招生的链接，最多八条；不继续递归。HTML 之外的邮箱图片、扫描 PDF 均保留原始材料。

通用 HTML 提取以明确字段标签（例如“职称：”“研究方向：”）为依据；复杂排版需要配置选择器。研究相关性使用公开方向／简介关键词保留依据，`needs_review` 候选不等于已确认符合 CS／DS／EE／AI 范围。普通文字默认不调用 LLM；显式使用 `--summarize` 时按文末说明整理正文，仍不允许补造人物资料。

论文仅取原页面已有标题、年份、链接，不补 DBLP／Scholar；主页自动识别 `.publications`、`#publications`、`.papers`、`#papers` 中的条目，其他格式配置 `paper_selector`。直接 Publications 页面默认读取 li；适配后需人工检查，避免把导航项误当论文。

## 刷新

建议基本资料每月、招生每周手动运行；本工具不安装定时任务。

```sh
.venv/bin/python -m tools.mentor_collector collect \
  --sources tools/mentor_collector/sources.example.json \
  --collector wangyubo --limit 20 \
  --previous collection_output/batch-001/candidates.json \
  --refresh admissions \
  --output collection_output/batch-002
```

`--refresh all` 为默认；`profile` 保留旧招生说明，`admissions` 保留旧基本资料和论文。人物主页仍需读取以定位招生链接，来源清单的 `refresh` 元数据不作为禁止读取该页面的开关。每批使用不同输出目录；跨目录刷新会复制旧证据以保证结果可独立复核。

相同规范化 URL（忽略片段）、HTTP 最终地址和明确共享的个人主页提供身份关联；不同姓名不会仅凭共享站点合并。同名不同主页保留为不同候选，不通过姓名或相同邮箱强行归并。重跑优先沿用上批匹配人物标识，冲突保留。模糊身份关联需人工核实。

失败不清空旧人物、来源证据、论文或招生说明。不因选择器失配、分页上限或本批未覆盖而删人。只有相关目录成功完整枚举且原链接不再出现时，才标记 `possibly_removed`，仍保留人物等待复核。`source_changed` 保存前后快照；采集时间本身不算业务修改。

## 输出与复核

- `candidates.json`：版本号、批次、人物、目录分类、字段证据、招生说明、论文、冲突、来源状态、识别缓存、模型用量和失败项。
- `changes.json`：新增、修改、来源内容变化、无法访问、疑似移除和未检查的旧人物。
- `report.md`：逐字段候选值与来源／快照链接、图片复核项、招生原文、样本覆盖、差异及复核记录。
- `evidence/`：按内容哈希命名的 HTML、原图、PDF 与扫描页图片。

缺失标量为 `null`，缺失集合为 `[]`。邮箱识别不确定时留空；确定转录仍是 `needs_review`，不能以模型自报置信度代替人工核实。识别失败与原图引用保留在证据或失败项中。

招生说明只在明确“招收／招生”等文字同时指明硕士／博士层次时生成。教授／博导资格和“欢迎联系”不会生成招生标签。培养层次存在 `admissions[].levels`（`masters`、`doctoral`），需连同每条说明的 `year`、`status` 和 `url` 展示，不能提取为无时效限定的当前招生标签。

`long_term` 表示明确长期／每年招生；`year_specific` 表示明确招生年份；`historical` 仅依据已截止／已结束等原文或明确已过的完整截止日期；其他明确招生但时效不清的文字为 `needs_review`。年份旧本身不会自动判结束。`not_found` 表示未查到公开招生信息；所有状态的当前名额均未核实。规则无法完整理解自然语言，复杂否定、多人物公告、英文格式等需要人工核对。

退出码：`0` 完成且无失败项；`1` 已保存结果但存在失败项／无候选／冒烟未通过；`2` 配置或文件错误。先查看报告中的失败清单，不因非零退出码丢弃已采集候选。

`batch.review` 默认 pending，保留复核人、日期、结论空位。正式导入前必须由另一人独立核对来源和识别结果。采集结果只保存在已忽略的 `collection_output/`，保留周期由维护者决定。

## 与现有 API 的字段映射

| 候选字段 | 暂定 API 字段／接入处理 |
| --- | --- |
| `name`, `title`, `major`, `research_directions`, `topics`, `description`, `homepage_url` | 同名可映射，但需先完成独立复核 |
| `affiliations[]` | API 暂只有 `college`，多单位不能静默压成一个 |
| `papers[]` | 标题／链接可映射，年份及来源证据需要扩展模型 |
| `id` | 本地采集身份，不直接作为数据库主键 |
| `admissions[]`, `evidence`, `directories`, `conflicts`, `relevance`, `email_status` | 新元数据；正式入库前另定模型、迁移和接口任务 |
| `batch.review` | 采集复核流程，不等同 API 的条目审核 `status` |

## 验证

```sh
.venv/bin/python -m unittest discover -s tests/mentor_collector -v
.venv/bin/python -m tools.mentor_collector smoke \
  --image /absolute/path/to/synthetic-email.png \
  --expected-text mentor-test@example.org \
  --output collection_output/smoke
```

冒烟先测试文字，再按指定合成图测试图片输入和转录；未提供图片时 image 为 `not_tested`，不宣称图片能力通过。可设置 `--max-model-calls 2` 明确限制。单次冒烟成功不等于所有网站图片识别质量已验收。

自动化测试使用合成页面、合成 PDF 与受控 HTTP／模型边界；PDF 测试在无 PyMuPDF 时跳过。浏览器回退由受控边界验证，真实 Chromium 渲染仍需安装浏览器后验证。测试不访问公网，不把模拟 OCR 当准确率证据。阶段验证与局限见 [`docs/process/phase3/2026-11-19-mentor-enrichment.md`](../../docs/process/phase3/2026-11-19-mentor-enrichment.md)。

## 用模型整理正文（2026-11-18 增补）

固定标签提取会漏掉“主要研究方向”标题下的段落等内容。`--summarize` 在直接解析之后，把人物正文、明确链接的个人主页、直接论文页及人工确认的补充个人页交给已配置的模型整理，补充研究简介、细分方向、明确课题和论文条目。

```sh
.venv/bin/python -m tools.mentor_collector collect \
  --sources tools/mentor_collector/sources.pilot.json \
  --collector wangyubo --limit 2 --summarize --max-model-calls 5 \
  --previous collection_output/pilot/candidates.json \
  --output collection_output/pilot-enriched
```

`--summarize` 不能与 `--no-model` 一起使用。模型总结与 OCR 共用 `--max-model-calls` 限制；正文整理请求最多输出 6144 tokens；Qwen 3.5 的总结请求使用 `enable_thinking=false`，该接口已实测接受。每个输入页面最多提供前 14000 字符，不把搜索摘要当作网页全文。相同模型、提示版本和输入正文可跨批复用总结缓存；改变模型或正文会重新调用。

模型返回每项字段及其来源 URL、连续原文引用；程序核对来源是否已抓取、引用是否实际存在。猜测邮箱、未出现的论文标题、无依据年份和页面上未列出的论文链接被拒绝，并记入 `summary_rejections`。缺少论文链接可以保留 `null`，不能生成直达链接。模型不生成招生标签，不覆盖原有职称；原有非空基本字段优先，具体研究方向与课题可追加。

可追溯的引文不代表总结已经事实核验。模型可能误解原文或引用不足，`description_kind=model_summary`、证据 `method=model_summary` 和 `summary_status=needs_review` 均保留，前端显式标为“AI 总结 · 待核实”。总结失败会记录 `summary_failed`，继续输出直接解析结果；上次有依据的缺失字段按失败保留规则沿用。

每个 `profile` 来源可添加 `supplementary_sources` 数组（最多三个），元素包含 `url`、可选 `content_selector` 和 `reason`。这些地址应为维护者核对过的同一人物页面，仅用于内容补充，不作为人物合并依据。本轮用搜索工具发现并核对学院英文个人页，已记录在 `sources.pilot.json`；没有配置或假设一个可由 QWEN_URL 自动提供的通用搜索 API，也没有启用无限自动搜索。

若模型整段简介的引用不连续，该简介会被拒绝；若同时存在已通过引文校验的方向标签，则用这些标签生成简短研究简介，复用对应引文，不接受伪引用，也不为此额外调用模型。多来源的有效研究简介保留各自依据。

## 图片字符拆分邮箱

计算机学院页面的邮箱由普通文本、一个公开字符图片和后缀组成。可在来源中配置 `image_transcriptions`，以原始图片 SHA-256 为键，记录 `text`、`reference_url` 和 `basis`。只有图片地址与内容哈希同时匹配时，才使用参考字符拼回 DOM；不按邮箱格式猜测缺失字符。图片变化或地址不同则回到识别流程。

来源示例已包含该站 `f_h_pic.png` 的参考转录：用户提供的页面截图和原始图均可见 `@`。输出证据保留原图、哈希、参考地址、转录依据及 `method=reference_glyph`。这只是有依据的字符还原，邮箱仍待独立人工复核。模型返回的不确定识别不再被当成可复用结果永久使用；后续读取可在调用预算内重试。

## 从公开成果归纳研究课题

缺少明确课题时，`--summarize` 现在也可从已核对署名的个人论文列表、会议作者索引和论文摘要归纳具体研究问题。将这些页面放入人物来源的 `supplementary_sources`，并设置 `kind` 为 `publication` 或 `publication_index`。工具记录 `basis=publication_inference`；它描述已有成果体现的研究内容，不推断招生安排或正在开展的项目。

本轮实际来源包括个人主页、IJCAI 官方作者索引、北京大学实验室论文目录及 arXiv。DBLP 返回的 Anubis 验证页会标为 `access_challenge`，不会当论文页解析；未读取 Google Scholar。

为避免模型重写引文时遗漏或拼接，输入正文提供带编号的段落。课题归纳返回 `evidence_ids`，程序从对应页面精确回填 `snippets`；未知编号会被拒绝。原有连续 `quote` 方式继续兼容。每位教师最多归纳三条课题，每次整理最多输出六条代表论文记录。


## 八院系教师主页入口

本轮先遍历八院系官方师资目录及其分类、分页，保留姓名、院系、官网分类、个人页链接和目录快照，不调用模型，不做研究方向筛选。

```sh
.venv/bin/python -m tools.mentor_collector.entrances \
  --sources tools/mentor_collector/sources.entrances.json \
  --output collection_output/entrances-complete \
  --frontend-output frontend/mentors/entrances.json
```

`entrances.json` 为导师库页面的入口快照，`report.md` 列出各院系覆盖情况，`evidence/` 保存原始目录。未提供个人页链接的姓名仍保留官方目录入口。按院系内姓名聚合并保留全部不同主页地址，不按同名跨院系合并；条目数不是去重后的全校人数。目录遍历完成不表示每个个人页已逐一读取。退出码 1 表示存在目录访问、解析或页数上限问题，已发现的记录仍会保存。

前端 `/mentors` 使用此快照，支持院系切换、姓名／官网分类搜索及分页；研究标签留待后续统一处理。已有两位教师的详细资料仍可通过对应记录打开。
