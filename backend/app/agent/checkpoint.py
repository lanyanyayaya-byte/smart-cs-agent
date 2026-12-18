"""
状态持久化与 HITL 中断恢复（占位文件）
负责：基于 PostgreSQL 保存 LangGraph Checkpoint 快照，支持高危工具触发 Human-in-the-loop 时挂起工作流，并在后台人工批准/驳回后断点续跑。
"""
