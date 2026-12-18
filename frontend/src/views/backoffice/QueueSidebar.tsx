import { ChevronRight } from "lucide-react";
import type { HitlApprovalItem, SessionItem, TicketItem } from "../../types/domain";

export type BackofficeQueueSelection =
  | { kind: "approval"; item: HitlApprovalItem }
  | { kind: "session"; item: SessionItem }
  | { kind: "ticket"; item: TicketItem };

interface Props {
  approvals: HitlApprovalItem[];
  handoffSessions: SessionItem[];
  tickets: TicketItem[];
  selected: BackofficeQueueSelection | null;
  onSelect: (sel: BackofficeQueueSelection) => void;
  ragMgrOpen: boolean;
  onOpenRagMgr: () => void;
}

export function QueueSidebar({
  approvals,
  handoffSessions,
  tickets,
  selected,
  onSelect,
  ragMgrOpen,
  onOpenRagMgr,
}: Props) {
  const pendingApprovals = approvals.filter((a) => a.status === "pending");
  const openTickets = tickets.filter((t) => t.status !== "resolved" && t.status !== "rejected");

  const isSelected = (kind: string, id: string) =>
    !ragMgrOpen && selected?.kind === kind && selected.item.id === id;

  return (
    <aside className="left-pane">
      <div style={{ padding: 12, flex: 1, overflowY: "auto" }}>
        <div
          style={{
            paddingBottom: 8,
            marginBottom: 10,
            borderBottom: "1px solid var(--card-border)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <strong>后台工作队列</strong>
          <span style={{ color: "var(--muted)", fontSize: 12 }}>
            待审 {pendingApprovals.length} · 接管 {handoffSessions.length} · 工单 {openTickets.length}
          </span>
        </div>

        {/* 1. HITL Pending Approvals */}
        {approvals.map((ap) => (
          <div
            key={ap.id}
            className={`list-card ${isSelected("approval", ap.id) ? "active" : ""}`}
            onClick={() => onSelect({ kind: "approval", item: ap })}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="mono" style={{ fontWeight: 600 }}>{ap.user_id}</span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: "var(--muted)" }}>
                <span
                  className="status-dot"
                  style={{
                    background:
                      ap.status === "pending"
                        ? "var(--warning)"
                        : ap.status === "approved"
                        ? "var(--success)"
                        : "var(--error)",
                  }}
                />
                {ap.status === "pending" ? "HITL 待检验" : `已${ap.status === "approved" ? "批准" : "驳回"}`}
              </span>
            </div>
            <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 4 }}>
              {ap.ticket_id} · 退款 ¥{Number(ap.tool_payload.amount || 0).toLocaleString()}
            </div>
          </div>
        ))}

        {/* 2. Sensitive / Human Takeover Sessions */}
        {handoffSessions.map((s) => (
          <div
            key={s.id}
            className={`list-card ${isSelected("session", s.id) ? "active" : ""}`}
            onClick={() => onSelect({ kind: "session", item: s })}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="mono" style={{ fontWeight: 600 }}>{s.user_id}</span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: "var(--muted)" }}>
                <span className="status-dot" style={{ background: "var(--error)" }} />
                人工接管
              </span>
            </div>
            <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {s.title}
            </div>
          </div>
        ))}

        {/* 3. General / Complaint Tickets */}
        {tickets
          .filter((t) => !approvals.some((a) => a.ticket_id === t.id))
          .map((t) => (
            <div
              key={t.id}
              className={`list-card ${isSelected("ticket", t.id) ? "active" : ""}`}
              onClick={() => onSelect({ kind: "ticket", item: t })}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className="mono" style={{ fontWeight: 600 }}>{t.id}</span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: "var(--muted)" }}>
                  <span
                    className="status-dot"
                    style={{ background: t.status === "resolved" ? "var(--success)" : "var(--primary)" }}
                  />
                  {t.ticket_type} · {t.status}
                </span>
              </div>
              <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {t.title}
              </div>
            </div>
          ))}

        {approvals.length === 0 && handoffSessions.length === 0 && tickets.length === 0 && (
          <div style={{ color: "var(--muted)", fontSize: 12, padding: "18px 6px", lineHeight: 1.6 }}>
            当前队列为空。可在【前端】发起大额订单退款（触发 HITL 人工检验）或发送紧急被盗申诉（触发人工接管）体验实时联动。
          </div>
        )}
      </div>

      {/* 左下角固定独立入口：RAG 文档与策略管理 */}
      <div style={{ padding: 12, borderTop: "1px solid var(--border)" }}>
        <button
          className={`btn ${ragMgrOpen ? "btn-solid" : ""}`}
          style={{ width: "100%", padding: "10px 12px", display: "block", textAlign: "left" }}
          onClick={onOpenRagMgr}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong>RAG 文档与策略管理</strong>
            <ChevronRight size={14} />
          </div>
          <div style={{ fontSize: 11.5, opacity: 0.75, marginTop: 3 }}>
            知识文档 · 检索阈值 · 长期记忆 · 系统指令
          </div>
        </button>
      </div>
    </aside>
  );
}
