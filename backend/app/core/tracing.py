"""
全链路追踪采集器（占位文件）
负责：生成并传播全局 trace_id，采集各阶段 Span（耗时、TTFT、Token、模型降级事件、RAG 检索分数与截断、工具重试与 HITL 耗时），落库驱动前端【监控】页并兼容 LangSmith / OpenTelemetry。
"""
