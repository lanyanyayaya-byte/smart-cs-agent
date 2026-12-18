from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app, lifespan


@pytest.mark.asyncio
async def test_full_architecture_pipelines():
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Health & Seeded Orders / Knowledge Docs
            r = await client.get("/health")
            assert r.status_code == 200

            orders_r = await client.get("/api/orders/me", headers={"X-User-Id": "user_001"})
            assert orders_r.status_code == 200
            orders = orders_r.json()
            assert any(o["id"] == "ORD-2026-881" for o in orders)
            assert not any(o["id"] == "ORD-2026-999" for o in orders)

            kb_r = await client.get("/api/knowledge/docs")
            assert kb_r.status_code == 200
            assert len(kb_r.json()["documents"]) >= 3

            # 2. Fast Hybrid RAG Knowledge QA (above threshold)
            rag_chat = await client.post(
                "/api/chat",
                headers={"X-User-Id": "user_001"},
                json={"message": "稳健理财A的起投金额和风险等级是多少？"},
            )
            assert rag_chat.status_code == 200
            rag_data = rag_chat.json()
            assert rag_data["rag_cutoff"] is False
            assert "10,000" in rag_data["response"] or "10000" in rag_data["response"] or "一万" in rag_data["response"]

            # 3. Threshold Cutoff (out-of-domain query -> zero hallucination gate)
            cutoff_chat = await client.post(
                "/api/chat",
                headers={"X-User-Id": "user_001"},
                json={"message": "如何用家用烤箱制作法式牛角可颂面包配方？"},
            )
            assert cutoff_chat.status_code == 200
            cutoff_data = cutoff_chat.json()
            assert cutoff_data["rag_cutoff"] is True

            # 4. Sensitive Risk Pre-Route Handoff
            risk_chat = await client.post(
                "/api/chat",
                headers={"X-User-Id": "user_001"},
                json={"message": "我银行卡和账户刚才被盗刷了！快救命！"},
            )
            assert risk_chat.status_code == 200
            assert risk_chat.json()["route_track"] == "sensitive_handoff"

            # 5. Compound ReAct + HITL Suspension + Backoffice Approval Loop
            hitl_chat = await client.post(
                "/api/chat",
                headers={"X-User-Id": "user_001"},
                json={"message": "帮我查下 ORD-2026-881 这笔一万块订单买了几天，按规则能退的话直接帮我提交退款工单"},
            )
            assert hitl_chat.status_code == 200
            hitl_data = hitl_chat.json()
            assert hitl_data["hitl_suspended"] is True
            approval_id = hitl_data["approval_id"]
            assert approval_id is not None

            # Approve in backoffice
            decide_r = await client.post(
                f"/api/tickets/approvals/{approval_id}/decide",
                json={"decision": "approved", "note": "核实处于7天冷静期内，准予原路退款"},
            )
            assert decide_r.status_code == 200
            assert decide_r.json()["status"] == "approved"

            # 6. Model Fallback Simulation (DeepSeek -> SiliconFlow Qwen) + Trace Waterfall Check
            await client.post("/api/monitor/simulate-failure", json={"enabled": True})
            try:
                fb_chat = await client.post(
                    "/api/chat",
                    headers={"X-User-Id": "user_001"},
                    json={"message": "开户流程需要准备什么材料？"},
                )
                assert fb_chat.status_code == 200
                fb_data = fb_chat.json()
                assert fb_data["fallback_used"] is True
                assert "Qwen" in (fb_data["model_used"] or "")

                trace_r = await client.get(f"/api/monitor/traces/{fb_data['trace_id']}")
                assert trace_r.status_code == 200
                assert len(trace_r.json()["spans"]) >= 3
            finally:
                await client.post("/api/monitor/simulate-failure", json={"enabled": False})
