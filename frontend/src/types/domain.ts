export interface UserInfo {
  id: string;
  username: string;
  display_name: string;
  role: string;
  tier_label: string;
  api_token: string;
}

export interface ThoughtStep {
  step: string;
  summary: string;
  model?: string;
}

export interface StructuredCard {
  card_type: "ticket_receipt" | "order_detail" | "human_handoff";
  ticket_id?: string;
  ticket_type?: string;
  order_id?: string;
  amount?: number | null;
  priority?: string;
  status?: string;
  status_label?: string;
  approval_id?: string | null;
  reason?: string;
  order?: OrderItem;
}

export interface ChatMessage {
  id: number;
  session_id: string;
  role: "user" | "assistant" | "agent" | "system";
  content: string;
  thought_steps?: ThoughtStep[] | null;
  structured_card?: StructuredCard | null;
  model_used?: string | null;
  trace_id?: string | null;
  created_at: string;
}

export interface SessionItem {
  id: string;
  user_id: string;
  title: string;
  mode: "ai" | "hitl_pending" | "human_takeover";
  handoff_reason?: string | null;
  last_message_preview: string;
  updated_at: string;
}

export interface OrderItem {
  id: string;
  user_id: string;
  product_name: string;
  category: string;
  amount: number;
  status: string;
  purchased_at: string;
  days_since_purchase: number;
  within_7day_refund: boolean;
  notes: string;
}

export interface TicketItem {
  id: string;
  user_id: string;
  session_id?: string | null;
  order_id?: string | null;
  ticket_type: string;
  priority: string;
  status: string;
  title: string;
  description: string;
  amount?: number | null;
  created_at: string;
  updated_at: string;
}

export interface HitlApprovalItem {
  id: string;
  ticket_id: string;
  session_id?: string | null;
  user_id: string;
  tool_name: string;
  tool_payload: Record<string, unknown>;
  reason: string;
  status: "pending" | "approved" | "rejected";
  reviewer_note?: string | null;
  created_at: string;
  decided_at?: string | null;
}

export interface RagChunkItem {
  chunk_id?: number;
  filename: string;
  chunk_index: number;
  content: string;
  vector_score: number;
  bm25_score: number;
  rerank_score: number;
  final_score: number;
}

export interface UserMemoryItem {
  id: number;
  user_id: string;
  category: string;
  fact_text: string;
  source_session_id?: string | null;
  updated_at?: string;
}

export interface SessionContextTray {
  last_rag_chunks: RagChunkItem[];
  user_memories: UserMemoryItem[];
  compressed_summary: string;
  saved_chars_est: number;
}

export interface KbDocumentItem {
  id: string;
  filename: string;
  title: string;
  category: string;
  chunk_count: number;
  status: string;
  created_at: string;
}

export interface GatewayHealth {
  primary_model: string;
  fast_model: string;
  fallback_model: string;
  embedding_model: string;
  rerank_model: string;
  circuit_open: boolean;
  simulate_primary_failure: boolean;
  circuit_remaining_seconds: number;
  consecutive_failures: number;
  total_calls: number;
  fallback_calls: number;
  last_fallback_reason?: string | null;
}

export interface MonitorOverview {
  gateway: GatewayHealth;
  total_requests: number;
  p95_duration_ms: number;
  avg_duration_ms: number;
  fallback_count: number;
  rag_hit_rate: number;
  rag_cutoff_rate: number;
  total_tokens: number;
  saved_tokens_est: number;
}

export interface TraceSummary {
  trace_id: string;
  session_id?: string | null;
  user_id: string;
  user_query: string;
  intent: string;
  route_track: string;
  has_fallback: boolean;
  rag_top_score?: number | null;
  rag_cutoff: boolean;
  total_duration_ms: number;
  total_tokens: number;
  status: string;
  created_at: string;
}

export interface SpanItem {
  id: number;
  step_order: number;
  step_name: string;
  model_used: string;
  fallback_from?: string | null;
  status: string;
  start_offset_ms: number;
  duration_ms: number;
  tokens: number;
  detail_json: Record<string, unknown>;
}

export interface TraceDetail extends Omit<TraceSummary, "total_tokens"> {
  prompt_tokens: number;
  completion_tokens: number;
  saved_tokens_est: number;
  spans: SpanItem[];
}
