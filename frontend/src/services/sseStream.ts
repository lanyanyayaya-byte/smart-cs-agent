import { getActiveUserId } from "./apiClient";
import type { StructuredCard, ThoughtStep } from "../types/domain";

export interface StreamHandlers {
  onSessionInit?: (data: { session_id: string; title: string; mode: string }) => void;
  onThoughtStep?: (step: ThoughtStep) => void;
  onTextDelta?: (delta: string) => void;
  onStructuredCard?: (card: StructuredCard) => void;
  onHitlSuspended?: (info: { approval_id?: string; ticket_id?: string }) => void;
  onTraceDone?: (info: {
    session_id: string;
    trace_id: string | null;
    model_used?: string;
    fallback_used?: boolean;
    duration_ms?: number;
  }) => void;
  onError?: (err: string) => void;
}

export async function streamChatMessage(
  message: string,
  sessionId: string | null,
  handlers: StreamHandlers
): Promise<void> {
  const resp = await fetch("/api/chat/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": getActiveUserId(),
    },
    body: JSON.stringify({ message, session_id: sessionId }),
  });

  if (!resp.ok || !resp.body) {
    const errBody = await resp.json().catch(() => ({}));
    handlers.onError?.(errBody.detail || `请求失败 (${resp.status})`);
    return;
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      const lines = block.split("\n");
      let eventName = "message";
      let dataStr = "";

      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) continue;

      try {
        const parsed = JSON.parse(dataStr);
        switch (eventName) {
          case "session_init":
            handlers.onSessionInit?.(parsed);
            break;
          case "thought_step":
            handlers.onThoughtStep?.(parsed);
            break;
          case "text_delta":
            handlers.onTextDelta?.(parsed.delta || "");
            break;
          case "structured_card":
            handlers.onStructuredCard?.(parsed);
            break;
          case "hitl_suspended":
            handlers.onHitlSuspended?.(parsed);
            break;
          case "trace_done":
            handlers.onTraceDone?.(parsed);
            break;
        }
      } catch {
        // ignore partial non-JSON lines
      }
    }
  }
}
