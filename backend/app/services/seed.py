from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import KbDocument
from app.models.memory import UserMemory
from app.models.order import Order
from app.models.user import User
from app.rag.ingestion import ingest_document_into_db

SEED_DOCS = [
    {
        "filename": "refund_policy.md",
        "title": "售后服务与退款规则细则",
        "category": "after_sales",
        "content": (
            "【7天无理由退款规则】\n"
            "客户在购买本平台理财增值服务包或稳健理财A（冷静期内）及电商商品后，自购入之日起 7 天内（含第7天）可申请无理由全额原路退款，免收任何赎回或退单手续费。\n\n"
            "【超7天售后与争议工单规则】\n"
            "若订单购入已超过 7 天，系统不再支持自动无理由退款；若因产品异常、服务未履约或特殊原因需申请退回，须创建售后或投诉工单提交后台审核，经审核通过后按实际持有天数结算。\n\n"
            "【大额退款人工检验（HITL）与到账时效】\n"
            "单笔退款金额低于 ¥2,000 的合规订单，系统受理后自动进入打款队列；单笔退款金额达到或超过 ¥2,000 的订单，工具执行件将自动挂起并推送至后台【人工检验】队列，经坐席专员批准后 3-5 个工作日内原路退回原支付账户。"
        ),
    },
    {
        "filename": "wealth_product_faq.md",
        "title": "理财产品说明书与收益风险问答",
        "category": "wealth",
        "content": (
            "【稳健理财 A 核心要素】\n"
            "风险等级：R2（中低风险），起投金额 ¥10,000，业绩比较基准（历史参考年化区间）为 3.2% - 4.6%，购买后 7 天内属于冷静期可免费撤单退款，满 7 天后支持 T+1 工作日赎回到账。\n\n"
            "【季季盈增强债券产品核心要素】\n"
            "风险等级：R2（中低风险），起投金额 ¥10,000，最短持有锁定期为 90 天，业绩比较基准 3.6% - 5.1%。锁定期内不支持普通无理由退款，紧急资金需求需提交人工特殊工单评估。\n\n"
            "【监管合规风险提示要求】\n"
            "本平台所有理财产品均非银行存款，业绩比较基准不代表未来实际收益，不承诺保本保息。具体权利义务以签署的产品合同条款为准。"
        ),
    },
    {
        "filename": "account_opening_guide.md",
        "title": "账户开立、风险测评与安全保护指南",
        "category": "account",
        "content": (
            "【标准开户五步流程】\n"
            "1. 准备本人有效期内二代身份证原件；2. 填写基础身份与职业信息；3. 完成实时人脸识别或视频见证；4. 绑定本人一类银行储蓄卡并设置6位交易密码；5. 完成投资者风险承受能力测评（C1-C5）。全程约需 10-15 分钟。\n\n"
            "【风险测评有效期与匹配规则】\n"
            "个人风险测评结果有效期为 12 个月，过期后需重新测评方可申购新产品。C1/C2 稳健型客户默认仅可购买 R1/R2 级产品。\n\n"
            "【账户异常与被盗紧急处置】\n"
            "若客户发现异地异常登录、银行卡疑似盗刷或遭遇电信诈骗，客服系统须立即触发前置高危分流，第一时间转交后台人工安全专员执行临时冻结与核验。"
        ),
    },
]


async def seed_database_if_empty(db: AsyncSession) -> bool:
    user_count = await db.scalar(select(func.count()).select_from(User))
    if user_count and user_count > 0:
        return False

    now = datetime.now(timezone.utc)
    db.add_all(
        [
            User(
                id="user_001",
                username="user_001",
                display_name="林清扬",
                role="client",
                tier_label="R2 稳健认证客户",
                api_token="tok_user_001",
            ),
            User(
                id="user_002",
                username="user_002",
                display_name="陈明远",
                role="client",
                tier_label="R3 平衡认证客户",
                api_token="tok_user_002",
            ),
            User(
                id="agent_01",
                username="agent_01",
                display_name="苏晴 (高级坐席)",
                role="agent",
                tier_label="后台审批专员",
                api_token="tok_agent_01",
            ),
        ]
    )
    await db.flush()

    db.add_all(
        [
            Order(
                id="ORD-2026-881",
                user_id="user_001",
                product_name="稳健理财 A（冷静期内）",
                category="wealth",
                amount=10000.0,
                status="paid",
                purchased_at=now - timedelta(days=5),
                notes="购入第5天，处于7天无理由期内；金额≥2000退款将触发后台HITL检验",
            ),
            Order(
                id="ORD-2026-905",
                user_id="user_001",
                product_name="智能投顾尊享研究季卡",
                category="service",
                amount=1200.0,
                status="paid",
                purchased_at=now - timedelta(days=2),
                notes="购入第2天，小额订单支持快速建单",
            ),
            Order(
                id="ORD-2026-612",
                user_id="user_001",
                product_name="季季盈增强债券（90天锁定）",
                category="wealth",
                amount=50000.0,
                status="paid",
                purchased_at=now - timedelta(days=42),
                notes="已持有42天，超过7天无理由退款期",
            ),
            Order(
                id="ORD-2026-999",
                user_id="user_002",
                product_name="陈明远的私享专户订单",
                category="wealth",
                amount=80000.0,
                status="paid",
                purchased_at=now - timedelta(days=3),
                notes="用于测试 user_001 越权查询拦截",
            ),
        ]
    )

    db.add_all(
        [
            UserMemory(
                user_id="user_001",
                category="preference",
                fact_text="风险测评为 C2 稳健型，偏好中低风险（R2及以下）且流动性较好的产品",
                source_session_id="seed_init",
            ),
            UserMemory(
                user_id="user_001",
                category="history",
                fact_text="历史服务记录良好，近 12 个月无异常退单与恶意投诉记录",
                source_session_id="seed_init",
            ),
        ]
    )
    await db.flush()

    doc_count = await db.scalar(select(func.count()).select_from(KbDocument))
    if not doc_count:
        for d in SEED_DOCS:
            await ingest_document_into_db(
                db,
                filename=d["filename"],
                title=d["title"],
                category=d["category"],
                content=d["content"],
            )

    await db.commit()
    return True
