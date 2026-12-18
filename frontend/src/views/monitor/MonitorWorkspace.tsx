import { useEffect, useState } from "react";
import { api } from "../../services/apiClient";
import type { MonitorOverview, TraceDetail, TraceSummary } from "../../types/domain";
import { TraceList } from "./TraceList";
import { SpanWaterfall } from "./SpanWaterfall";

interface Props {
  refreshSignal: number;
  onGatewayChanged: () => void;
}

export function MonitorWorkspace({ refreshSignal, onGatewayChanged }: Props) {
  const [overview, setOverview] = useState<MonitorOverview | null>(null);
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [traceDetail, setTraceDetail] = useState<TraceDetail | null>(null);

  const loadMonitor = async () => {
    const [ov, tr] = await Promise.all([api.getMonitorOverview(), api.listTraces()]);
    setOverview(ov);
    setTraces(tr.traces);
    if (tr.traces.length > 0 && (!selectedId || !tr.traces.some((x) => x.trace_id === selectedId))) {
      setSelectedId(tr.traces[0].trace_id);
    }
  };

  useEffect(() => {
    loadMonitor();
  }, [refreshSignal]);

  useEffect(() => {
    if (!selectedId) {
      setTraceDetail(null);
      return;
    }
    api.getTraceDetail(selectedId).then(setTraceDetail).catch(() => {});
  }, [selectedId, refreshSignal]);

  const gw = overview?.gateway;
  const isCircuitOpen = Boolean(gw?.circuit_open);

  const handleToggleFailure = async () => {
    if (!gw) return;
    await api.toggleSimulateFailure(!gw.simulate_primary_failure);
    await loadMonitor();
    onGatewayChanged();
  };

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      {/* 顶部 1px 分割指标条 */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1.4fr 1fr 1fr 1fr",
          borderBottom: "1px solid var(--border)",
          background: "var(--sidebar)",
          flexShrink: 0,
          fontSize: 12,
        }}
      >
        <div
          style={{
            padding: "12px 18px",
            borderRight: "1px solid var(--border)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
          }}
        >
          <div>
            <div style={{ color: "var(--muted)" }}>模型网关与熔断降级状态</div>
            <div style={{ fontWeight: 600, marginTop: 4, display: "flex", alignItems: "center", gap: 6 }}>
              <span
                className="status-dot"
                style={{ background: isCircuitOpen ? "var(--warning)" : "var(--success)" }}
              />
              <span>
                {isCircuitOpen
                  ? `已熔断降级 → ${gw?.fallback_model}`
                  : `主模型正常 (${gw?.primary_model || "deepseek"})`}
              </span>
            </div>
          </div>
          <button className="btn" onClick={handleToggleFailure}>
            {gw?.simulate_primary_failure ? "恢复主模型" : "模拟故障降级"}
          </button>
        </div>

        <div style={{ padding: "12px 18px", borderRight: "1px solid var(--border)" }} className="tabular">
          <div style={{ color: "var(--muted)" }}>P95 / 平均端到端耗时</div>
          <div className="mono" style={{ fontSize: 14, fontWeight: 600, marginTop: 4 }}>
            {overview ? `${overview.p95_duration_ms.toFixed(0)} ms / ${overview.avg_duration_ms.toFixed(0)} ms` : "—"}
          </div>
        </div>

        <div style={{ padding: "12px 18px", borderRight: "1px solid var(--border)" }} className="tabular">
          <div style={{ color: "var(--muted)" }}>混合检索有效率 / 阈值截断</div>
          <div className="mono" style={{ fontSize: 14, fontWeight: 600, marginTop: 4 }}>
            {overview ? `${overview.rag_hit_rate}% / ${overview.rag_cutoff_rate}%` : "—"}
          </div>
        </div>

        <div style={{ padding: "12px 18px" }} className="tabular">
          <div style={{ color: "var(--muted)" }}>累计请求 / 降级挽救 / 省Token</div>
          <div className="mono" style={{ fontSize: 14, fontWeight: 600, marginTop: 4 }}>
            {overview
              ? `${overview.total_requests} 次 · 降级 ${overview.fallback_count} · 省 ${overview.saved_tokens_est}`
              : "—"}
          </div>
        </div>
      </div>

      {/* 下方左列表 + 右瀑布图 */}
      <div className="workspace-row">
        <TraceList traces={traces} selectedTraceId={selectedId} onSelect={setSelectedId} />
        <SpanWaterfall trace={traceDetail} />
      </div>
    </div>
  );
}
