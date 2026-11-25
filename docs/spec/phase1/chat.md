# 功能文档：AI 对话窗口（框架版 / F1 第一阶段切片）

> 版本：v0.3（2026-10-28：标注阶段一已验收；迭代一 RAG 方案另见 `docs/spec/phase2/backend_RAG开发计划.md` 与 `docs/spec/api.md` 第 6 节）。
> 状态：**第一阶段已验收**；本文档作为阶段一切片归档基线，多轮与重排序由迭代一文档覆盖。
> 本文档定义第一阶段要实现的 AI 对话窗口的范围、设计与验收标准。
> 上游依据：`docs/spec/requirements.md` F1、`docs/spec/api.md` 第 3 节、`docs/spec/backend_architecture.md` 第 3 节。

## 1. 功能概述

用户在前端对话窗口提问（如"我想做体系结构方向的科研，有哪些导师？"），后端基于知识库检索相关条目，调用大模型生成回答，**回答必须附知识库内出处**；检索不到相关内容时明确告知"知识库中暂无相关信息"，不臆造。

## 2. 范围

### 2.1 本期实现（In Scope）

- 前端：对话窗口 UI（消息列表、输入框、加载状态、回答中的出处展示与链接跳转）；
- 后端：`POST /api/chat` 接口，完整 RAG 链路：问题 → 检索 → 生成 → 出处组装；
- 知识库：**RAG 伪数据库**——假数据、真管线。用虚构示例数据跑通真实检索与生成链路（见第 4 节）；
- 会话：本期**不支持多轮上下文**，每条消息独立处理；`session_id` 字段保留于接口，为未来多轮与兴趣标签提取扩展预留；**对话历史不在服务端持久化、不入库**，前端可将会话暂存于浏览器本地存储（localStorage），仅存于本机、可由用户自行清除、不随请求上传（对齐隐私需求 N1；历史存储策略本身仍为【暂定】）。

### 2.2 本期不做（Out of Scope）

- 真实导师数据录入与 embedding 重建；
- 用户登录与权限（本期接口暂不做鉴权，游客可用）【暂定】；
- 多轮对话上下文（已确认未来支持——多轮是提取用户兴趣偏好的重要输入，对推荐价值大；本期先不做，见第 7 节）；
- 对话历史的服务端存储与跨设备同步（本期仅浏览器本地暂存与本地多会话，见 2.1）；
- 用户兴趣标签捕获（F1 的子需求，待用户体系与多轮上下文就绪后实现）；
- 流式输出（SSE）【暂定：视 LLM API 与进度决定，非验收项】。

## 3. 接口契约（对 `docs/spec/api.md` 第 3 节的细化，冻结前需前后端确认）

### 3.1 请求

```
POST /api/chat
Content-Type: application/json

{
  "message": "我想做体系结构方向的科研，有哪些导师？",
  "session_id": "optional-string"   // 可选，为未来多轮预留；本期后端将每条消息视为独立请求
}
```

### 3.2 响应（成功，code = 0）

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "uuid",
    "reply": "根据知识库，体系结构方向有两位导师……",
    "references": [
      {
        "mentor_id": 1,
        "mentor_name": "张示例",
        "field": "research_directions",
        "snippet": "研究方向：计算机体系结构、存算一体",
        "url": "/mentors/1"
      }
    ],
    "no_relevant_info": false
  }
}
```

### 3.3 关键行为约定

| 情形 | 行为 |
|---|---|
| 检索到相关条目 | 基于检索结果生成回答，`references` 非空 |
| 检索不到相关条目 | `reply` 为"知识库中暂无相关信息"类明确提示，`references` 为空，`no_relevant_info: true`；不允许模型编造导师 |
| LLM/embedding API 不可用或未配置 key | 后端降级为 mock 生成（返回固定模板 + 检索结果原文），响应结构不变【暂定】 |
| 请求参数非法（空 message 等） | `code != 0`，`message` 给出原因 |

## 4. RAG 伪数据库设计

### 4.1 原则：假数据、真管线

检索与生成的链路必须是真实的、可演进到真实数据的实现；只有数据内容是虚构示例。**不允许写"硬编码 if-else 返回固定回答"式的假实现**。

### 4.2 分层

```
用户问题
  → Retriever（检索层）：问题向量化 → 向量检索 Top-K 条目【暂定 K=3】
  → Generator（生成层）：检索结果作为上下文 + prompt 约束 → LLM 生成
  → 出处组装：从被引用的检索结果生成 references
```

- Retriever 与 Generator 各定义抽象接口，提供**真实实现 + mock 实现**两种，经环境变量切换；
- prompt 模板的存放方式（独立文件 / 配置项 / 代码内）【暂定：由开发同学决定】；
- mock 检索（无 embedding key 时）：可用关键词重叠等简单相似度，接口形状与真实实现一致；
- mock 生成（无 LLM key 时）：返回固定模板拼接检索结果原文。

### 4.3 存储【暂定】

- 首选：PostgreSQL + pgvector（与目标架构一致，第一阶段即验证镜像兼容性）；
- 若 pgvector 在课程服务器架构验证中受阻，第一阶段允许退化为内存向量索引（进程内 numpy 余弦相似度），但**结构化条目仍存 PostgreSQL**，迭代一前必须迁回 pgvector。

### 4.4 示例数据规范（红线）

- **所有示例导师均为虚构人物**（如"张示例""李演示"），学院、方向可借用真实学科名称；
- 主页/论文链接一律使用 `example.com` 等保留域名；
- 数据文件命名或注释中明确标注"虚构示例数据"；
- 严禁将虚构信息关联到真实教师姓名（名誉权风险，见 AGENTS.md 禁忌）。

## 5. 前端要求

- 对话窗口为首页 `/` 的主体；消息区分用户/AI 气泡，AI 回答下方以卡片或列表展示出处（导师名 + 字段 + 链接，点击跳转到 `/mentors/:id`）；
- 等待响应期间显示加载状态（对齐 N4：AI 回答允许较长等待但必须有提示）；
- `session_id` 由前端生成并保存在浏览器本地（刷新后同一会话可继续），侧边栏可开启/切换/删除本地会话；
- 后端未就绪时前端可用 mock 数据开发（对齐前端架构约定）。

## 6. 验收标准

| # | 用例 | 预期结果 |
|---|------|----------|
| C1 | 提问与示例数据中某导师方向匹配的问题 | 返回回答，`references` 含该导师条目；回答内容与检索结果一致 |
| C2 | 提问知识库完全不相关的问题（如"食堂哪个窗口好吃"） | 返回"知识库中暂无相关信息"类提示，`no_relevant_info: true`，`references` 为空，无编造内容 |
| C3 | 提问需要横向比较的问题（如"A 和 B 的方向有什么区别，我该怎么选"） | 回答能同时引用**多条** references（验证"选择分析"所需的多引用组装能力；分析深度本期不作要求） |
| C4 | 点击回答中的出处链接 | 前端跳转到对应 `/mentors/:id` 详情页 |
| C5 | 不配置 LLM/embedding key 启动后端 | 服务正常启动，对话接口以 mock 实现返回，结构不变 |
| C6 | 空 message / 非法请求 | 返回 `code != 0` 与错误信息，不崩溃 |
| C7 | 服务重启后带旧 `session_id` 提问 | 视为新会话正常处理，不报错（历史不持久化） |

## 7. 已确认决策与开放问题

已确认：

- 第一阶段对话接口**无鉴权、游客可用**（尚未正式投入使用，暂无 token 开支顾虑；用户体系实现后再收紧）；
- 多轮对话上下文**未来支持、本期不实现**：多轮交互是提取用户兴趣偏好的重要输入，对推荐质量价值大；接口保留 `session_id` 字段作为扩展预留。

开放问题【暂定】：

1. LLM 与 embedding 使用哪家 API、key 的提供与保管方式——由后端开发同学与孙天宇讨论确定（涉及成本与滥用控制）；
2. 未来实现多轮时：上下文轮数 N 的取值、token 成本控制、与兴趣标签提取的结合方式。

## 附录：示例种子数据样例（虚构，供开发参考）

> 以下为虚构示例数据的字段与丰富度示范，**所有人物、主页、论文均为虚构**（链接使用保留域名 `example.com`）。字段对齐 `docs/spec/api.md` 第 1 节的导师条目定义。字段应尽量填丰富，否则验收时回答注定单薄。

```json
[
  {
    "id": 1,
    "name": "张示例",
    "title": "教授",
    "college": "信息科学技术学院",
    "major": "计算机科学与技术",
    "research_directions": ["计算机体系结构", "存算一体"],
    "topics": [
      "面向大模型推理的存算一体加速器架构",
      "近存计算中的数据流调度优化"
    ],
    "description": "（虚构）课题组 15 人，每年接收 2-3 名本科生参与科研，要求修过计算机组成原理，欢迎对硬件设计有兴趣的学生联系。",
    "homepage_url": "https://example.com/~zhangshili",
    "papers": [
      { "title": "A Processing-in-Memory Accelerator for LLM Inference (虚构)", "url": "https://example.com/papers/zhang-pim-2025" },
      { "title": "Dataflow Scheduling for Near-Memory Computing (虚构)", "url": "https://example.com/papers/zhang-nmc-2024" }
    ],
    "tags": ["体系结构", "硬件加速", "适合有数字电路基础的学生"],
    "status": "approved"
  },
  {
    "id": 2,
    "name": "李演示",
    "title": "副教授",
    "college": "信息科学技术学院",
    "major": "计算机科学与技术",
    "research_directions": ["自然语言处理", "大语言模型"],
    "topics": [
      "检索增强生成中的幻觉抑制",
      "中文领域大模型的知识注入方法"
    ],
    "description": "（虚构）课题组 20 人，设有面向本科生的科研训练项目，要求具备 Python 与机器学习基础，提供算力支持。",
    "homepage_url": "https://example.com/~liyanshi",
    "papers": [
      { "title": "Mitigating Hallucination in RAG via Citation Grounding (虚构)", "url": "https://example.com/papers/li-rag-2025" }
    ],
    "tags": ["NLP", "大模型", "组内有本科生科研项目"],
    "status": "approved"
  },
  {
    "id": 3,
    "name": "王样例",
    "title": "助理教授",
    "college": "信息科学技术学院",
    "major": "软件工程",
    "research_directions": ["软件工程", "程序分析"],
    "topics": [
      "大模型辅助代码生成的可靠性评估",
      "静态程序分析在智能合约审计中的应用"
    ],
    "description": "（虚构）新入职教师，课题组正在扩张，本科生进组门槛相对灵活，特别适合想尽早参与科研的低年级学生。",
    "homepage_url": "https://example.com/~wangyangli",
    "papers": [
      { "title": "Evaluating Reliability of LLM-Generated Code (虚构)", "url": "https://example.com/papers/wang-llmcode-2025" }
    ],
    "tags": ["软件工程", "AI4SE", "新入职教师、课题组正在扩张"],
    "status": "approved"
  }
]
```

样例设计说明：三位导师分属体系结构 / NLP / 软件工程三个方向，可分别支撑验收用例 C1（单导师命中）、C3（如"张示例和李演示的方向有什么区别"的多引用比较）、C2（与三者均不相关的问题）。
