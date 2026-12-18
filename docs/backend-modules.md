# 后端模块清单、数据模型与评估体系说明

本文档详细说明 `backend/` 下各子目录的文件规划、PostgreSQL + `pgvector` 核心数据表设计、HTTP/SSE 接口规划以及 `evals/` 离线评估方案。

---

## 一、后端目录与文件职责速查

### 1. 应用入口与配置（`app/` 根级）
- `main.py`：FastAPI 实例创建、CORS、生命周期（数据库连接池初始化）、路由注册与统一异常捕获。
- `config.py`：基于 `pydantic-settings` 统一管理环境变量（主/备/快三档模型配置、RAG 检索阈值、滑窗轮数、重试上限与熔断参数）。
- `database.py`：SQLAlchemy 2.0 `AsyncEngine`、`async_sessionmaker` 及请求级数据库 Session 依赖。

### 2. HTTP 接口层（`app/api/`）
- `auth.py`：登录认证与当前用户/坐席身份信息获取。
- `chat.py`：主对话接口（支持 SSE 流式返回推理摘要、文本增量与结构化单据卡片）。
- `sessions.py`：客户侧会话列表/新建/历史消息；后台侧查看待人工接管会话与切换接管模式。
- `orders.py`：客户侧查询本人订单列表与订单售后规则状态。
- `tickets.py`：客户侧查询工单进度与表单建单；后台侧流转工单状态、执行 HITL 人工检验（批准/驳回并触发 LangGraph 恢复）。
- `knowledge.py`：后台上传/重切分/删除 RAG 文档、动态调整有效检索分数阈值、增删改客户长期记忆、维护分意图系统指令。
- `monitor.py`：查询网关实时健康与熔断状态、聚合指标（P95 延迟、RAG 截断率、Token 节省比）及 Trace / Span 瀑布流明细。

### 3. Agent 编排层（`app/agent/`）
- `state.py`：`AgentState` 类型定义（消息流、`user_id`、`session_id`、路由结构、动态工具集、检索片段、重试计数、`trace_id`）。
- `context.py`：Stage 1 前置轻量上下文节点 + Stage 2 意图驱动业务上下文节点。
- `router.py`：结构化意图分类、多轮指代消解与高危敏感分流节点。
- `react.py`：ReAct 工具思考与调用循环节点。
- `evaluator.py`：拟回复完整性、事实一致性与合规自检回环节点（含最大重试保护）。
- `response.py`：最终流式文本与结构化业务卡片组装节点。
- `checkpoint.py`：基于 `langgraph-checkpoint-postgres` 的状态持久化与 HITL 断点恢复封装。
- `graph.py`：将上述节点与条件边编译为主工作流图。

### 4. 知识检索模块（`app/rag/`）
- `ingestion.py`：Markdown / PDF / TXT 解析、重叠滑窗分块、Embedding 向量化入库与全文检索分词索引更新。
- `retriever.py`：口语问题重写 + `pgvector` 向量检索与 PostgreSQL 全文关键词双路并行召回。
- `reranker.py`：RRF 倒数秩融合、重排序打分与分数阈值门控截断（无有效证据时不向 LLM 注入文档）。

### 5. 记忆模块（`app/memory/`）
- `short_term.py`：按滑动窗口截取近期对话，当历史超出 Token 阈值时增量生成/更新会话摘要。
- `long_term.py`：检索客户长期画像与偏好；回复完成后异步调用大模型提取新事实并对数据库执行新增、修改或删除。

### 6. 工具与统一执行件（`app/tools/`）
- `registry.py`：本地工具与 MCP 工具统一注册表，支持按意图标签动态筛选工具子集。
- `executor.py`：**工具统一执行中间件**（Schema 校验、服务端强注入 `user_id` 防越权、超时与指数退避重试、幂等键防重、高危操作触发 HITL 挂起）。
- `order_tools.py` / `ticket_tools.py` / `knowledge_tools.py`：分别对接 `services/order.py`、`services/ticket.py` 与 `rag/` 的薄封装工具定义。

### 7. 安全、业务服务、模型、Schema 与公共底座
- `app/security/`：`risk_detector.py`（敏感诉求与注入识别）、`pii_masker.py`（手机号/身份证/银行卡检测脱敏）、`permissions.py`（归属权校验）。
- `app/services/`：`auth.py`、`session.py`、`order.py`、`ticket.py`、`knowledge.py`、`monitor.py`、`events.py`（所有确定性业务与事务唯一落点）。
- `app/models/`：`user.py`、`session.py`、`memory.py`、`order.py`、`ticket.py`、`knowledge.py`、`trace.py`。
- `app/schemas/`：与 `api/` 及 LLM 结构化输出一一对应的 Pydantic 数据契约。
- `app/core/`：`llm_gateway.py`（大小模型分级 + 三级降级与熔断）、`retry.py`（退避重试与幂等工具）、`tracing.py`（全链路 Span 采集）、`exceptions.py`。
- `app/prompts/`：集中存放路由、分意图系统指令、RAG 重写、结果自检与长期记忆提炼模板。

---

## 二、PostgreSQL + `pgvector` 核心数据表规划

依托单一 PostgreSQL 实例统一承载关系事务、向量检索与追踪日志：

| 领域 | 规划表名 | 核心字段与职责说明 |
| :--- | :--- | :--- |
| **用户与会话** | `users` | `id`, `username`, `role` (`client` / `agent` / `admin`), 认证凭据 |
| | `sessions` | `id`, `user_id`, `title`, `mode` (`ai` / `human_takeover` / `hitl_pending`), 时间戳 |
| | `messages` | `id`, `session_id`, `role`, `content`, `structured_card` (JSONB), `trace_id` |
| **两层记忆** | `session_summaries` | `session_id`, `summary_text`, `covered_until_msg_id`（短期记忆超长自动压缩摘要） |
| | `user_memories` | `id`, `user_id`, `fact_text`, `category`, `embedding` (可选向量), `source_session_id`, `updated_at`（支持异步提取与后台人工增删改） |
| **订单与工单** | `orders` | `id` (如 `ORD-2026-881`), `user_id`, `product_name`, `amount`, `status`, `purchased_at` |
| | `tickets` | `id` (如 `TK-0518`), `user_id`, `session_id`, `order_id`, `type` (`refund` / `complaint` / `general`), `priority`, `status`, `summary`, `idempotency_key` (唯一索引) |
| | `ticket_approvals` | `id`, `ticket_id`, `session_id`, `tool_name`, `tool_payload` (JSONB), `status` (`pending` / `approved` / `rejected`), `reviewer_id`, `checkpoint_thread_id`（支撑 HITL 人工检验恢复） |
| **知识库 (RAG)** | `kb_documents` | `id`, `filename`, `status`, `chunk_count`, `created_at` |
| | `kb_chunks` | `id`, `document_id`, `chunk_index`, `content`, `embedding` (`VECTOR(1024)` HNSW 索引), `tsv` (`TSVECTOR` GIN 全文索引，支撑向量+关键词混合召回) |
| **追踪与策略** | `system_configs` | 动态持久化 `rag_score_threshold` 及各意图对应的 `system_prompt` 模板 |
| | `traces` | `trace_id`, `session_id`, `user_id`, `intent`, `route_track`, `has_fallback`, `total_duration_ms`, `total_tokens`, `status` |
| | `trace_spans` | `span_id`, `trace_id`, `parent_span_id`, `step_name`, `model_used`, `fallback_from`, `start_offset_ms`, `duration_ms`, `metadata_json` (JSONB，含 RRF 分数、工具出入参等) |

---

## 三、核心 API 接口规划概览

| 模块 | 方法与路径 | 说明 |
| :--- | :--- | :--- |
| **对话流** | `POST /api/chat/stream` | 发送消息并通过 SSE 流式接收推理步骤、回复增量与结构化卡片 |
| **会话管理** | `GET /api/sessions` / `POST /api/sessions` | 获取会话列表 / 创建新对话 |
| | `POST /api/sessions/{id}/takeover` | 后台坐席接管会话或发送人工回复 |
| **订单查询** | `GET /api/orders/me` | 前端客户查询本人订单列表与售后条件状态 |
| **工单与 HITL** | `GET /api/tickets` / `POST /api/tickets` | 查询工单列表（客户查本人，后台查队列）/ 直接创建工单 |
| | `POST /api/tickets/approvals/{id}/decide` | 后台人工检验 **批准 / 驳回** 高危工具调用，自动唤醒挂起的 LangGraph 线程 |
| **知识与策略** | `GET /api/knowledge/docs` / `POST /api/knowledge/docs` | RAG 文档列表、上传切分入库与删除 |
| | `PUT /api/knowledge/threshold` | 动态更新混合检索有效分数阈值 |
| | `GET / PUT / DELETE /api/knowledge/memories/{id}` | 后台查看、手动编辑或删除客户长期记忆 |
| | `GET / PUT /api/knowledge/prompts` | 查看与更新分意图动态系统指令 |
| **监控面板** | `GET /api/monitor/overview` | 模型网关熔断/降级状态与核心运行指标聚合 |
| | `GET /api/monitor/traces` / `GET /api/monitor/traces/{trace_id}` | 最近请求 Trace 列表与单次请求 Span 瀑布流详情 |

---

## 四、离线效果评估体系（`backend/evals/`）

每次调整 Prompt、分块策略、RRF 阈值或切换主备模型后，通过 `evals/` 目录下的 5 套独立基准集进行量化回归：

1. **`eval_rag.py`（`datasets/rag.jsonl`）**
   - 评估指标：`Recall@K`、`MRR`（RRF 重排效果），以及无答案问题在 `RAG_SCORE_THRESHOLD` 下的**有效截断率（防幻觉拒答准确率）**。
2. **`eval_intent.py`（`datasets/intent.jsonl`）**
   - 评估指标：含多轮省略/代词指代样本的指代消解准确率、意图分类 Macro-F1、`need_tools` 分流准确率。
3. **`eval_risk.py`（`datasets/risk.jsonl`）**
   - 评估指标：高危诉求与注入样本的前置转人工召回率、正常售后投诉样本的误拦率、PII 脱敏覆盖率（要求 100%）。
4. **`eval_tools.py`（`datasets/tool_calling.jsonl`）**
   - 评估指标：Stage 2 动态工具筛选召回率、工具选择与参数构造准确率、跨用户越权请求在 `executor.py` 的拦截率。
5. **`eval_agent.py`（`datasets/end_to_end.jsonl`）**
   - 评估指标：端到端任务完成率（知识问答、查单核验、工单创建与 HITL 挂起）、平均端到端延迟与单轮平均 Token 消耗；评估报告输出至 `evals/results/`。
