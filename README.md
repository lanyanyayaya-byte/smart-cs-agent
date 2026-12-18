# 智能客服 Agent 系统（客服agent）

> 以 **LangGraph 工作流编排 + 混合 RAG 检索 + 统一工具执行件 + 工单/人工检验（HITL）前后台闭环 + 模型熔断降级 + 全链路追踪** 为核心的模块化单体 LLM Agent 应用。

---

## 一、项目设计目标与核心特性

本项目面向真实企业级客服与售后业务场景（订单核验、政策知识问答、投诉/退款工单流转、高风险操作人工审批），采用**职责边界清晰的模块化单体架构**，在保持工程精简的同时覆盖生产级 Agent 的关键环节：

1. **两阶段上下文工程（`agent/context.py`）**
   - **意图识别前（Stage 1 轻量上下文）**：仅携带短期记忆（滑动窗口 + 超长历史自动摘要压缩）与可信登录态 `user_id`，以极低开销支撑多轮指代消解。
   - **意图识别后（Stage 2 业务上下文）**：明确业务意图后，按需挂载专项系统指令（System Prompt）、读取相关长期用户记忆，并动态筛选当前意图所需的工具集。
2. **工业级混合 RAG 与防幻觉门控（`rag/`）**
   - 问题重写 ➔ 向量语义检索（`pgvector`）+ 关键词检索（双路召回）➔ RRF 倒数秩融合与重排序 ➔ **分数阈值截断**（低于阈值无有效证据时绝不上传给大模型，直接触发安全拒答或引导人工）。
3. **快慢双通道与统一工具执行件（`agent/react.py` + `tools/executor.py`）**
   - 纯知识咨询走**固定 RAG 快车道**低延迟直答；查订单、建工单及“先查单再核对政策”的复合任务走 **ReAct 工具通道**（RAG 亦封装为标准工具按需调用，兼容 MCP 协议）。
   - 所有工具统一经由 `executor.py` 执行：**参数 Schema 校验、服务端强注入 `user_id` 防越权、超时与指数退避重试、写操作幂等键保护、高危动作触发 Human-in-the-loop（HITL）挂起等待后台人工检验**。
4. **结果自检回环与异步记忆沉淀（`agent/evaluator.py` + `memory/long_term.py`）**
   - 回复发出前校验完整性与合规脱敏，不通过则打回 ReAct 重试（设 `max_retries=3` 防死循环）；回复发出后**异步调用大模型提取用户长期记忆**，在后端执行新增、修改或删除，不阻塞主链路响应。
5. **前后台共用确定性业务层（`services/`）**
   - 无论是客户在对话框通过 Agent 发起工单，还是前端/后台直接点击按钮调用 REST 接口，底层均复用同一套 `services/` 事务与状态机逻辑，确保业务规则一致。
6. **模型分级路由、三级熔断降级与全链路追踪（`core/`）**
   - 轻量节点（路由/重写/压缩/记忆提炼）走小快模型，核心推理节点走主力模型；遇超时、`429`、`5xx` 或结构化解析失败自动降级至异构厂商备模型并支持熔断保护。
   - 全局 `trace_id` 采集节点级 Span 落库，直接驱动前端 **【监控】** 视图的时间轴瀑布流，同时兼容 LangSmith 追踪。
7. **一体化三视图前端工作台（`frontend/`）**
   - 单应用底部三栏无缝切换 **前端（客户对话 / 自助查订单 / 查工单 / 知识抽屉）**、**后台（工单池 / 敏感接管 / HITL 人工检验 / 底部 RAG 透视条 / RAG 文档与长期记忆管理）** 与 **监控（全链路 Span 瀑布图 / 模型降级面板）**。

---

## 二、技术栈选型

| 层次 | 技术选型 | 用途说明 |
| :--- | :--- | :--- |
| **前端** | React + TypeScript + Vite | 一体化三视图工作台（前端 / 后台 / 监控），支持 SSE 流式输出与结构化单据卡片 |
| **后端 API** | FastAPI | 异步 HTTP 接口、依赖注入鉴权与 SSE 流式响应推送 |
| **Agent 编排** | LangGraph | 有向状态图编排、条件路由、ReAct 循环及基于 PostgreSQL 的 Checkpoint 中断恢复 |
| **数据与向量库** | PostgreSQL 16 + `pgvector` | 统一存储业务表（订单、工单、会话、长期记忆、Trace）与知识库向量分块，减少多库运维复杂度 |
| **ORM 与迁移** | SQLAlchemy 2.0 (Async) + Alembic | 异步数据库访问、事务控制与表结构版本演进 |
| **工具协议** | 本地业务工具 + MCP | 统一工具注册、按意图动态挂载与标准化外部工具接入 |
| **观测与评估** | 本地 Trace/Span 表 + LangSmith + `evals/` | 在线全链路耗时/降级可视化监控 + 离线 5 维自动化效果评估 |

---

## 三、项目整体目录结构

```text
客服agent/
├── README.md                        # 项目总览与工程规范主文档（本文档）
├── docker-compose.yml               # 开发环境基础设施编排模板（PostgreSQL + pgvector）
├── .gitignore
│
├── docs/                            # 架构设计与模块规范说明文档
│   ├── architecture.md              # 全链路编排架构、模型降级、追踪与调用流程详解
│   ├── backend-modules.md           # 后端各模块文件职责、数据库表规划、接口与评估规范
│   ├── frontend-design.md           # 前端三视图布局规范与 SSE 流式交互协议
│   └── prototypes/                  # 离线可交互视觉蓝图（双击可在任意浏览器打开）
│       ├── 1_全链路架构流程图.html
│       └── 2_前端三视图布局原型.html
│
├── backend/                         # Python 后端工程
│   ├── app/                         # 核心应用代码（当前为职责占位骨架）
│   │   ├── main.py                  # FastAPI 应用入口
│   │   ├── config.py                # 环境变量、模型分级及系统阈值配置
│   │   ├── database.py              # PostgreSQL + pgvector 连接与事务管理
│   │   ├── api/                     # HTTP 接口层（auth, chat, sessions, orders, tickets, knowledge, monitor）
│   │   ├── agent/                   # LangGraph 核心编排（graph, state, context, router, react, evaluator, response, checkpoint）
│   │   ├── rag/                     # 知识检索模块（ingestion, retriever, reranker）
│   │   ├── memory/                  # 记忆模块（short_term 滑窗压缩, long_term 长期记忆增删改）
│   │   ├── tools/                   # 工具模块（registry 动态加载/MCP, executor 统一执行件, 订单/工单/知识工具）
│   │   ├── security/                # 安全与风险控制（risk_detector, pii_masker, permissions）
│   │   ├── services/                # 确定性业务逻辑（auth, session, order, ticket, knowledge, monitor, events）
│   │   ├── models/                  # SQLAlchemy 数据库表模型
│   │   ├── schemas/                 # Pydantic 接口与结构化输出数据结构
│   │   ├── core/                    # 公共基础设施（llm_gateway 模型网关与降级, retry, tracing, exceptions）
│   │   └── prompts/                 # 集中式 Prompt 模板
│   ├── alembic/                     # 数据库迁移目录
│   ├── scripts/                     # 模拟订单、账号与种子知识库初始化脚本
│   ├── tests/                       # 自动化功能与接口测试
│   ├── evals/                       # Agent 离线效果评估（datasets/ 5 类评测集 + 5 个评测脚本 + results/）
│   ├── .env.example                 # 环境变量配置模板
│   ├── pyproject.toml               # Python 依赖声明
│   └── Dockerfile                   # 后端容器部署模板
│
└── frontend/                        # React 前端工程（三视图一体化工作台骨架）
    ├── src/
    │   ├── App.tsx                  # 底部三栏全局导航切换容器（前端 | 后台 | 监控）
    │   ├── views/
    │   │   ├── client/              # 视图 01：客户对话、个人订单/工单、知识自助抽屉
    │   │   ├── backoffice/          # 视图 02：工单池、敏感接管、HITL 人工检验、RAG 透视条与知识策略管理
    │   │   └── monitor/             # 视图 03：全链路 Span 瀑布流与模型熔断降级监控面板
    │   ├── services/                # HTTP 与 SSE 流式客户端封装
    │   └── types/                   # 领域数据结构类型定义
    ├── .env.example
    ├── package.json
    └── Dockerfile
```

---

## 四、核心模块职责边界（负责什么 vs 不负责什么）

在后续编写具体代码时，严格遵守以下分层边界以防止代码腐化：

| 目录 | 负责什么 | 明确不负责什么 |
| :--- | :--- | :--- |
| **`api/`** | 接收前端 HTTP/SSE 请求、入参校验、登录身份解析 | 具体业务事务实现、SQL 查询拼装 |
| **`agent/`** | LangGraph 工作流编排、两阶段上下文调度、路由与 ReAct 决策 | 直接操作业务数据库表、手写订单/工单落库逻辑 |
| **`tools/`** | 将 `services/` 与 `rag/` 封装为标准工具，通过 `executor.py` 统一做安全、重试、幂等与 HITL 拦截 | 重复编写业务校验与数据读写逻辑 |
| **`services/`** | 执行确定性业务逻辑与事务（订单核验、工单流转、审批、知识管理），保证前后台与 Agent 一致 | 大模型提示词拼装、多步推理编排 |
| **`rag/`** | 文档切分、混合召回（向量+关键词）、RRF 重排与分数阈值证据门控 | 工单流转等业务流程处理 |
| **`memory/`** | 会话短期滑动窗口/增量压缩、长期用户记忆检索与异步提炼 | 订单/工单等核心业务单据持久化 |
| **`security/`** | 敏感诉求识别、PII 隐私检测与脱敏、资源归属权限规则 | 具体业务功能实现 |
| **`models/`** | 定义 SQLAlchemy 数据库表结构与 `pgvector` 索引映射 | 接口入参校验 |
| **`schemas/`** | 定义 API 传输契约与 LLM 结构化输出 Pydantic 模型 | 数据库持久化操作 |
| **`core/`** | 模型网关分级与熔断降级、通用退避重试、全链路 Span 追踪采集 | 具体业务规则处理 |

### 架构克制原则：当前阶段暂不引入的目录

为避免过度设计，以下目录在当前精简架构中**明确不引入**：
- **`repositories/`**：初期直接在 `services/` 内完成 SQLAlchemy 事务与查询，避免无意义的透传样板代码。
- **`workers/`**：回复后的异步长期记忆提炼与摘要压缩直接通过 FastAPI `BackgroundTasks` / `asyncio` 执行，暂不引入 Celery 等重型队列。
- **`middlewares/`**：鉴权、追踪等轻量横切逻辑统一收敛于 `core/` 与 FastAPI 依赖注入中。
- **`multi_agents/`**：通过“结构化路由 + 快慢双通道单主图（固定 RAG / ReAct 循环）”即可清晰解决全部客服场景，避免多 Agent 循环通信带来的不可控延迟与 Token 浪费。
- **`cache/`**：PostgreSQL 初期完全满足会话与配置读写性能，出现实际瓶颈后再按需引入 Redis。
- **`microservices/`**：模块化单体 + 严格分层已具备极高可维护性，无需拆分为多微服务。
- **`observability/`**：直接通过 `core/tracing.py` 本地轻量表（支撑自建【监控】视图）配合 LangSmith 即可满足全链路追踪需求。

---

## 五、详细设计文档与视觉原型索引

- **[docs/architecture.md](./docs/architecture.md)** — 系统整体分层、LangGraph 节点全链路编排、模型降级状态机、全链路追踪与“创建工单”9 步端到端流程说明。
- **[docs/backend-modules.md](./docs/backend-modules.md)** — 后端各目录逐文件职责、PostgreSQL + `pgvector` 核心数据表规划、API 接口清单与 `evals/` 评估方案。
- **[docs/frontend-design.md](./docs/frontend-design.md)** — 前端三视图（前端 / 后台 / 监控）页面框架布局规范与 SSE 流式卡片交互协议。
- **离线可交互原型**（双击可在本地浏览器直接打开）：
  - [docs/prototypes/1_全链路架构流程图.html](./docs/prototypes/1_全链路架构流程图.html)
  - [docs/prototypes/2_前端三视图布局原型.html](./docs/prototypes/2_前端三视图布局原型.html)

---

## 六、建议的后续编码推进顺序

框架与文档确认无误后，建议按以下 6 个里程碑自底向上逐步填充代码：

1. **Milestone 1 — 数据底座与确定性业务服务**：完成 `database.py`、`models/`、Alembic 迁移、`services/order.py` 与 `services/ticket.py`，并用 `scripts/seed_mock_data.py` 灌入测试数据。
2. **Milestone 2 — 公共底座（模型网关与追踪）**：实现 `core/llm_gateway.py`（分级调用 + 故障自动降级 + 熔断器）与 `core/tracing.py`（`trace_id` 与 Span 采集落库）。
3. **Milestone 3 — 混合 RAG 与两层记忆模块**：实现 `rag/`（双路检索 + RRF + 阈值截断）与 `memory/`（短期滑窗压缩 + 长期记忆异步提炼增删改）。
4. **Milestone 4 — 工具统一执行件与 LangGraph 主图**：实现 `tools/executor.py`（防越权、退避重试、幂等、HITL 挂起）与 `agent/graph.py` 全链路节点装配及 `checkpoint.py` 恢复。
5. **Milestone 5 — API 层与 React 三视图联调**：打通 `api/chat.py` SSE 流式接口及 `orders / tickets / knowledge / monitor` 接口，完成前端三个视图联调。
6. **Milestone 6 — 自动化测试与离线评测**：填充 `tests/` 与 `evals/datasets/*.jsonl`，跑通 5 项离线效果基线评估。
