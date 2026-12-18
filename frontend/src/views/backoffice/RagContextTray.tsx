import { useState } from "react";
import type { SessionContextTray } from "../../types/domain";

interface Props {
  tray: SessionContextTray | null;
}

export function RagContextTray({ tray }: Props) {
  const [tab, setTab] = useState<"rag" | "mem" | "ctx">("rag");
  const chunks = tray?.last_rag_chunks || [];
  const memories = tray?.user_memories || [];
  const summary = tray?.compressed_summary || "";

  const topChunk = chunks[0];

  return (
    <section style={{ borderTop: "1px solid var(--border)", background: "var(--sidebar)", flexShrink: 0 }}>
      <div
        style={{
          height: 36,
          padding: "0 20px",
          borderBottom: "1px solid var(--card-border)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          fontSize: 12,
        }}
      >
        <div style={{ display: "flex", gap: 10 }}>
          <button className={`btn-ghost ${tab === "rag" ? "active" : ""}`} onClick={() => setTab("rag")}>
            本轮命中 RAG 片段 ({chunks.length})
          </button>
          <button className={`btn-ghost ${tab === "mem" ? "active" : ""}`} onClick={() => setTab("mem")}>
            客户长期记忆 ({memories.length})
          </button>
          <button className={`btn-ghost ${tab === "ctx" ? "active" : ""}`} onClick={() => setTab("ctx")}>
            上下文压缩摘要
          </button>
        </div>
        {topChunk && (
          <span className="mono" style={{ color: "var(--muted)", fontSize: 11.5 }}>
            Vector {topChunk.vector_score.toFixed(2)} · BM25 {topChunk.bm25_score.toFixed(2)} · Rerank{" "}
            {topChunk.rerank_score.toFixed(2)} → 综合分 {topChunk.final_score.toFixed(2)}
          </span>
        )}
      </div>

      <div style={{ padding: "10px 20px", height: 96, overflowY: "auto", fontSize: 12, color: "var(--muted)", lineHeight: 1.65 }}>
        {tab === "rag" && (
          chunks.length === 0 ? (
            <div>当前选中会话暂无已记录的 RAG 命中片段。</div>
          ) : (
            chunks.map((c, idx) => (
              <div key={idx} style={{ marginBottom: 6 }}>
                <strong className="mono" style={{ color: "var(--fg)" }}>
                  [{c.filename} #{c.chunk_index} · 得分 {c.final_score.toFixed(2)}]
                </strong>{" "}
                {c.content}
              </div>
            ))
          )
        )}

        {tab === "mem" && (
          memories.length === 0 ? (
            <div>该客户暂无长期记忆画像。</div>
          ) : (
            memories.map((m) => (
              <div key={m.id}>
                · <strong style={{ color: "var(--fg)" }}>[{m.category}]</strong> {m.fact_text}
              </div>
            ))
          )
        )}

        {tab === "ctx" && (
          summary ? (
            <div>
              <strong style={{ color: "var(--fg)" }}>增量压缩摘要（已节省约 {tray?.saved_chars_est || 0} 字符）：</strong>
              {summary}
            </div>
          ) : (
            <div>当前对话轮数仍在滑动窗口内，尚未触发超长历史摘要压缩。</div>
          )
        )}
      </div>
    </section>
  );
}
