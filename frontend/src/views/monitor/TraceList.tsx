import type { TraceSummary } from "../../types/domain";

interface Props {
  traces: TraceSummary[];
  selectedTraceId: string | null;
  onSelect: (id: string) => void;
}

export function TraceList({ traces, selectedTraceId, onSelect }: Props) {
  return (
    <div style={{ width: 296, borderRight: "1px solid var(--border)", overflowY: "auto", padding: 10, flexShrink: 0 }}>
      <div style={{ color: "var(--muted)", padding: "4px 8px 8px", fontWeight: 500, fontSize: 12 }}>
        最近请求链路 ({traces.length})
      </div>
      {traces.length === 0 ? (
        <div style={{ color: "var(--muted)", fontSize: 12, padding: "16px 8px" }}>
          暂无请求记录，在【前端】发送一条消息后此处将实时展示完整 Trace。
        </div>
      ) : (
        traces.map((t) => (
          <div
            key={t.trace_id}
            className={`list-card ${t.trace_id === selectedTraceId ? "active" : ""}`}
            onClick={() => onSelect(t.trace_id)}
          >
            <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
              <strong>{t.trace_id}</strong>
              <span>{t.total_duration_ms.toFixed(0)} ms</span>
            </div>
            <div style={{ fontSize: 12, marginTop: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {t.user_query}
            </div>
            <div style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 5, fontSize: 11, color: "var(--muted)" }}>
              <span
                className="status-dot"
                style={{
                  background: t.has_fallback || t.rag_cutoff
                    ? "var(--warning)"
                    : t.status === "handoff"
                    ? "var(--error)"
                    : "var(--success)",
                }}
              />
              <span>{t.route_track}</span>
              {t.has_fallback && <span style={{ color: "var(--warning)", fontWeight: 600 }}>· Fallback降级</span>}
              {t.rag_cutoff && <span style={{ color: "var(--warning)" }}>· 阈值截断</span>}
            </div>
          </div>
        ))
      )}
    </div>
  );
}
