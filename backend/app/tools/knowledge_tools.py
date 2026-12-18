from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from app.rag.reranker import run_hybrid_rag_pipeline
from app.tools.registry import RegisteredTool, ToolExecutionContext, tool_registry


class SearchKnowledgeArgs(BaseModel):
    query: str = Field(..., description="需要检索的业务规则或政策关键词，例如：购买5天无理由退款规则与手续费")


async def _handle_search_kb(ctx: ToolExecutionContext, args: SearchKnowledgeArgs) -> dict[str, Any]:
    rag_res = await run_hybrid_rag_pipeline(
        ctx.db,
        args.query,
        threshold=ctx.rag_threshold,
        top_k=3,
        rewrite=False,
    )
    if not rag_res.passed_threshold:
        return {
            "passed_threshold": False,
            "top_score": rag_res.top_score,
            "threshold": rag_res.threshold,
            "evidence": [],
            "notice": "知识库未检索到高于阈值的可靠依据，请勿编造规则，可引导客户提交人工咨询工单。",
        }
    return {
        "passed_threshold": True,
        "top_score": rag_res.top_score,
        "threshold": rag_res.threshold,
        "rag_chunks": rag_res.chunks,
        "evidence": [
            {"source": f"{c['filename']}#{c['chunk_index']}", "score": c["final_score"], "content": c["content"]}
            for c in rag_res.chunks
        ],
    }


tool_registry.register(
    RegisteredTool(
        name="search_knowledge_base",
        description="混合检索企业知识库与售后/理财规则条款（向量 + BM25 + RRF重排 + 阈值过滤）。复合问题核对政策时调用。",
        args_schema=SearchKnowledgeArgs,
        handler=_handle_search_kb,
        intents={"order_inquiry", "after_sales_refund", "complaint_ticket", "knowledge_qa"},
        source="mcp",
        is_write_op=False,
    )
)
