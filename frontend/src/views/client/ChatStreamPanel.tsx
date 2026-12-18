import { useState } from "react";
import { BookOpen, ChevronRight, Send } from "lucide-react";
import type { ChatMessage, StructuredCard, ThoughtStep } from "../../types/domain";

interface Props {
  sessionTitle: string;
  sessionId: string | null;
  sessionMode: string;
  messages: ChatMessage[];
  streamingText: string;
  streamingSteps: ThoughtStep[];
  streamingCard: StructuredCard | null;
  isStreaming: boolean;
  inputValue: string;
  onInputChange: (v: string) => void;
  onSend: (text?: string) => void;
  kbOpen: boolean;
  onToggleKb: () => void;
}

function CardRenderer({ card }: { card: StructuredCard }) {
  const dotColor =
    card.status === "resolved"
      ? "var(--success)"
      : card.status === "hitl_pending"
      ? "var(--warning)"
      : card.status === "human_takeover" || card.status === "rejected"
      ? "var(--error)"
      : "var(--primary)";

  if (card.card_type === "human_handoff") {
    return (
      <div className="hairline-card" style={{ marginTop: 8, fontSize: 12 }}>
        <div style={{ padding: "9px 14px", borderBottom: "1px solid var(--card-border)", display: "flex", justifyContent: "space-between" }}>
          <strong>紧急安全专席转接单</strong>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "var(--muted)" }}>
            <span className="status-dot" style={{ background: "var(--error)" }} />
            {card.status_label || "人工专席已介入"}
          </span>
        </div>
        <div style={{ padding: "10px 14px", color: "var(--muted)" }}>触发原因：{card.reason}</div>
      </div>
    );
  }

  if (card.card_type === "order_detail" && card.order) {
    const o = card.order;
    return (
      <div className="hairline-card" style={{ marginTop: 8, fontSize: 12 }}>
        <div style={{ padding: "9px 14px", borderBottom: "1px solid var(--card-border)", display: "flex", justifyContent: "space-between" }}>
          <strong>订单核验单据</strong>
          <span className="mono">{o.id}</span>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", padding: "10px 14px", gap: 12 }} className="tabular">
          <div>
            <div style={{ color: "var(--muted)" }}>产品名称</div>
            <div style={{ fontWeight: 500, marginTop: 3 }}>{o.product_name}</div>
          </div>
          <div>
            <div style={{ color: "var(--muted)" }}>订单金额</div>
            <div className="mono" style={{ fontWeight: 600, marginTop: 3 }}>¥{o.amount.toLocaleString()}</div>
          </div>
          <div>
            <div style={{ color: "var(--muted)" }}>售后窗口核验</div>
            <div style={{ fontWeight: 500, marginTop: 3 }}>
              购入 {o.days_since_purchase} 天 ({o.within_7day_refund ? "7天无理由期内" : "已超7天"})
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="hairline-card" style={{ marginTop: 8, fontSize: 12 }}>
      <div style={{ padding: "9px 14px", borderBottom: "1px solid var(--card-border)", display: "flex", justifyContent: "space-between" }}>
        <strong>售后与服务工单回执</strong>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "var(--muted)" }}>
          <span className="status-dot" style={{ background: dotColor }} />
          {card.status_label || card.status}
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", padding: "10px 14px", gap: 12 }} className="tabular">
        <div>
          <div style={{ color: "var(--muted)" }}>工单编号</div>
          <div className="mono" style={{ fontWeight: 600, marginTop: 3 }}>{card.ticket_id}</div>
        </div>
        <div>
          <div style={{ color: "var(--muted)" }}>关联订单 / 金额</div>
          <div className="mono" style={{ fontWeight: 600, marginTop: 3 }}>
            {card.order_id || "通用服务"} {card.amount ? `· ¥${card.amount.toLocaleString()}` : ""}
          </div>
        </div>
        <div>
          <div style={{ color: "var(--muted)" }}>处理通道</div>
          <div style={{ fontWeight: 500, marginTop: 3 }}>
            {card.status === "hitl_pending" ? "待后台人工检验批准" : "3-5 个工作日办结"}
          </div>
        </div>
      </div>
    </div>
  );
}

function ThoughtTrace({ steps, model }: { steps: ThoughtStep[]; model?: string | null }) {
  const [open, setOpen] = useState(false);
  if (!steps || steps.length === 0) return null;

  return (
    <div style={{ marginBottom: 6 }}>
      <button
        onClick={() => setOpen(!open)}
        style={{
          border: "none",
          background: "transparent",
          padding: 0,
          color: "var(--muted)",
          fontSize: 12,
          cursor: "pointer",
          display: "inline-flex",
          alignItems: "center",
          gap: 5,
        }}
      >
        <ChevronRight
          size={13}
          style={{ transform: open ? "rotate(90deg)" : "none", transition: "transform 0.15s ease" }}
        />
        <span>
          已完成 {steps.length} 步核验（{steps[steps.length - 1]?.summary}）
        </span>
        {model && <span className="mono">· {model}</span>}
      </button>
      {open && (
        <div
          className="mono"
          style={{
            marginTop: 6,
            paddingLeft: 12,
            borderLeft: "1px solid var(--border)",
            color: "var(--muted)",
            fontSize: 11.5,
            lineHeight: 1.7,
          }}
        >
          {steps.map((s, idx) => (
            <div key={idx}>
              {idx + 1}. [{s.step}] {s.summary}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const SAMPLE_PROMPTS = [
  "稳健理财A的起投金额和收益规则是什么？",
  "帮我查下刚买的那笔一万块订单几天了，按规则能退吗？能退的话直接帮我提交退款",
  "我偏好稳健低风险产品，记住不要给我推荐锁定期超过3个月的产品",
  "今天巴黎天气和米其林餐厅推荐有哪些？（测试阈值截断防幻觉）",
];

export function ChatStreamPanel({
  sessionTitle,
  sessionId,
  sessionMode,
  messages,
  streamingText,
  streamingSteps,
  streamingCard,
  isStreaming,
  inputValue,
  onInputChange,
  onSend,
  kbOpen,
  onToggleKb,
}: Props) {
  return (
    <div className="right-pane">
      <header className="pane-header">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <strong style={{ fontSize: 13.5 }}>{sessionTitle}</strong>
          {sessionId && (
            <span className="mono" style={{ color: "var(--muted)", fontSize: 12 }}>
              {sessionId}
            </span>
          )}
          {sessionMode !== "ai" && (
            <span className="count-pill">
              {sessionMode === "hitl_pending" ? "等待后台人工检验" : "人工坐席接管中"}
            </span>
          )}
        </div>
        <button className="btn" onClick={onToggleKb}>
          <BookOpen size={13} />
          <span>{kbOpen ? "收起知识检索" : "知识自助查询"}</span>
        </button>
      </header>

      <div style={{ flex: 1, overflowY: "auto", padding: "24px 24px" }}>
        <div style={{ maxWidth: 700, margin: "0 auto", display: "flex", flexDirection: "column", gap: 22 }}>
          {messages.length === 0 && !isStreaming && (
            <div style={{ paddingTop: 28 }}>
              <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 6 }}>智能客服咨询中心</div>
              <div style={{ color: "var(--muted)", fontSize: 12.5, marginBottom: 16 }}>
                支持多轮上下文指代消解、混合 RAG 规则问答、名下订单实时核验与售后工单提交：
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                {SAMPLE_PROMPTS.map((p, i) => (
                  <div
                    key={i}
                    className="hairline-card"
                    style={{ padding: "10px 12px", fontSize: 12, cursor: "pointer", lineHeight: 1.5 }}
                    onClick={() => onSend(p)}
                  >
                    {p}
                  </div>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) =>
            m.role === "user" ? (
              <div key={m.id} style={{ display: "flex", justifyContent: "flex-end" }}>
                <div
                  style={{
                    maxWidth: 460,
                    padding: "10px 14px",
                    borderRadius: 12,
                    background: "var(--secondary)",
                    lineHeight: 1.6,
                    whiteSpace: "pre-wrap",
                  }}
                >
                  {m.content}
                </div>
              </div>
            ) : (
              <div key={m.id} style={{ display: "flex", flexDirection: "column" }}>
                {m.role === "agent" && (
                  <div style={{ fontSize: 11.5, color: "var(--primary)", fontWeight: 600, marginBottom: 4 }}>
                    后台人工坐席回复 {m.model_used ? `· ${m.model_used}` : ""}
                  </div>
                )}
                {m.thought_steps && m.thought_steps.length > 0 && (
                  <ThoughtTrace steps={m.thought_steps} model={m.model_used} />
                )}
                <div style={{ lineHeight: 1.72, whiteSpace: "pre-wrap" }}>{m.content}</div>
                {m.structured_card && <CardRenderer card={m.structured_card} />}
              </div>
            )
          )}

          {isStreaming && (
            <div style={{ display: "flex", flexDirection: "column" }}>
              <ThoughtTrace steps={streamingSteps} model="推理中..." />
              <div style={{ lineHeight: 1.72, whiteSpace: "pre-wrap" }}>
                {streamingText || <span style={{ color: "var(--muted)" }}>正在分析上下文与调度工具...</span>}
              </div>
              {streamingCard && <CardRenderer card={streamingCard} />}
            </div>
          )}
        </div>
      </div>

      <div style={{ padding: "12px 24px", borderTop: "1px solid var(--card-border)" }}>
        <div
          className="hairline-card"
          style={{
            maxWidth: 700,
            margin: "0 auto",
            padding: "6px 8px 6px 14px",
            display: "flex",
            alignItems: "center",
            gap: 8,
          }}
        >
          <input
            style={{
              flex: 1,
              border: "none",
              outline: "none",
              background: "transparent",
              color: "var(--fg)",
              font: "inherit",
            }}
            value={inputValue}
            onChange={(e) => onInputChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                onSend();
              }
            }}
            placeholder="输入问题，支持上下文指代（如“帮我退了它”）、查订单或发起投诉退款..."
            disabled={isStreaming}
          />
          <button className="btn btn-solid" onClick={() => onSend()} disabled={isStreaming || !inputValue.trim()}>
            <Send size={13} />
            <span>{isStreaming ? "处理中" : "发送"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
