import { useState } from "react";
import { SessionOrderSidebar } from "./SessionOrderSidebar";
import { ChatStreamPanel } from "./ChatStreamPanel";
import { KnowledgeDrawer } from "./KnowledgeDrawer";
import type {
  ChatMessage,
  OrderItem,
  SessionItem,
  StructuredCard,
  ThoughtStep,
  TicketItem,
  UserInfo,
} from "../../types/domain";

interface Props {
  users: UserInfo[];
  activeUserId: string;
  onSwitchUser: (uid: string) => void;
  sessions: SessionItem[];
  activeSession: SessionItem | null;
  messages: ChatMessage[];
  orders: OrderItem[];
  tickets: TicketItem[];
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  streamingText: string;
  streamingSteps: ThoughtStep[];
  streamingCard: StructuredCard | null;
  isStreaming: boolean;
  onSendMessage: (msg: string) => void;
  dark: boolean;
  onToggleTheme: () => void;
}

export function ClientWorkspace({
  users,
  activeUserId,
  onSwitchUser,
  sessions,
  activeSession,
  messages,
  orders,
  tickets,
  onSelectSession,
  onNewSession,
  streamingText,
  streamingSteps,
  streamingCard,
  isStreaming,
  onSendMessage,
  dark,
  onToggleTheme,
}: Props) {
  const [input, setInput] = useState("");
  const [kbOpen, setKbOpen] = useState(false);

  const handleSend = (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    if (!text || isStreaming) return;
    if (!overrideText) setInput("");
    onSendMessage(text);
  };

  return (
    <div className="workspace-row">
      <SessionOrderSidebar
        users={users}
        activeUserId={activeUserId}
        onSwitchUser={onSwitchUser}
        sessions={sessions}
        activeSessionId={activeSession?.id || null}
        onSelectSession={onSelectSession}
        onNewSession={onNewSession}
        orders={orders}
        tickets={tickets}
        onQuoteOrder={(o) => setInput(`请帮我核实订单 ${o.id}（${o.product_name}）购入几天了，能否申请无理由退款？`)}
        dark={dark}
        onToggleTheme={onToggleTheme}
      />

      <div style={{ flex: 1, display: "flex", minWidth: 0, minHeight: 0 }}>
        <ChatStreamPanel
          sessionTitle={activeSession?.title || "新建客服咨询"}
          sessionId={activeSession?.id || null}
          sessionMode={activeSession?.mode || "ai"}
          messages={messages}
          streamingText={streamingText}
          streamingSteps={streamingSteps}
          streamingCard={streamingCard}
          isStreaming={isStreaming}
          inputValue={input}
          onInputChange={setInput}
          onSend={handleSend}
          kbOpen={kbOpen}
          onToggleKb={() => setKbOpen(!kbOpen)}
        />
        <KnowledgeDrawer open={kbOpen} onClose={() => setKbOpen(false)} />
      </div>
    </div>
  );
}
