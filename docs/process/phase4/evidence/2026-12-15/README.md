# 2026-12-15 测试证据索引

本目录保存 12/15 收尾验证与性能测试的脱敏原始输出，不包含 Token、Cookie、密码或完整邮箱。

| 文件/目录 | 内容 |
|---|---|
| `backend-pytest-final.txt` | 最终 main 后端 pytest：250 passed |
| `frontend-vitest-final.txt` | 前端 Vitest：37 files / 354 tests passed |
| `frontend-typecheck-final.txt` | 前端类型检查 |
| `frontend-build-final.txt` | 前端生产构建 |
| `tool-tests-final.txt` | 工具单测：145 tests，144 passed，1 skipped |
| `server-environment.txt` | 服务器、PostgreSQL/pgvector 版本与健康检查 |
| `perf/` | 性能/压力 JSON、页面冷加载 JSON |

运行环境与结果说明见：

- `docs/process/phase4/2026-12-15-final-verification.md`
- `docs/process/phase4/2026-12-15-performance-stress.md`

性能脚本位于 `scripts/perf/loadtest.py` 与 `scripts/perf/page_timing.cjs`，用法见 `scripts/perf/README.md`。
