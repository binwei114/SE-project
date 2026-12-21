# 2026-12-15 性能与压力测试记录

> 性质：补充测试记录，只增不改。
> 目标：验证 N4 的常规页面/API 响应目标，并在不压测登录验证码收发的前提下，观察读接口和
> 对话接口在并发升高时的容量与退化行为。
> 结论：20 并发常规读请求和浏览器冷加载均满足 N4 的 2 秒目标；50 并发读压测无错误；
> 100 并发读探测出现明显排队和尾部延迟，但无 5xx、服务可恢复。

## 1. 范围与约束

- **不压测** `/api/auth/email-code`、验证码登录、SMTP 发信和其他登录验证码相关接口。
  性能测试只使用公开读接口、公开页面，以及一个一次性预置的隔离测试会话访问对话接口。
- 读接口与页面测试使用课程服务器的生产版本（`be0df13`，公开数据 476 条）。
- 对话接口使用最终 main（`d1a5e04`）在 8001 端口启动的隔离测试进程，数据来自对生产库
  的临时克隆（476 条 approved、476 条向量）；该测试库名为 `mentor_db_perf`，
  测试完成后已删除。
- 对话测试关闭真实 LLM 与真实 embedding：使用未配置 LLM 时的 `mentor_search` 降级路径
  和 `EMBEDDING_PROVIDER=mock`，以隔离服务端开销；真实模型响应时间另取 12/14 验收的
  单次抽样，不代表模型并发吞吐。
- 隔离测试进程的对话频控阈值调高，以观察服务容量；限流行为不在本轮压力测试范围内，
  12/14 验收记录 A11 已覆盖 429 行为。
- 教师端（测试 PC）与课程服务器之间通过 SSH 隧道访问；服务器内压测流程在服务器本机执行。
  负载生成器与目标服务同机，100 并发时包含客户端侧资源竞争。

## 2. 环境与工具

| 项 | 值 |
|---|---|
| 应用服务器 | PAI-DSW，Ubuntu 24.04.2 LTS，32 vCPU，512 GiB RAM，Linux 5.10.134 |
| 后端 | Python 3.12.3，FastAPI 0.162.2，Uvicorn 0.54.0 |
| 数据库 | PostgreSQL 16.4，pgvector 0.8.0，端口 55432 |
| 公开数据 | approved 476 / pending 1 / withdrawn 14；向量 476 |
| 负载脚本 | `scripts/perf/loadtest.py`（Python asyncio + httpx 0.28.1，闭环并发，可设 think time） |
| 浏览器专项 | `scripts/perf/page_timing.cjs`（Playwright 1.64.1，Chrome channel 158.0.8127.108） |
| 测试会话 | 仅在临时克隆库中预置的一次性测试会话；结束后随库删除 |

## 3. 方法

### 3.1 HTTP 压测

- 场景 `public-api`：按权重轮询导师列表第 1/2 页、导师详情 `/api/mentors/23`、`/health`。
- 场景 `pages`：轮询首页、导师库、登录页的 HTML 入口。
- 场景 `chat`：固定问题「人工智能方向有哪些导师？」，POST `/api/chat`；每个
  虚拟用户串行发请求，创建独立会话，读取完整响应。
- 每项先预热 3–5 秒，再记录 30–60 秒；统计请求数、成功率、状态码、RPS、
  P50/P90/P95/P99、最大值；失败按 HTTP 状态、传输异常和业务 `code != 0` 分类。
- 读场景使用 think time 模拟用户停顿；压力场景使用更短 think time 以提高并发。

### 3.2 浏览器页面加载

- 经 SSH 隧道访问生产页面，窗口 1280×900；每个样本使用新浏览器上下文并禁用 HTTP 缓存，
  等待 `networkidle`，记录 Navigation Timing 的 `loadEventEnd`。
- 路由：`/mentors`、`/mentors/23`、`/login`；每路由 5 次冷加载。

## 4. 性能结果

| 场景 | 并发 / think | 请求数 | 成功 | RPS | P95 | P99 | 结论 |
|---|---:|---:|---:|---:|---:|---:|---|
| 公开 API 正常负载（prod） | 20 / 1.0s，60s | 1,200 | 100% | 19.77 | 23.737 ms | 70.455 ms | 满足 N4 P95 < 2s |
| 页面 HTML 正常负载（prod） | 20 / 1.0s，60s | 1,200 | 100% | 19.83 | 19.502 ms | 28.511 ms | 满足 N4 P95 < 2s |
| 对话接口（隔离测试进程，Mock LLM） | 10 / 1.0s，30s | 300 | 100% | 9.75 | 53.657 ms | 89.699 ms | 无 5xx；不设 AI 2s 上限 |
| 浏览器完整页面（经 SSH 隧道，冷缓存） | 5 次/路由 | `/mentors` 5 次 | 100% | — | **1,080.6 ms** | — | 最慢页 P95 < 2s |
| 真实 LLM 流式单次抽样（12/14 验收） | 1 次 | 1 | 100% | — | 首段 13.108 s；done 14.653 s | — | AI 允许长等待，流式正常 |

浏览器页面明细：`/mentors` P95 1,080.6 ms；`/mentors/23` P95 288.6 ms；`/login`
P95 257.9 ms。页面加载包含 SSH 隧道和浏览器资源加载，不代表纯公网 CDN/网络环境。

## 5. 压力结果

| 场景 | 并发 / think | 请求数 | 成功 | RPS | P95 | P99 | 观察 |
|---|---:|---:|---:|---:|---:|---:|---|
| 公开 API 压力（prod） | 50 / 0.2s，30s | 7,267 | 100% | 240.57 | 10.214 ms | 49.745 ms | 无明显排队，高于 20 并发 N4 目标 |
| 公开 API 极限探测（prod） | 100 / 0.2s，30s | 8,558 | 100% | 283.09 | 481.989 ms | 1,248.161 ms | 无 5xx，但尾部延迟显著上升；最大 3,538.175 ms |
| 对话接口压力（隔离测试进程，Mock LLM） | 20 / 0.5s，30s | 1,161 | 100% | 38.04 | 48.673 ms | 119.810 ms | 无 5xx，测试库写入正常 |
| 对话限流（12/14 验收 A11） | 临时阈值 1 次/分 | 2 | 首 200、次 429 | — | — | — | 429 统一信封；本轮未重复压测 OTP |

100 并发探测结束后 `/health` 返回 200，随后读接口恢复；未观察到 5xx；测试库在测试结束后
已整体删除。100 并发结果包含负载生成器与目标服务同机的竞争，作为容量拐点参考，不作为纯服务端峰值。
对话接口使用 Mock，不能据此推断真实 LLM 的高并发能力。

## 6. 证据

| 路径 | 内容 |
|---|---|
| `docs/process/phase4/evidence/2026-12-15/perf/prod-public-api-c20-normal.json` | 20 并发公开 API |
| `docs/process/phase4/evidence/2026-12-15/perf/prod-pages-c20-normal.json` | 20 并发页面 HTML |
| `docs/process/phase4/evidence/2026-12-15/perf/perf-chat-c10-normal.json` | 10 并发对话 |
| `docs/process/phase4/evidence/2026-12-15/perf/prod-public-api-c50-stress.json` | 50 并发读压力 |
| `docs/process/phase4/evidence/2026-12-15/perf/prod-public-api-c100-stress-probe.json` | 100 并发读极限探测 |
| `docs/process/phase4/evidence/2026-12-15/perf/perf-chat-c20-stress.json` | 20 并发对话压力 |
| `docs/process/phase4/evidence/2026-12-15/perf/page-timing.json` | 浏览器冷加载计时 |
| `docs/process/phase4/evidence/2026-12-15/server-environment.txt` | 服务器、数据库版本与健康检查 |

测试结束后已停止 8001 测试进程、删除临时测试库和测试会话文件；生产 `/health` 正常。
