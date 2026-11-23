# P4-01 账号兴趣交付验证记录

- 实现任务 [#96](https://github.com/binwei114/SE-project/issues/96)。采纳 #96 的两个本人接口，沿用现有研究方向词表、账户身份和来源校验。
- 实现基线为 GitHub `main` 的 `c2f30bc`。兴趣迁移 `20261123_0003` 接 `20261114_0002`。
- 2026-11-23 由任务负责人确认接口增量并授权实施。已在 [#102](https://github.com/binwei114/SE-project/issues/102) 发起候选字段协调，在 [#100](https://github.com/binwei114/SE-project/issues/100) 发起 Alembic 顺序协调。

## 本轮结果

| 检查 | 结果 |
|---|---|
| 前端构建与类型检查 | `npm run build` 成功 |
| 前端测试 | `npm test` 通过 22 个文件、139 项测试。包含本人兴趣读写界面、手动确认、旧账号响应隔离、对话引用和可选候选字段 |
| 迁移静态检查 | 版本链为 `20261101_0001 → 20261114_0002 → 20261123_0003`，唯一 head 为 `20261123_0003`。通过 Alembic PostgreSQL 离线操作生成的升级 SQL 包含空数组默认值、主键和外键级联，降级 SQL 只删除兴趣表 |
| 后端 Python 编译 | 应用、迁移与后端测试通过字节码语法预检 |
| PostgreSQL 与双账号 | 用例已写入 `backend/tests/test_interests.py` 和 `backend/tests/test_interest_migration.py`。本环境缺少 `asyncpg`，依赖获取和本机 Docker 访问受限，pytest 在收集前退出，实际升级和双账号证据待运行 |
| 浏览器回归 | Playwright 识别 `frontend/tests/interests.spec.ts` 中两项用例。当前环境限制监听本地端口，浏览器用例待运行 |
| P4-02 联调 | 前端已消费可选候选字段；使用固定回包验证的实现见前端测试。真实候选生产端与推荐读取随 #102 完成；此次记录的数据库与浏览器结果供 Q1 后续补录 |

## 复跑位置

后端使用独立的 PostgreSQL 16 + pgvector 测试库，按 `backend/README.md` 配置 `TEST_DATABASE_URL`。部署升级前，先把 `DATABASE_URL` 指向本轮的独立迁移验证库。

```bash
cd backend
python -m alembic heads
python -m alembic upgrade head
python -m alembic current
python -m pytest -q tests/test_interests.py tests/test_interest_migration.py tests/test_static_mount.py tests/test_auth.py tests/test_authz_business.py tests/test_chat_api.py
```

```bash
cd frontend
npm run build
npm test
npm run test:e2e -- tests/interests.spec.ts
```

迁移测试在回滚隔离的临时 schema 内创建既有账号，再执行本次迁移。双账号 API 测试由两个不同 Cookie 会话交叉读写。Playwright 用固定 HTTP 回包覆盖登录回跳、刷新、清空和候选确认。独立验收范围见 [#96 验收要求](https://github.com/binwei114/SE-project/issues/96)。

## AI 协作记录

AI 根据已确认契约实现接口、迁移和界面，补充回归用例并复跑当前环境允许的检查。人工评审关注来源校验依赖顺序、迁移父版本、账号隔离和测试环境复跑结果。若 #100 先合并，送审前将本迁移接到实际 `main` head。若 #109 先合并，按主分支文档版本调整本次增量的版本号。

## 2026-11-23 审查复验

| 检查 | 结果 |
|---|---|
| 前端构建及测试 | `npm run build` 成功，`npm test` 为 22 个文件、144 项通过。新增覆盖候选快照失效后的再次确认、读取与保存重试、挂载期间换号、401 登录回跳及样例双账号隔离。 |
| 缓存策略 | 使用本机已缓存的 `python-dotenv`，单独运行 `pytest --noconftest -q tests/test_private_cache_control.py`，6 项通过。 |
| 迁移与 ORM 离线核对 | Alembic 版本图唯一 head 为 `20261123_0004`，父版本为 `20261123_0003`。SQLAlchemy 按项目命名规则编译 `UserInterest`，外键名为 `fk_user_interests_user_id`。Alembic 生成的升级 SQL 将已有外键重命名为该名称，回退 SQL 恢复原名。 |
| 真实 PostgreSQL 16 + pgvector、双账号与迁移往返 | **未验证**。以下命令在加载依赖时退出，尚未连接到数据库，也未进入 pytest 的数据库夹具跳过流程。本机 Docker 套接字访问被拒绝。 |
| Playwright | 清单识别 3 项。实际启动因 `listen EPERM: operation not permitted 127.0.0.1:5178` 退出，浏览器验证仍待执行。 |

数据库验证实际输出（节选）为

```text
$ python3 -m alembic upgrade head
No module named alembic
$ python3 -m pytest -q tests/test_interests.py tests/test_interest_migration.py
ImportError while loading conftest
ModuleNotFoundError: No module named 'asyncpg'
```

在已安装后端依赖的环境中，用独立 PostgreSQL 16 + pgvector 数据库配置 `DATABASE_URL` 与 `TEST_DATABASE_URL` 后复跑

```bash
cd backend
python -m alembic heads
python -m alembic upgrade head
python -m alembic current
python -m pytest -q -rs tests/test_interests.py tests/test_interest_migration.py tests/test_private_cache_control.py
```

迁移用例在临时 schema 中验证既有账号的空兴趣、真实数组默认值、外键级联删除和迁移往返。双账号用例验证拒绝跨账号的快照以及保留较新写入。数据库不可用时查看 pytest 的 skip 原因，确认上述用例实际执行后再记录验收结果。
