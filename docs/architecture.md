# 系统架构与全链路编排设计说明

> 配套可视化蓝图：可在浏览器打开 [prototypes/1_全链路架构流程图.html](./prototypes/1_全链路架构流程图.html) 自由拖拽、缩放或导出高清架构图。

---

## 一、分层架构与单向依赖关系

系统采用**前后端分离 + 后端模块化单体**结构，严格保持自上而下的单向调用关系：

```text
前端 React 三视图 (前端客户区 / 后台坐席与RAG管理 / 监控面板)
        │  HTTP REST + SSE 流式通道
        ▼
api/ (FastAPI 接口层：身份认证、参数校验、SSE 响应封装)
        │
        ├───────────────────────────────┐ (前端/后台按钮直调确定性接口)
        ▼                               │
agent/ (LangGraph 工作流大脑)            │
  ├── rag/      (混合检索 + RRF + 阈值)   │
  ├── memory/   (短期滑窗压缩 + 长期记忆) │
  ├── security/ (敏感识别 + PII 脱敏)    │
  └── tools/    (统一执行件 executor.py) │
        │                               │
        ▼                               ▼
services/ (确定性业务逻辑层：订单、工单、HITL 审批、知识管理、事件通知)
        │
        ▼
models/ + database.py (SQLAlchemy 2.0 异步 ORM 与事务控制)
        │
        ▼
PostgreSQL 16 + pgvector (统一承载关系型业务单据 + 知识库向量与全文索引 + Trace 记录)
```

**关键架构约束**：
- **前后台与 Agent 逻辑零分叉**：`tools/` 中的工具函数绝不直接操作 `models/`，必须委托给 `services/`。无论用户是在聊天窗说“帮我申请退款”（经由 `agent -> tools -> services/ticket.py`），还是在前端订单卡片直接点击“申请工单”按钮（经由 `api/tickets.py -> services/ticket.py`），执行的都是**完全同一套业务校验、幂等保护与数据库事务**。

---

## 二、LangGraph 核心编排主链路（STEP 01 ~ STEP 08）

单次对话请求进入 `agent/graph.py` 后，按以下 8 个逻辑步骤流转：

### STEP 01：前置轻量上下文构建（`agent/context.py` - Stage 1）
- **设计动机**：在尚不知道用户本轮意图前，若全量检索长期记忆、加载全部业务 Prompt 与所有工具 Schema，既浪费大量 Token 又容易造成上下文干扰；但若完全无上下文，则无法理解*“那帮我把它退了吧”*这类多轮指代。
- **执行内容**：
  1. 从 `memory/short_term.py` 读取当前会话的**最近 N 轮滑动窗口原文**及更早对话的**自动压缩摘要**；
  2. 从认证层绑定可信登录态 `user_id` 写入 `AgentState`（供后续工具执行件强制校验，不可被大模型篡改）。

### STEP 02：结构化意图识别与前置风险分流（`agent/router.py` + `security/risk_detector.py`）
- 通过 `core/llm_gateway.py` 调用**轻量小快模型**，结合 Stage 1 上下文完成**指代消解**，输出严格遵循 Pydantic Schema 的结构化路由结果：
  - `intent`：业务意图类别（如 `knowledge_qa`、`order_inquiry`、`after_sales_ticket`、`complaint` 等）；
  - `rewritten_query`：补全上下文指代后的独立清晰问题；
  - `need_tools`：是否需要调用业务工具或执行多步复合核验；
  - `risk_flag`：是否命中高危敏感诉求（如账户被盗申诉、极端情绪升级、违规诱导）。
- **条件路由分流**：
  - 若 `risk_flag == True` ➔ **前置敏感分流**：不进入工具调用，直接通过 `services/session.py` 将会话标记为“待人工接管”并通知后台工作台；
  - 若正常放行 ➔ 进入 **STEP 03**。

### STEP 03：后置业务上下文按需组装（`agent/context.py` - Stage 2）
- 依据 STEP 02 明确的 `intent` 执行精准装配：
  1. **专项系统指令**：从 `prompts/system_intents.md` 挂载该意图专属的业务规则指令；
  2. **长期记忆读取**：从 `memory/long_term.py` 检索该 `user_id` 与当前业务相关的历史画像/偏好事实；
  3. **动态工具挂载**：通过 `tools/registry.py` 仅筛选当前意图所需的本地工具与 MCP 工具集合（减少无关工具干扰并节省约 40% Prompt Token）。
- **双车道分发**：
  - `need_tools == False`（纯知识/政策问答）➔ 走 **STEP 04A 混合 RAG 快车道**；
  - `need_tools == True`（查订单、建工单、或“查订单天数+查退款规则”复合任务）➔ 走 **STEP 04B ReAct 工具通道**。

### STEP 04A：混合 RAG 检索与阈值截断快车道（`rag/`）
1. **问题重写（`retriever.py`）**：将口语化提问改写为检索友好型查询式；
2. **双路混合召回（`retriever.py`）**：并行执行 `pgvector` 余弦相似度语义检索 + PostgreSQL 关键词全文检索（兼顾语义泛化与专有名词/单号精确匹配）；
3. **RRF 融合与重排（`reranker.py`）**：采用倒数秩融合（Reciprocal Rank Fusion）合并双路候选集并进行相关性重排；
4. **分数阈值截断（核心防幻觉机制）**：
   - 最高重排得分 `>= RAG_SCORE_THRESHOLD`：将有效证据片段送入 **STEP 07** 受控生成回答并附上引用来源；
   - 最高重排得分 `< RAG_SCORE_THRESHOLD`：**绝不将低相关废文档上传给大模型**，直接走确定性“未检索到明确政策依据”话术，并提供一键转人工或创建咨询工单入口。

### STEP 04B & STEP 05：ReAct 工具循环与工具统一执行件（`agent/react.py` + `tools/executor.py`）
- **复合问题统一解耦**：由于 `tools/knowledge_tools.py` 将上述混合 RAG 检索也封装为了标准工具 `rag_search`，当用户提出*“查下我刚买的一万块订单几天了，按规则能退吗？能退就帮我退了”*这类复合诉求时，ReAct 循环可依次调用 `order_query` ➔ `rag_search` ➔ `create_ticket`，无需在固定 RAG 节点与 ReAct 节点之间设计复杂的交叉跳转线。
- **工具统一执行件（`tools/executor.py`）的五道关卡**：
  1. **格式与 Schema 校验**：校验大模型生成的参数类型与必填项，错误则封装为结构化提示返回模型自修正；
  2. **越权安全控制**：涉及个人资产的工具（查订单、申请退款、查工单），**一律由执行件从 `AgentState` 强制覆盖注入服务端认证 `user_id`**，杜绝越权访问他人数据；
  3. **超时与指数退避重试**：结合 `core/retry.py` 对外部接口/MCP 瞬态网络抖动执行限时与退避重试；
  4. **写操作幂等保护**：对建工单、发起退款等写操作校验 `session_id + action + target_id` 幂等键，防止重试或模型重复调用导致重复建单；
  5. **Human-in-the-loop（HITL）人工检验挂起**：当工具动作命中高风险策略（如执行大额原路退款），通过 LangGraph `interrupt` + `agent/checkpoint.py` 将状态持久化至 PostgreSQL 并挂起工作流，在后台待办队列生成人工检验单；待后台坐席点击“批准”或“驳回”后，从断点恢复继续执行。

### STEP 06：对结果进行判断（`agent/evaluator.py`）
- 对 ReAct 汇总的拟回复内容执行质量与安全自检：
  - 是否完整回应了用户的全部子问题、事实是否与工具返回一致；
  - 经 `security/pii_masker.py` 检查是否残留未脱敏隐私或越权赔付承诺。
- **自检回环与防死循环安全阀**：
  - **通过** ➔ 进入 **STEP 07**；
  - **不通过且 `retry_count < REACT_MAX_RETRIES`（默认 3 次）** ➔ 携带具体缺失/违规原因打回 **STEP 04B** 重新规划；
  - **连续 3 次不通过** ➔ 强制跳出循环，自动降级创建人工跟进工单并给出安抚提示。

### STEP 07：回复生成与结构化卡片交付（`agent/response.py`）
- 通过 SSE 向前端流式推送回复文本，同时按需下发结构化业务卡片载荷（订单核验卡、工单受理回执卡、HITL 后台审批等待卡），供前端直接渲染交互组件。

### STEP 08：回复后异步持久化与长期记忆提取（非阻塞后置管线）
- 在主响应流结束**之后**于后台异步触发，避免增加用户等待耗时：
  1. 持久化本轮短期对话，若总 Token 超过窗口阈值则异步生成增量压缩摘要；
  2. 调用小快模型审视本轮对话是否暴露了值得长期保留的用户偏好/关键事实，自动决策执行长期记忆的 **新增（ADD）、更新（UPDATE）或删除（DELETE）**（后台管理员亦可在管理界面人工修正或删除）。

---

## 三、两大全局横切底座

### 1. 模型网关与三级熔断降级（`core/llm_gateway.py`）
所有节点的 LLM 调用统一收口至 `ModelGateway`：
- **按节点职责分级（成本与延迟优化）**：
  - `FAST` 档（小快模型）：`STEP 02 意图路由`、`STEP 04A 问题重写`、`短期摘要压缩`、`STEP 08 异步长期记忆提取`。
  - `PRIMARY` 档（主力推理模型）：`STEP 04B ReAct 规划`、`STEP 06 结果判断`、`STEP 07 复杂回复生成`。
- **三级异常自动降级与熔断器（高可用保障）**：
  1. **Tier-1 主模型**调用出现首字/总耗时超时、HTTP `429` 限流、`5xx` 错误或结构化输出连续解析失败时，**自动无缝切换至 Tier-2 异构厂商备用模型**，并在当前 Span 中记录降级事件；
  2. **熔断器（Circuit Breaker）**：若 Tier-1 在统计窗口内连续失败达到阈值（如 5 次），自动开启 60 秒熔断（期间请求直走 Tier-2，避免每次白等超时），窗口结束后半开探测自动恢复；
  3. **Tier-3 极端兜底**：当主备模型同时不可用时，自动退化为关键词 FAQ 匹配或直接调用 `services/ticket.py` 创建“系统繁忙待人工回访”工单，确保客户端绝不出现未捕获崩溃。

### 2. 全链路追踪采集（`core/tracing.py`）
- 每次请求分配全局 `trace_id`，通过统一上下文管理器记录每个阶段的子 `Span`：
  - 基础指标：开始时间、耗时（ms）、首字延迟（TTFT）、Prompt/Completion Tokens；
  - 领域指标：模型实际档位与降级原因、混合检索向量分/关键词分/RRF 分及是否触发阈值截断、工具重试次数与 HITL 挂起耗时。
- 数据写入 PostgreSQL `traces` / `trace_spans` 表，由 `api/monitor.py` 直接提供给前端 **【监控】** 视图渲染瀑布流，同时支持开启环境变量无缝同步至 LangSmith。

---

## 四、典型端到端调用流程示例：创建工单

### 场景 A：客户在聊天框通过 Agent 发起投诉/退款工单（9 步链路）
1. **`api/chat.py`**：接收聊天请求，校验登录身份提取 `user_id`，开启 `trace_id` 与 SSE 流；
2. **`agent/graph.py`**：经 `context.py`（Stage 1）组装最近滑动窗口对话，启动 LangGraph 工作流；
3. **`agent/router.py`**：识别为售后退款/投诉工单任务（`need_tools=True`），进入 Stage 2 挂载售后 Prompt 与工单/订单工具集；
4. **`agent/react.py`**：主力模型核验上下文后决策调用 `create_ticket` 工具；
5. **`tools/executor.py`**：校验参数 Schema、强注入服务端 `user_id`、检查幂等键（若属高危大额直退则在此挂起 Checkpoint 等待后台 HITL 批准）；
6. **`tools/ticket_tools.py`**：将工具参数转换为业务服务入参并调用 `services/ticket.py`；
7. **`services/ticket.py`**：执行确定性业务规则校验、状态初始化与数据库事务；
8. **`models/ticket.py`**：将工单主记录及流转日志持久化至 PostgreSQL；
9. **`services/events.py`**：事务提交后分发状态变更通知，后台工作队列实时出现新工单，Agent 经 `evaluator.py` 校验通过后向前端推送工单回执卡片。

### 场景 B：客户或坐席在界面直接点击按钮操作工单
- `前端按钮 ➔ api/tickets.py ➔ services/ticket.py ➔ models/ticket.py (PostgreSQL) ➔ services/events.py`
- 绕过 LLM 推理开销，但底层与 Agent 完全复用 `services/ticket.py` 的同一套校验、状态流转与事件通知逻辑。
