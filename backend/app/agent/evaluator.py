from __future__ import annotations

import json
from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.config import get_settings
from app.core.llm_gateway import get_model_gateway
from app.core.tracing import trace_span
from app.prompts import EVALUATOR_SYSTEM_PROMPT
from app.schemas.chat import EvaluatorOutput
from app.security.pii_masker import detect_forbidden_promises, mask_pii


async def evaluator_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """STEP 06: Validate result completeness, factual grounding, and compliance; retry up to max_retries."""
    settings = get_settings()
    emit = config.get("configurable", {}).get("emit")
    draft = state.get("draft_answer", "")
    retries = int(state.get("eval_retries", 0))

    async with trace_span("06.evaluator.result_judge") as sp:
        # 1. Fast deterministic forbidden financial promise check
        forbidden = detect_forbidden_promises(draft)
        if forbidden:
            sp.status = "warn"
            sp.model_used = "compliance_rule_gate"
            feedback = f"回复包含违规承诺词汇 {forbidden}，请删除违规用语并添加风险提示后重写。"
            sp.detail = {"passed": False, "attempt": retries + 1, "forbidden": forbidden}

            if retries + 1 >= settings.react_max_retries:
                safe_fallback = (
                    "您的业务诉求已记录。由于涉及专项合规核验，系统已为您转交人工专员进一步跟进处理，请留意工单通知。"
                )
                return {
                    "eval_passed": True,
                    "draft_answer": safe_fallback,
                    "eval_retries": retries + 1,
                }
            return {
                "eval_passed": False,
                "eval_feedback": feedback,
                "eval_retries": retries + 1,
            }

        # 2. LLM semantic & factual completeness verification when tools were executed
        tool_logs = state.get("tool_logs") or []
        if tool_logs and not state.get("hitl_suspended"):
            gw = get_model_gateway()
            eval_res, meta = await gw.ainvoke_structured(
                [
                    SystemMessage(content=EVALUATOR_SYSTEM_PROMPT),
                    HumanMessage(
                        content=(
                            f"【用户问题】：{state['user_message']}\n"
                            f"【工具执行记录】：{json.dumps(tool_logs, ensure_ascii=False)}\n"
                            f"【候选回复】：{draft}"
                        )
                    ),
                ],
                EvaluatorOutput,
                tier="fast",
            )
            sp.model_used = meta.model_used
            sp.fallback_from = meta.fallback_from
            sp.tokens = meta.prompt_tokens + meta.completion_tokens
            sp.detail = {
                "attempt": f"{retries + 1}/{settings.react_max_retries}",
                "passed": eval_res.passed,
                "issue": eval_res.missing_or_violation,
            }

            if not eval_res.passed and (retries + 1 < settings.react_max_retries):
                step_item = {
                    "step": "evaluator_retry",
                    "summary": f"结果自检未通过（第 {retries + 1} 次），正在自动修正：{eval_res.missing_or_violation[:40]}",
                }
                if emit:
                    await emit("thought_step", step_item)
                return {
                    "eval_passed": False,
                    "eval_feedback": eval_res.suggested_fix or eval_res.missing_or_violation,
                    "eval_retries": retries + 1,
                    "thought_steps": [*(state.get("thought_steps") or []), step_item],
                }
        else:
            sp.model_used = "rule_and_hitl_verify"
            sp.detail = {"attempt": f"{retries + 1}/{settings.react_max_retries}", "passed": True}

    sanitized = mask_pii(draft)
    return {
        "eval_passed": True,
        "draft_answer": sanitized,
    }
