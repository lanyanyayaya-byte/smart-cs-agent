import { useState } from "react";
import { Plus, Sun, Moon } from "lucide-react";
import type { OrderItem, SessionItem, TicketItem, UserInfo } from "../../types/domain";

interface Props {
  users: UserInfo[];
  activeUserId: string;
  onSwitchUser: (uid: string) => void;
  sessions: SessionItem[];
  activeSessionId: string | null;
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  orders: OrderItem[];
  tickets: TicketItem[];
  onQuoteOrder: (order: OrderItem) => void;
  dark: boolean;
  onToggleTheme: () => void;
}

export function SessionOrderSidebar({
  users,
  activeUserId,
  onSwitchUser,
  sessions,
  activeSessionId,
  onSelectSession,
  onNewSession,
  orders,
  tickets,
  onQuoteOrder,
  dark,
  onToggleTheme,
}: Props) {
  const [tab, setTab] = useState<"sessions" | "orders" | "tickets">("sessions");

  const statusDotColor = (status: string) => {
    if (status === "resolved" || status === "refunded") return "var(--success)";
    if (status === "hitl_pending" || status === "refund_pending") return "var(--warning)";
    if (status === "rejected") return "var(--error)";
    return "var(--primary)";
  };

  const clientUsers = users.filter((u) => u.role === "client");

  return (
    <aside className="left-pane">
      <div style={{ padding: 12, display: "flex", flexDirection: "column", gap: 10, flex: 1, minHeight: 0 }}>
        <button className="btn" style={{ width: "100%", justifyContent: "space-between", padding: "8px 12px", fontWeight: 500 }} onClick={onNewSession}>
          <span>新建咨询对话</span>
          <Plus size={14} />
        </button>

        <div className="segmented">
          <button className={tab === "sessions" ? "active" : ""} onClick={() => setTab("sessions")}>
            对话 ({sessions.length})
          </button>
          <button className={tab === "orders" ? "active" : ""} onClick={() => setTab("orders")}>
            订单 ({orders.length})
          </button>
          <button className={tab === "tickets" ? "active" : ""} onClick={() => setTab("tickets")}>
            工单 ({tickets.length})
          </button>
        </div>

        <div style={{ flex: 1, overflowY: "auto", paddingRight: 2 }}>
          {tab === "sessions" && (
            sessions.length === 0 ? (
              <div style={{ color: "var(--muted)", fontSize: 12, padding: "16px 6px" }}>暂无对话记录，直接发送问题即可自动创建会话。</div>
            ) : (
              sessions.map((s) => (
                <div
                  key={s.id}
                  className={`list-card ${s.id === activeSessionId ? "active" : ""}`}
                  onClick={() => onSelectSession(s.id)}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
                    <span style={{ fontWeight: 500, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {s.title}
                    </span>
                    {s.mode !== "ai" && (
                      <span
                        className="status-dot"
                        style={{ background: s.mode === "hitl_pending" ? "var(--warning)" : "var(--error)" }}
                        title={s.mode}
                      />
                    )}
                  </div>
                  <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {s.last_message_preview || "新会话"}
                  </div>
                </div>
              ))
            )
          )}

          {tab === "orders" &&
            orders.map((o) => (
              <div key={o.id} className="hairline-card" style={{ padding: 10, marginBottom: 8, fontSize: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }} className="mono">
                  <span>{o.id}</span>
                  <span>¥{o.amount.toLocaleString()}</span>
                </div>
                <div style={{ marginTop: 5, fontWeight: 500 }}>{o.product_name}</div>
                <div style={{ color: "var(--muted)", marginTop: 3 }}>
                  购入 {o.days_since_purchase} 天 · {o.within_7day_refund ? "满足7天无理由期" : "已超7天无理由期"}
                </div>
                <div
                  style={{
                    marginTop: 8,
                    paddingTop: 7,
                    borderTop: "1px solid var(--card-border)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5, color: "var(--muted)" }}>
                    <span className="status-dot" style={{ background: statusDotColor(o.status) }} />
                    {o.status}
                  </span>
                  <span
                    style={{ color: "var(--primary)", cursor: "pointer", fontWeight: 500 }}
                    onClick={() => onQuoteOrder(o)}
                  >
                    带入对话
                  </span>
                </div>
              </div>
            ))}

          {tab === "tickets" && (
            tickets.length === 0 ? (
              <div style={{ color: "var(--muted)", fontSize: 12, padding: "16px 6px" }}>当前用户名下暂无工单。</div>
            ) : (
              tickets.map((t) => (
                <div key={t.id} className="hairline-card" style={{ padding: 10, marginBottom: 8, fontSize: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="mono" style={{ fontWeight: 600 }}>{t.id}</span>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 5, color: "var(--muted)" }}>
                      <span className="status-dot" style={{ background: statusDotColor(t.status) }} />
                      {t.status}
                    </span>
                  </div>
                  <div style={{ marginTop: 5, fontWeight: 500 }}>{t.title}</div>
                  {t.order_id && (
                    <div className="mono" style={{ color: "var(--muted)", marginTop: 3 }}>
                      关联订单: {t.order_id} {t.amount ? `· ¥${t.amount.toLocaleString()}` : ""}
                    </div>
                  )}
                </div>
              ))
            )
          )}
        </div>
      </div>

      <div
        style={{
          padding: "10px 12px",
          borderTop: "1px solid var(--border)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 8,
          fontSize: 12,
        }}
      >
        <select
          className="input-field"
          style={{ padding: "4px 8px", fontSize: 12 }}
          value={activeUserId}
          onChange={(e) => onSwitchUser(e.target.value)}
          title="切换当前测试客户身份（可验证跨用户越权保护）"
        >
          {clientUsers.map((u) => (
            <option key={u.id} value={u.id}>
              {u.display_name} ({u.id})
            </option>
          ))}
        </select>
        <button className="btn" style={{ padding: "5px 8px" }} onClick={onToggleTheme} title="切换浅色/深色主题">
          {dark ? <Sun size={14} /> : <Moon size={14} />}
        </button>
      </div>
    </aside>
  );
}
