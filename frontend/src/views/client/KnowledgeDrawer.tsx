import { useState } from "react";
import { Search, X } from "lucide-react";
import { api } from "../../services/apiClient";
import type { RagChunkItem } from "../../types/domain";

interface Props {
  open: boolean;
  onClose: () => void;
}

export function KnowledgeDrawer({ open, onClose }: Props) {
  const [query, setQuery] = useState("7天无理由退款与手续费规则");
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<RagChunkItem[]>([]);
  const [meta, setMeta] = useState<{ top_score: number; threshold: number; passed: boolean } | null>(null);

  if (!open) return null;

  const handleSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    try {
      const res = await api.searchKnowledge(query.trim());
      setResults(res.results);
      setMeta({ top_score: res.top_score, threshold: res.threshold, passed: res.passed_threshold });
    } finally {
      setLoading(false);
    }
  };

  return (
    <aside
      style={{
        width: 300,
        borderLeft: "1px solid var(--border)",
        background: "var(--sidebar)",
        padding: 14,
        display: "flex",
        flexDirection: "column",
        gap: 12,
        flexShrink: 0,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <strong style={{ fontSize: 12.5 }}>知识库自助检索</strong>
        <button className="btn-ghost" onClick={onClose}>
          <X size={14} />
        </button>
      </div>

      <div style={{ display: "flex", gap: 6 }}>
        <input
          className="input-field"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          placeholder="输入政策或产品关键词..."
        />
        <button className="btn btn-solid" onClick={handleSearch} disabled={loading}>
          <Search size={13} />
        </button>
      </div>

      {meta && (
        <div className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>
          最高分 {meta.top_score.toFixed(2)} / 阈值 {meta.threshold.toFixed(2)} ·{" "}
          {meta.passed ? "命中有效条款" : "低于阈值已截断"}
        </div>
      )}

      <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 8 }}>
        {results.length === 0 ? (
          <div style={{ color: "var(--muted)", fontSize: 12, lineHeight: 1.6 }}>
            点击搜索按钮直接调用后端混合检索（BAAI/bge-m3 向量 + BM25 + 重排阈值门控）。
          </div>
        ) : (
          results.map((r, i) => (
            <div key={i} className="hairline-card" style={{ padding: 10, fontSize: 12, lineHeight: 1.6 }}>
              <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontWeight: 600, marginBottom: 4 }}>
                <span>{r.filename}#{r.chunk_index}</span>
                <span>{r.final_score.toFixed(2)}</span>
              </div>
              <div style={{ color: "var(--muted)" }}>{r.content}</div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}
