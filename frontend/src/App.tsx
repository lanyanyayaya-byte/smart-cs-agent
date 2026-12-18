import { useCallback, useEffect, useState } from "react";
import { api, getActiveUserId, setActiveUserId } from "./services/apiClient";
import { streamChatMessage } from "./services/sseStream";
import type {
  ChatMessage,
  OrderItem,
  SessionItem,
  StructuredCard,
  ThoughtStep,
  TicketItem,
  UserInfo,
} from "./types/domain";
import { ClientWorkspace } from "./views/client/ClientWorkspace";
import { BackofficeWorkspace } from "./views/backoffice/BackofficeWorkspace";
import { MonitorWorkspace } from "./views/monitor/MonitorWorkspace";

export function App() {
  const [nav, setNav] = useState<"frontend" | "backend" | "monitor">("frontend");
  const [dark, setDark] = useState(false);

  const [users, setUsers] = useState<UserInfo[]>([]);
  const [currentUserId, setCurrentUserId] = useState(getActiveUserId());
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [orders, setOrders] = useState<OrderItem[]>([]);
  const [tickets, setTickets] = useState<TicketItem[]>([]);

  // Streaming state
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const [streamingSteps, setStreamingSteps] = useState<ThoughtStep[]>([]);
  const [streamingCard, setStreamingCard] = useState<StructuredCard | null>(null);

  // Backoffice badge & cross-view refresh signal
  const [pendingCount, setPendingCount] = useState(0);
  const [refreshSignal, setRefreshSignal] = useState(0);

  const bumpRefresh = useCallback(() => {
    setRefreshSignal((n) => n + 1);
  }, []);

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
  };

  const refreshClientAssets = useCallback(async () => {
    const [uList, sList, oList, tList, apList, boSessions] = await Promise.all([
      api.listUsers(),
      api.listMySessions(),
      api.listMyOrders(),
      api.listMyTickets(),
      api.listApprovals(true),
      api.listBackofficeSessions(),
    ]);
    setUsers(uList);
    setSessions(sList);
    setOrders(oList);
    setTickets(tList);

    const handoffCount = boSessions.filter((s) => s.mode === "human_takeover").length;
    setPendingCount(apList.length + handoffCount);
  }, []);

  useEffect(() => {
    refreshClientAssets().catch(() => {});
  }, [currentUserId, refreshSignal, refreshClientAssets]);

  useEffect(() => {
    if (!activeSessionId) {
      setMessages([]);
      return;
    }
    api
      .getSessionDetail(activeSessionId, false)
      .then((res) => setMessages(res.messages))
      .catch(() => {});
  }, [activeSessionId, refreshSignal]);

  // Subscribe to global real-time server events (HITL approvals, human agent replies, gateway fallback)
  useEffect(() => {
    const es = new EventSource("/api/monitor/events");
    const onEvent = () => bumpRefresh();
    es.addEventListener("ticket_created", onEvent);
    es.addEventListener("ticket_updated", onEvent);
    es.addEventListener("hitl_decided", onEvent);
    es.addEventListener("human_agent_replied", onEvent);
    es.addEventListener("session_mode_changed", onEvent);
    es.addEventListener("gateway_state_changed", onEvent);
    return () => es.close();
  }, [bumpRefresh]);

  const handleSwitchUser = (uid: string) => {
    setActiveUserId(uid);
    setCurrentUserId(uid);
    setActiveSessionId(null);
    setMessages([]);
  };

  const handleSendMessage = async (text: string) => {
    setIsStreaming(true);
    setStreamingText("");
    setStreamingSteps([]);
    setStreamingCard(null);

    // Optimistically display user message
    const tempUserMsg: ChatMessage = {
      id: Date.now(),
      session_id: activeSessionId || "pending",
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    let resolvedSessionId = activeSessionId;

    await streamChatMessage(text, activeSessionId, {
      onSessionInit: (data) => {
        resolvedSessionId = data.session_id;
        setActiveSessionId(data.session_id);
      },
      onThoughtStep: (step) => {
        setStreamingSteps((prev) => [...prev, step]);
      },
      onTextDelta: (delta) => {
        setStreamingText((prev) => prev + delta);
      },
      onStructuredCard: (card) => {
        setStreamingCard(card);
      },
      onTraceDone: () => {
        setIsStreaming(false);
        bumpRefresh();
        if (resolvedSessionId) {
          api.getSessionDetail(resolvedSessionId, false).then((r) => setMessages(r.messages));
        }
      },
      onError: (err) => {
        setIsStreaming(false);
        setMessages((prev) => [
          ...prev,
          {
            id: Date.now() + 1,
            session_id: resolvedSessionId || "err",
            role: "system",
            content: `请求异常：${err}`,
            created_at: new Date().toISOString(),
          },
        ]);
      },
    });
  };

  const activeSession = sessions.find((s) => s.id === activeSessionId) || null;

  return (
    <div className="app-shell">
      {nav === "frontend" && (
        <ClientWorkspace
          users={users}
          activeUserId={currentUserId}
          onSwitchUser={handleSwitchUser}
          sessions={sessions}
          activeSession={activeSession}
          messages={messages}
          orders={orders}
          tickets={tickets}
          onSelectSession={(id) => setActiveSessionId(id)}
          onNewSession={() => {
            setActiveSessionId(null);
            setMessages([]);
          }}
          streamingText={streamingText}
          streamingSteps={streamingSteps}
          streamingCard={streamingCard}
          isStreaming={isStreaming}
          onSendMessage={handleSendMessage}
          dark={dark}
          onToggleTheme={toggleTheme}
        />
      )}

      {nav === "backend" && (
        <BackofficeWorkspace refreshSignal={refreshSignal} onActionCompleted={bumpRefresh} />
      )}

      {nav === "monitor" && (
        <MonitorWorkspace refreshSignal={refreshSignal} onGatewayChanged={bumpRefresh} />
      )}

      {/* 底部全局三视图切换栏（对应手绘底部的 [前端 | 后台 | 监控]） */}
      <nav className="bottom-dock">
        <button className={nav === "frontend" ? "active" : ""} onClick={() => setNav("frontend")}>
          <span>前端</span>
          <span style={{ opacity: 0.7, fontWeight: 400 }}>对话 · 订单 · 知识</span>
        </button>
        <button className={nav === "backend" ? "active" : ""} onClick={() => setNav("backend")}>
          <span>后台</span>
          <span style={{ opacity: 0.7, fontWeight: 400 }}>工单 · 人工检验 · RAG管理</span>
          {pendingCount > 0 && <span className="count-pill">{pendingCount}</span>}
        </button>
        <button className={nav === "monitor" ? "active" : ""} onClick={() => setNav("monitor")}>
          <span>监控</span>
          <span style={{ opacity: 0.7, fontWeight: 400 }}>全链路追踪 · 模型降级</span>
        </button>
      </nav>
    </div>
  );
}
