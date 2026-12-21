# 2026-12-15 最终 main 收尾验证记录

> 性质：补充验证记录，只增不改。目的：确认 PR #141 合并后的 `origin/main`
> 与 2026-12-14 验收记录、测试报告中引用的版本一致，并关闭 D1 的测试工具链遗留。
> 本轮不重新执行 A1–A11 的功能验收；正式验收结论仍以
> `docs/process/phase4/2026-12-14-acceptance-record.md` 为准。

## 1. 基线与范围

| 项 | 值 |
|---|---|
| 最终 main | `d1a5e04`（PR #141，2026-12-15） |
| 2026-12-14 验收基线 | `be0df13` |
| 课程服务器当前产品版本 | `be0df13` |
| 应用/前端代码差异 | `git diff be0df13..d1a5e04 -- backend/app frontend/src` 为空 |
| 验收基线之后的收尾变更（随 PR #141 合入） | `602f701` 补 `pypinyin` 声明；`599bc5b` 截断超长文件名并补充回归用例；其余为文档提交 |
| 测试执行位置 | 后端 pytest、工具单测在课程服务器；前端单测、类型检查、构建在本地 Mac |
| 测试数据 | 独立测试库 `mentor_db_test`；未写入生产库 `mentor_db` |

结论：最终 main 相对已验收的产品代码只有文档、测试和工具链变更，应用与前端代码未变；
12/14 的功能、界面和回归证据继续适用。收尾验证同时确认了工具链修复。

## 2. 执行结果

| 检查 | 命令/环境 | 结果 |
|---|---|---|
| 后端 pytest | 服务器 `backend/.venv`，独立测试库，`python -m pytest -q tests` | **250 passed, 67 warnings, 77.08s** |
| 前端单测 | 本地，Node 26.0.0/npm 11.12.1，`npm test` | **37 files / 354 tests passed** |
| 前端类型检查 | 本地，`npm run type-check` | 通过 |
| 前端生产构建 | 本地，`npm run build` | 通过 |
| 工具单测 | 服务器 `backend/.venv`，`python -m unittest discover -s tests -t .` | **145 tests：144 通过 / 1 skipped / 0 failed，21.45s** |
| 生产健康检查 | `GET http://127.0.0.1:8000/health` | 200，`status=ok`、`database=ok` |

前端复跑使用的 Node 26.0.0 与 12/14 验收时本机环境不完全相同；354 项结果与验收记录一致。
后端 pytest 的 250 项包含真实 PostgreSQL 事务与边界用例，不包含工具单测的 145 项。

## 3. D1 收尾

2026-12-14 验收记录 D1 记录了两类问题：

1. 服务器工具单测缺少 `pypinyin` 声明，出现 4 项失败或错误；
2. `test_export_batch` 在 Linux 上因超长中文文件名触发 `OSError: File name too long`。

2026-12-15 最终 main 已包含：

- `602f701`：在 `tools/mentor_collector/requirements.txt` 补 `pypinyin>=0.53,<1`；
- `599bc5b`：对工具导出的长文件名做截断，并补充回归用例。

复跑结果：**145 tests，144 通过，1 skipped，0 failed**。唯一跳过项为
`test_scanned_admission_pdf_keeps_pdf_and_page_image_evidence`，原因是可选依赖
`PyMuPDF` 未安装，不影响数据导入主流程和本次测试结论。

## 4. 证据

| 路径 | 内容 |
|---|---|
| `docs/process/phase4/evidence/2026-12-15/backend-pytest-final.txt` | 最终 main 后端 250 项输出 |
| `docs/process/phase4/evidence/2026-12-15/frontend-vitest-final.txt` | 前端 37 文件 354 项输出 |
| `docs/process/phase4/evidence/2026-12-15/frontend-typecheck-final.txt` | 类型检查输出 |
| `docs/process/phase4/evidence/2026-12-15/frontend-build-final.txt` | 生产构建输出 |
| `docs/process/phase4/evidence/2026-12-15/tool-tests-final.txt` | 工具单测 145 项输出 |
| `docs/process/phase4/evidence/2026-12-15/server-environment.txt` | 服务器、数据库版本与健康检查 |

说明：本轮未对登录验证码发送或验证码登录接口做压力测试；性能与压力测试的范围和结果见
`docs/process/phase4/2026-12-15-performance-stress.md`。
