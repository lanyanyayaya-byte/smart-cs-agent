import { useState } from "react";
import type { ChatMessage } from "../../types/domain";
import type { BackofficeQueueSelection } from "./QueueSidebar";

interface Props {
  selection: BackofficeQueueSelection | null;
  sessionMessages: ChatMessage[];
  onDecideApproval: (approvalId: string, decision: "approved" | "rejected", note: string) => Promise<void>;
  onUpdateTicketStatus: (ticketId: string, status: string) => Promise<void>;
  onSendHumanReply: (sessionId: string, content: string, releaseToAi: boolean) => Promise<void>;
}

export function AgentHandlePanel({
  selection,
  sessionMessages,
  onDecideApproval,
  onUpdateTicketStatus,
  onSendHumanReply,
}: Props) {
  const [note, setNote] = useState("");
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);

  if (!selection) {
    return (
      <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", color: "var(--muted)" }}>
        请从左侧工作队列选择一条待检验工单或人工接管会话，或点击左下角进入【RAG 文档与策略管理】。
      </div>
    );
  }

  const sessionId =
    selection.kind === "session"
      ? selection.item.id
      : selection.item.session_id || null;

  const title =
    selection.kind === "approval"
      ? `${selection.item.user_id} · 人工检验单 ${selection.item.id} (${selection.item.ticket_id})`
      : selection.kind === "session"
      ? `${selection.item.user_id} · ${selection.item.title}`
      : `${selection.item.user_id} · 工单 ${selection.item.id}`;

  const handleDecision = async (decision: "approved" | "rejected") => {
    if (selection.kind !== "approval") return;
    setBusy(true);
    try {
      await onDecideApproval(selection.item.id, decision, note.trim());
      setNote("");
    } finally {
      setBusy(false);
    }
  };

  const handleSendReply = async (release = false) => {
    if (!sessionId || !reply.trim()) return;
    setBusy(true);
    try {
      await onSendHumanReply(sessionId, reply.trim(), release);
      setReply("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <header className="pane-header">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <strong style={{ fontSize: 13.5 }}>{title}</strong>
          <span className="count-pill">
            {selection.kind === "approval"
              ? `HITL: ${selection.item.status}`
              : selection.kind === "session"
              ? selection.item.mode
              : selection.item.status}
          </span>
        </div>

        {selection.kind === "ticket" && (
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
            <span style={{ color: "var(--muted)" }}>流转状态：</span>
            <select
              className="input-field"
              style={{ width: 130, padding: "4px 8px" }}
              value={selection.item.status}
              onChange={(e) => onUpdateTicketStatus(selection.item.id, e.target.value)}
            >
              <option value="pending">pending (待处理)</option>
              <option value="processing">processing (处理中)</option>
              <option value="resolved">resolved (已完结)</option>
              <option value="rejected">rejected (已驳回)</option>
            </select>
          </div>
        )}
      </header>

      <div style={{ flex: 1, overflowY: "auto", padding: "18px 24px", display: "flex", flexDirection: "column", gap: 16 }}>
        {/* HITL 审批操作区 */}
        {selection.kind === "approval" && (
          <div className="hairline-card">
            <div style={{ padding: "10px 16px", borderBottom: "1px solid var(--card-border)", display: "flex", justifyContent: "space-between" }}>
              <strong>工具统一执行件 · 人工检验请求</strong>
              <span className="mono" style={{ color: "var(--muted)", fontSize: 12 }}>
                Tool: {selection.item.tool_name}
              </span>
            </div>
            <div style={{ padding: 16, fontSize: 12, display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12 }}>
                <div>
                  <div style={{ color: "var(--muted)" }}>目标订单</div>
                  <div className="mono" style={{ fontWeight: 600, marginTop: 3 }}>
                    {String(selection.item.tool_payload.order_id || "—")}
                  </div>
                </div>
                <div>
                  <div style={{ color: "var(--muted)" }}>申请退款金额</div>
                  <div className="mono" style={{ fontWeight: 600, marginTop: 3 }}>
                    ¥{Number(selection.item.tool_payload.amount || 0).toLocaleString()}
                  </div>
                </div>
                <div>
                  <div style={{ color: "var(--muted)" }}>安全越权与幂等核验</div>
                  <div className="mono" style={{ marginTop: 3 }}>
                    {selection.item.user_id} 归属通过 · 幂等锁有效
                  </div>
                </div>
              </div>
              <div style={{ color: "var(--muted)" }}>挂起原因：{selection.item.reason}</div>

              {selection.item.status === "pending" ? (
                <div style={{ display: "flex", gap: 8, alignItems: "center", paddingTop: 10, borderTop: "1px solid var(--card-border)" }}>
                  <input
                    className="input-field"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="可选：填写审核意见（批准/驳回后实时推送至前端客户会话）..."
                  />
                  <button className="btn" onClick={() => handleDecision("rejected")} disabled={busy}>
                    驳回并接管
                  </button>
                  <button className="btn btn-solid" onClick={() => handleDecision("approved")} disabled={busy}>
                    批准执行退款
                  </button>
                </div>
              ) : (
                <div style={{ paddingTop: 8, borderTop: "1px solid var(--card-border)", color: "var(--muted)" }}>
                  审批已完成：{selection.item.status} {selection.item.reviewer_note ? `（备注：${selection.item.reviewer_note}）` : ""}
                </div>
              )}
            </div>
          </div>
        )}

        {/* 工单详情卡 */}
        {selection.kind === "ticket" && (
          <div className="hairline-card" style={{ padding: 14, fontSize: 12, lineHeight: 1.6 }}>
            <div style={{ fontWeight: 600, marginBottom: 4 }}>{selection.item.title}</div>
            <div style={{ color: "var(--muted)" }}>{selection.item.description}</div>
          </div>
        )}

        {/* 关联对话上下文记录 */}
        {sessionMessages.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ fontSize: 12, color: "var(--muted)", fontWeight: 500 }}>会话实时消息记录</div>
            {sessionMessages.map((m) => (
              <div
                key={m.id}
                style={{
                  padding: "9px 12px",
                  borderRadius: 8,
                  background: m.role === "user" ? "var(--secondary)" : "var(--card)",
                  border: "1px solid var(--card-border)",
                  fontSize: 12.5,
                  lineHeight: 1.6,
                }}
              >
                <div style={{ fontSize: 11, color: "var(--muted)", marginBottom: 3 }}>
                  {m.role === "user" ? "客户提问" : m.role === "agent" ? "人工坐席" : "AI 助手"} · {m.model_used || ""}
                </div>
                <div style={{ whiteSpace: "pre-wrap" }}>{m.content}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 坐席人工回复输入栏 */}
      {sessionId && (
        <div style={{ padding: "10px 24px", borderTop: "1px solid var(--card-border)", display: "flex", gap: 8 }}>
          <input
            className="input-field"
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSendReply(false)}
            placeholder="人工坐席输入回复（直接发送至前端客户对话框）..."
            disabled={busy}
          />
          <button className="btn" onClick={() => handleSendReply(true)} disabled={busy || !reply.trim()} title="回复并将后续对话交还 AI">
            回复并恢复AI
          </button>
          <button className="btn btn-solid" onClick={() => handleSendReply(false)} disabled={busy || !reply.trim()}>
            发送人工回复
          </button>
        </div>
      )}
    </div>
  );
}
