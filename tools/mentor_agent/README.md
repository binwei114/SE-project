# 导师资料补全与批次导出工具

输入是院系官网目录记录（姓名 + 学院 + 官网条目），输出是每人的候选资料、字段级证据、复核报告及符合后端入库契约的受控批次清单（`manifest.json`）。原始过程产物只写本地 `/collection_output/`（被 `.gitignore` 忽略），定稿后的 `manifest.json` 归档至 `backend/data/batches/<batch_id>/manifest.json` 供团队直接导入测试；入库由后端 `python -m app.db.import_batch` 执行。

> 全链路文件格式（Schema）、展示方式与 `.gitignore` 目录从零构建步骤见 [`docs/spec/phase4/mentor_batch_guide.md`](../../docs/spec/phase4/mentor_batch_guide.md)。

## 运行

```sh
# 方式一：一键端到端流水线（全量样本生成 → 抓取补全 → 跨院归并与标准方向导出）
.venv/bin/python -m tools.mentor_agent pipeline \
  --entrances collection_output/entrances-complete/entrances.json \
  --output collection_output/p4-l1-batch \
  --batch-id p4-l1-20261125 \
  --workers 16 --search bocha --no-openalex

# 方式二：对已有批次做两阶段细化（拆分官网条目/个人主页 + 增强 DOM 抽取 + 可选受限模型补抽）并导出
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

# 生成可视化复核页与可搜索名录页
.venv/bin/python -m tools.mentor_agent preview --batch collection_output/p4-l1-refined
.venv/bin/python -m tools.mentor_agent directory --batch collection_output/p4-l1-refined
```

真实配置从根目录 `.env` 的 `API_KEY`、`QWEN_URL` 读取；可选 `QWEN_MODEL`，默认
`qwen3.5-flash`。搜索供应商由 `SEARCH_PROVIDER` / `SEARCH_URL` 配置，接口与 SearXNG
部署方式见 [`docs/mentor_search_provider.md`](../../docs/mentor_search_provider.md)：

```sh
python -m tools.mentor_agent search --query "黄雨 北京大学" --search searxng \
  --search-url http://127.0.0.1:8080
```
`--no-model` 只做规则抽取，无法识别的图片保留并标待核实。
`--budget` 是**单人**模型调用上限（默认 10），超限的人标记 `budget_exhausted` 进人工清单。

浏览器回退需要 Playwright 与 Chromium，且要用装了它的解释器运行：

```sh
python3.11 -m playwright install chromium            # 一次
python3.11 -m tools.mentor_agent run --browser ...   # 需要时
```

## 产出

```
<output>/
├── people/<学院>__<姓名>.json   # 每人一个原子结果，可单独复核
├── evidence/                    # 图片等原始材料
├── index.json                   # 批次索引与归并结果
├── report.md                    # 复核报告：人物表、待人工处理、未采信候选
└── acceptance.json              # 6 条硬门槛 + 软指标
```

## 状态

| 状态 | 含义 |
| --- | --- |
| `done` | 至少采到一个带证据的字段 |
| `empty` | 条目页与搜索都没有可核实字段（多见于无条目页链接的人） |
| `manual` | 有失败项且没有可用内容，或触发预算上限 |
| `skipped` | 相关性闸门判定不属于 CS／DS／EI／AI 范围 |

首次试运行结果与阻塞见 [`docs/process/phase3/2026-11-19-mentor-enrichment.md`](../../docs/process/phase3/2026-11-19-mentor-enrichment.md)，首批 476 人两阶段细化与入库验收记录见 [`docs/process/phase4/2026-11-25-p4-l1-mentor-batch-import.md`](../../docs/process/phase4/2026-11-25-p4-l1-mentor-batch-import.md)。

## 边界

- 模型给出的 URL 只是线索：必须本地抓取成功、页面确实含此人信息才算采信。
- 搜索接口不返回结构化来源列表，所以任何"搜索结果直接当事实"的写法都是错的。
- 遇到验证码、登录要求、robots 读取失败或站点不可达，记录后进人工清单，不绕过。
- 论文分 `papers_from_homepage` 与 `papers_from_index` 两层保留，不合并成"论文总数"。
- `manual_overrides/` 目录下的人工结论优先级最高（下一轮实现），重跑不覆盖。
