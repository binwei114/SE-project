# 性能与压力测试脚本

这些脚本用于第四阶段性能与压力测试（记录见
`docs/process/phase4/2026-12-15-performance-stress.md`）。
**不要对登录验证码发送/登录接口做压测**；对话场景使用预先准备的测试会话，且只应在隔离的测试进程和测试库上执行。

## HTTP 压测

`loadtest.py` 是 asyncio + httpx 的闭环压测器，统计成功率、RPS、P50/P90/P95/P99、
HTTP 状态和错误类型，并写入 JSON。依赖 `httpx`（已在 `backend/requirements.txt` 声明）。

```bash
# 公开读接口（示例：20 并发、1 秒 think time）
python scripts/perf/loadtest.py \
  --base-url http://127.0.0.1:8000 \
  --scenario public-api --concurrency 20 --duration 60 \
  --warmup 5 --think-time 1.0 \
  --output /tmp/public-api-20.json

# 页面 HTML（公开页面）
python scripts/perf/loadtest.py \
  --base-url http://127.0.0.1:8000 \
  --scenario pages --concurrency 20 --duration 60 \
  --warmup 5 --think-time 1.0 \
  --output /tmp/pages-20.json
```

`chat` 场景需要：

- 在**隔离的测试进程和测试库**上运行，不能把测试库指向生产库；
- 预置一个一次性测试会话，只把 Cookie 值保存在权限受控的临时文件中，不要提交或打印；
- 测试进程关闭真实 LLM（使用 Mock/降级路径）或将外部模型耗时与服务器容量分开记录；
- 不调用 `/api/auth/email-code` 或其他验证码接口。

```bash
python scripts/perf/loadtest.py \
  --base-url http://127.0.0.1:8001 \
  --scenario chat --concurrency 10 --duration 30 \
  --warmup 3 --think-time 1.0 \
  --cookie-file /path/to/test-session-token \
  --output /tmp/chat-10.json
```

## 浏览器页面计时

`page_timing.cjs` 使用 Playwright + Chrome，在本地（或 SSH 隧道）对公开页面做冷缓存加载计时。
依赖 `frontend` 的 devDependencies（`@playwright/test`）与本机 Chrome；先启动服务 8000 端口，再执行：

```bash
# Linux / macOS
NODE_PATH=frontend/node_modules node scripts/perf/page_timing.cjs \
  --base-url http://127.0.0.1:8000 --samples 5 \
  --output /tmp/page-timing.json
```

Windows cmd 下先把 `frontend\node_modules` 写入 `NODE_PATH` 环境变量，再运行
`node scripts\perf\page_timing.cjs ...`。环境变量 `PW_CHANNEL` 可覆盖默认的 `chrome` 通道。

结果解释、限制和本次实测数据见 `docs/process/phase4/2026-12-15-performance-stress.md`。
