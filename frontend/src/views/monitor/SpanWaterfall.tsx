import { useState } from "react";
import type { TraceDetail } from "../../types/domain";

interface Props {
  trace: TraceDetail | null;
}

export function SpanWaterfall({ trace }: Props) {
  const [selectedIdx, setSelectedIdx] = useState(0);

  if (!trace) {
    return (
      <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", color: "var(--muted)" }}>
        选择左侧一条 Trace 查看毫秒级 Span 时间轴瀑布流与节点载荷。
      </div>
    );
  }

  const spans = trace.spans || [];
  const safeIdx = selectedIdx < spans.length ? selectedIdx : 0;
  const activeSpan = spans[safeIdx];
  const totalMs = Math.max(trace.total_duration_ms, 1);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0 }}>
      <div
        className="mono"
        style={{
          height: 36,
          padding: "0 22px",
          borderBottom: "1px solid var(--card-border)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          color: "var(--muted)",
          fontSize: 11.5,
          flexShrink: 0,
        }}
      >
        <span>
          {trace.trace_id} · Intent: {trace.intent} · Tokens: {trace.prompt_tokens + trace.completion_tokens}
        </span>
        <span>0 ms ──────────── {(totalMs / 2).toFixed(0)} ms ──────────── {totalMs.toFixed(0)} ms</span>
      </div>

      <div className="mono" style={{ flex: 1, overflowY: "auto", padding: "10px 22px" }}>
        {spans.map((s, idx) => {
          const leftPct = Math.min(94, Math.max(0, (s.start_offset_ms / totalMs) * 100));
          const widthPct = Math.min(100 - leftPct, Math.max(3, (s.duration_ms / totalMs) * 100));
          const isWarn = s.status === "warn" || s.status === "fallback" || Boolean(s.fallback_from);

          return (
            <div
              key={s.id}
              onClick={() => setSelectedIdx(idx)}
              style={{
                display: "grid",
                gridTemplateColumns: "5fr 5fr 2fr",
                alignItems: "center",
                gap: 12,
                padding: "9px 10px",
                borderRadius: 6,
                cursor: "pointer",
                fontSize: 12,
                background: idx === safeIdx ? "var(--sidebar)" : "transparent",
              }}
            >
              <div
                style={{
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  color: isWarn ? "var(--warning)" : "var(--fg)",
                  fontWeight: isWarn ? 600 : 400,
                }}
              >
                {s.step_name} {s.fallback_from ? `[Fallback ← ${s.fallback_from}]` : ""}
              </div>
              <div style={{ height: 8, borderRadius: 99, background: "var(--secondary)", overflow: "hidden" }}>
                <div
                  style={{
                    height: "100%",
                    borderRadius: 99,
                    marginLeft: `${leftPct}%`,
                    width: `${widthPct}%`,
                    background: isWarn ? "var(--warning)" : "var(--fg)",
                  }}
                />
              </div>
              <div style={{ textAlign: "right", color: "var(--muted)" }}>{s.duration_ms.toFixed(1)} ms</div>
            </div>
          );
        })}
      </div>

      {activeSpan && (
        <div
          style={{
            height: 168,
            borderTop: "1px solid var(--border)",
            background: "var(--sidebar)",
            padding: "12px 22px",
            overflowY: "auto",
            flexShrink: 0,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6, fontSize: 12 }}>
            <strong>{activeSpan.step_name}</strong>
            <span className="mono" style={{ color: "var(--muted)" }}>
              Model: {activeSpan.model_used}
              {activeSpan.fallback_from ? ` (降级自 ${activeSpan.fallback_from})` : ""} · Tokens: {activeSpan.tokens} ·{" "}
              {activeSpan.duration_ms.toFixed(1)} ms
            </span>
          </div>
          <pre
            className="mono"
            style={{ margin: 0, fontSize: 11.5, color: "var(--muted)", lineHeight: 1.55, whiteSpace: "pre-wrap" }}
          >
            {JSON.stringify(activeSpan.detail_json, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
