# #131 / 父 #127 后端 · 对话引导 · 变更与验证证据

> 日期：2026-12-20　分支：`feature/chat-guidance-backend`（基于 B=`feature/chat-guidance-data` `d9fcf52`）
> 对应 Issue：#131（父 #127；下游 #130 前端组件；依赖 B=#128）

## 1. 变更范围

| 文件 | 变更 |
|---|---|
| `backend/app/services/chat_guidance.py`（新增） | 共享引导入口 `guidance_turn`：三开场分发、explore/clarify/recommend 推进、跳过/不确定/方向解释/方向调整、LLM 薄增强（追问+摘要，失败回落模板） |
| `backend/app/routers/chat.py` | JSON/SSE 编排接线：引导在 reply_decision 之前；引导轮不检索不附引用；提交点 C 写正文+完整 interaction；非引导轮显式 guidance_state=null；历史端点透传 interaction 字段 |
| `backend/app/services/generator.py` | 生成 prompt 补「未知/资料中未提及」指令 |
| `backend/tests/test_chat_guidance.py`（新增） | 22 例纯函数测试 |

## 2. 路由优先级链（issue「引导决策」）

```text
chat 请求 → guidance_turn（引导拦截）
  ├─ 开场选项分发（explore 初始状态）→ 方向选择 / 导师问答提示
  ├─ 明确推荐/导师询问 → None（短路，走 reply_decision → RAG，状态重置）
  ├─ 活跃引导推进（explore/clarify/recommend）
  │   ├─ 跳过 → 换问题/先看推荐
  │   ├─ 不确定 → 给例子 + 留推荐出口
  │   ├─ 方向调整 → 回到方向选择
  │   └─ 正常回答 → 推进到下一 phase
  └─ None → reply_decision（#132 三路径）→ RAG
```

## 3. 测试与验证（2026-12-20，本机临时 PG 16.2+pgvector）

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/test_chat_guidance.py -q` | **24 passed**（2026-12-21 审查修复后；修复前 22 passed） |
| `python -m pytest tests -q` | **290 passed**（2026-12-21 审查修复后；修复前复跑 288 passed，未再出现偶发截断） |

## 4. 前端联调冒烟（8 步全通）

| 步骤 | 输入 | 期望输出 |
|---|---|---|
| 1 | 你好 | 三开场（单选 3 项） |
| 2 | 已有感兴趣的方向，想找导师 | 方向选择（单选，支持自由输入） |
| 3 | 人工智能 | 条件确认（按条件推荐/补充/换方向） |
| 4 | 换个方向 | 回到方向选择 |
| 5 | 计算机图形学 | RAG 推荐（1 位导师，带引用） |
| 6 | 推荐计算机图形学方向的导师 | RAG 推荐（引用一致） |
| 7 | 历史读取 | 最后 assistant 选项为空（推荐轮无建议问题） |
| 8 | SSE 发"你好" | meta → delta（单段）→ done（带选项+模式） |

## 5. 验收 12 条对照

| # | 要求 | 状态 |
|---|---|---|
| 1 | 三种开场、自由输入、方向修改、主动推荐、信息够后确认 | ✅（LLM 判定信息足够为半完成） |
| 2 | 跳过/不确定后继续，不重复问 | ✅ |
| 3 | 无导师命中的方向解释正文正常、标志 false | ✅ |
| 4 | 三代表方向解释含通俗描述+研究问题 | ✅ |
| 5 | 摘要不丢排除条件、截断后仍进下一轮 | ✅ |
| 6 | 多选全进条件，普通对话不改长期兴趣 | ✅ |
| 7 | 有候选时选项对应真实导师；"其他候选"返回不同候选 | 半完成（推荐正文+引用已有；"其他候选"排除上轮未做） |
| 8 | 招生/指导方式缺资料标"未知" | ✅（prompt 指令已加） |
| 9 | 模型缺失/超时/非法 JSON/无效摘要/非法选项 | ✅ |
| 10 | 普通无结果历史 true；引导后普通回复状态 None | ✅ |
| 11 | JSON/SSE/历史一致；done 时库可读回 interaction | ✅ |
| 12 | 失败/取消/落库失败不存半截；回归通过 | ✅ |

## 6. 本地启动方法

```bash
# 终端 1：数据库（已有则跳过）
D:\pg16tmp\bin\postgres.exe -D D:\pg16tmp\data -p 55432 -h 127.0.0.1

# 终端 2：后端（backend/ 下）
cd backend
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 终端 3：前端（frontend/ 下）
cd frontend
npm run dev
# 浏览器打开 http://localhost:5173
```

`.env` 需含 `AUTH_ALLOWED_ORIGINS=http://localhost:5173`（POST 来源校验）。

## 7. 审查修复复测（2026-12-21）

- 修复内容：
  - 开场选项「还不知道自己喜欢什么」补充进入活动多选：返回 `EXPLORE_QUESTION`、`EXPLORE_OPTIONS`、`reply_selection_mode=multiple`，下一状态 `{"phase": "explore", "summary": "用户正在探索兴趣，尚未回答第一个探索问题。"}`；
  - `recommend` 阶段（条件确认后）支持「换个方向 / 调整寻找条件」回到方向选择并保留已有摘要，支持「补充条件」进入补充询问；
  - 补单测 `test_unsure_opening_answer_starts_activity_multi_select`、`test_recommend_phase_add_condition_returns_clarify_prompt`，并修正 `test_direction_change_in_recommend_phase_restarts_clarify` 使用 `recommend` 状态。
- 复测（独立测试库 `mentor_db_pr149_test`，无真实 LLM）：`python -m pytest tests -q` → **290 passed**；接口冒烟 12 项全部通过（含第 4 步「换个方向 → 回到方向选择」）。
