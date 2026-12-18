import { useEffect, useState } from "react";
import { api } from "../../services/apiClient";
import type {
  ChatMessage,
  HitlApprovalItem,
  SessionContextTray,
  SessionItem,
  TicketItem,
} from "../../types/domain";
import { QueueSidebar, type BackofficeQueueSelection } from "./QueueSidebar";
import { AgentHandlePanel } from "./AgentHandlePanel";
import { RagContextTray } from "./RagContextTray";
import { RagStrategyManager } from "./RagStrategyManager";

interface Props {
  refreshSignal: number;
  onActionCompleted: () => void;
}

export function BackofficeWorkspace({ refreshSignal, onActionCompleted }: Props) {
  const [approvals, setApprovals] = useState<HitlApprovalItem[]>([]);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [selection, setSelection] = useState<BackofficeQueueSelection | null>(null);
  const [sessionMessages, setSessionMessages] = useState<ChatMessage[]>([]);
  const [contextTray, setContextTray] = useState<SessionContextTray | null>(null);
  const [ragMgrOpen, setRagMgrOpen] = useState(false);

  const loadQueues = async () => {
    const [aps, sessList, tks] = await Promise.all([
      api.listApprovals(false),
      api.listBackofficeSessions(),
      api.listAllTickets(),
    ]);
    setApprovals(aps);
    const handoffs = sessList.filter((s) => s.mode === "human_takeover");
    setSessions(handoffs);
    setTickets(tks);

    if (!selection) {
      const firstPending = aps.find((a) => a.status === "pending") || aps[0];
      if (firstPending) {
        setSelection({ kind: "approval", item: firstPending });
      } else if (handoffs[0]) {
        setSelection({ kind: "session", item: handoffs[0] });
      } else if (tks[0]) {
        setSelection({ kind: "ticket", item: tks[0] });
      }
    } else {
      // Keep selected item fresh
      if (selection.kind === "approval") {
        const updated = aps.find((a) => a.id === selection.item.id);
        if (updated) setSelection({ kind: "approval", item: updated });
      } else if (selection.kind === "ticket") {
        const updated = tks.find((t) => t.id === selection.item.id);
        if (updated) setSelection({ kind: "ticket", item: updated });
      }
    }
  };

  useEffect(() => {
    loadQueues();
  }, [refreshSignal]);

  useEffect(() => {
    const sid =
      selection?.kind === "session"
        ? selection.item.id
        : selection?.item.session_id || null;
    if (!sid) {
      setSessionMessages([]);
      setContextTray(null);
      return;
    }
    api
      .getSessionDetail(sid, true)
      .then((res) => {
        setSessionMessages(res.messages);
        setContextTray(res.context_tray);
      })
      .catch(() => {});
  }, [selection, refreshSignal]);

  return (
    <div className="workspace-row">
      <QueueSidebar
        approvals={approvals}
        handoffSessions={sessions}
        tickets={tickets}
        selected={selection}
        onSelect={(sel) => {
          setRagMgrOpen(false);
          setSelection(sel);
        }}
        ragMgrOpen={ragMgrOpen}
        onOpenRagMgr={() => setRagMgrOpen(true)}
      />

      {ragMgrOpen ? (
        <RagStrategyManager onBack={() => setRagMgrOpen(false)} />
      ) : (
        <div className="right-pane">
          <AgentHandlePanel
            selection={selection}
            sessionMessages={sessionMessages}
            onDecideApproval={async (id, decision, note) => {
              await api.decideApproval(id, decision, note);
              await loadQueues();
              onActionCompleted();
            }}
            onUpdateTicketStatus={async (id, status) => {
              await api.updateTicketStatus(id, status);
              await loadQueues();
              onActionCompleted();
            }}
            onSendHumanReply={async (sid, content, release) => {
              await api.sendHumanReply(sid, content, release);
              await loadQueues();
              onActionCompleted();
            }}
          />
          <RagContextTray tray={contextTray} />
        </div>
      )}
    </div>
  );
}
