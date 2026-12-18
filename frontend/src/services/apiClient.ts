import type {
  HitlApprovalItem,
  KbDocumentItem,
  MonitorOverview,
  OrderItem,
  RagChunkItem,
  SessionContextTray,
  SessionItem,
  ChatMessage,
  TicketItem,
  TraceDetail,
  TraceSummary,
  UserInfo,
  UserMemoryItem,
} from "../types/domain";

const API_BASE = "/api";

let activeUserId = "user_001";

export function setActiveUserId(uid: string) {
  activeUserId = uid;
}

export function getActiveUserId(): string {
  return activeUserId;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": activeUserId,
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listUsers: () => request<UserInfo[]>("/auth/users"),
  listMySessions: () => request<SessionItem[]>("/sessions"),
  createSession: (title = "新建客服咨询") =>
    request<SessionItem>("/sessions", { method: "POST", body: JSON.stringify({ title }) }),
  getSessionDetail: (sessionId: string, backoffice = false) =>
    request<{ session: SessionItem; messages: ChatMessage[]; context_tray: SessionContextTray }>(
      `/sessions/${sessionId}?backoffice=${backoffice}`
    ),
  listBackofficeSessions: () => request<SessionItem[]>("/sessions/backoffice/all"),
  sendHumanReply: (sessionId: string, content: string, releaseToAi = false) =>
    request<{ ok: boolean }>(`/sessions/${sessionId}/human-reply?release_to_ai=${releaseToAi}`, {
      method: "POST",
      body: JSON.stringify({ content }),
    }),

  listMyOrders: () => request<OrderItem[]>("/orders/me"),
  listMyTickets: () => request<TicketItem[]>("/tickets/me"),
  listAllTickets: () => request<TicketItem[]>("/tickets/all"),
  updateTicketStatus: (ticketId: string, status: string, note = "") =>
    request<TicketItem>(`/tickets/${ticketId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, note }),
    }),
  listApprovals: (pendingOnly = false) =>
    request<HitlApprovalItem[]>(`/tickets/approvals?pending_only=${pendingOnly}`),
  decideApproval: (approvalId: string, decision: "approved" | "rejected", note = "") =>
    request<HitlApprovalItem>(`/tickets/approvals/${approvalId}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision, note }),
    }),

  getKnowledgeDocs: () => request<{ documents: KbDocumentItem[]; threshold: number }>("/knowledge/docs"),
  uploadKnowledgeDoc: (payload: { filename: string; title: string; category: string; content: string }) =>
    request<{ document: KbDocumentItem }>("/knowledge/docs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteKnowledgeDoc: (docId: string) =>
    request<{ ok: boolean }>(`/knowledge/docs/${docId}`, { method: "DELETE" }),
  updateThreshold: (threshold: number) =>
    request<{ threshold: number }>("/knowledge/threshold", {
      method: "PUT",
      body: JSON.stringify({ threshold }),
    }),
  searchKnowledge: (query: string) =>
    request<{
      query: string;
      top_score: number;
      threshold: number;
      passed_threshold: boolean;
      results: RagChunkItem[];
    }>("/knowledge/search", { method: "POST", body: JSON.stringify({ query, top_k: 4 }) }),

  listMemories: (userId?: string) =>
    request<{ memories: UserMemoryItem[] }>(`/knowledge/memories${userId ? `?user_id=${userId}` : ""}`),
  createMemory: (user_id: string, category: string, fact_text: string) =>
    request<{ memory: UserMemoryItem }>("/knowledge/memories", {
      method: "POST",
      body: JSON.stringify({ user_id, category, fact_text }),
    }),
  updateMemory: (id: number, category: string, fact_text: string) =>
    request<{ memory: UserMemoryItem }>(`/knowledge/memories/${id}`, {
      method: "PUT",
      body: JSON.stringify({ category, fact_text }),
    }),
  deleteMemory: (id: number) =>
    request<{ ok: boolean }>(`/knowledge/memories/${id}`, { method: "DELETE" }),

  getPrompts: () => request<{ prompts: Record<string, string> }>("/knowledge/prompts"),
  updatePrompt: (intent_key: string, prompt_text: string) =>
    request<{ prompts: Record<string, string> }>("/knowledge/prompts", {
      method: "PUT",
      body: JSON.stringify({ intent_key, prompt_text }),
    }),

  getMonitorOverview: () => request<MonitorOverview>("/monitor/overview"),
  listTraces: () => request<{ traces: TraceSummary[] }>("/monitor/traces"),
  getTraceDetail: (traceId: string) => request<TraceDetail>(`/monitor/traces/${traceId}`),
  toggleSimulateFailure: (enabled: boolean) =>
    request<{ gateway: MonitorOverview["gateway"] }>("/monitor/simulate-failure", {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
};
