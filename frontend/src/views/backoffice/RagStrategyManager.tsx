import { useEffect, useState } from "react";
import { api } from "../../services/apiClient";
import type { KbDocumentItem, UserMemoryItem } from "../../types/domain";

interface Props {
  onBack: () => void;
}

export function RagStrategyManager({ onBack }: Props) {
  const [subTab, setSubTab] = useState<"docs" | "ltm" | "prompts">("docs");
  const [docs, setDocs] = useState<KbDocumentItem[]>([]);
  const [threshold, setThreshold] = useState(0.45);
  const [memories, setMemories] = useState<UserMemoryItem[]>([]);
  const [prompts, setPrompts] = useState<Record<string, string>>({});
  const [editingPromptKey, setEditingPromptKey] = useState("after_sales_refund");
  const [promptDraft, setPromptDraft] = useState("");

  // Upload doc modal state
  const [showUpload, setShowUpload] = useState(false);
  const [newFilename, setNewFilename] = useState("vip_compensation_rule.md");
  const [newTitle, setNewTitle] = useState("VIP 客户专属服务规范");
  const [newContent, setNewContent] = useState("");

  // Add/edit memory state
  const [editingMemId, setEditingMemId] = useState<number | null>(null);
  const [memDraft, setMemDraft] = useState("");
  const [newMemUser, setNewMemUser] = useState("user_001");
  const [newMemText, setNewMemText] = useState("");
  const [toast, setToast] = useState("");

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(""), 2500);
  };

  const loadAll = async () => {
    const [dRes, mRes, pRes] = await Promise.all([
      api.getKnowledgeDocs(),
      api.listMemories(),
      api.getPrompts(),
    ]);
    setDocs(dRes.documents);
    setThreshold(dRes.threshold);
    setMemories(mRes.memories);
    setPrompts(pRes.prompts);
    setPromptDraft(pRes.prompts[editingPromptKey] || "");
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleThresholdCommit = async (val: number) => {
    setThreshold(val);
    await api.updateThreshold(val);
    notify(`检索阈值已更新为 ${val.toFixed(2)}`);
  };

  const handleUploadDoc = async () => {
    if (!newFilename.trim() || !newContent.trim()) return;
    await api.uploadKnowledgeDoc({
      filename: newFilename.trim(),
      title: newTitle.trim() || newFilename.trim(),
      category: "custom",
      content: newContent.trim(),
    });
    setShowUpload(false);
    setNewContent("");
    await loadAll();
    notify("新文档已完成切分与 BAAI/bge-m3 向量化入库");
  };

  const handleSaveMemory = async (m: UserMemoryItem) => {
    await api.updateMemory(m.id, m.category, memDraft);
    setEditingMemId(null);
    await loadAll();
    notify("长期记忆已更新");
  };

  const handleAddMemory = async () => {
    if (!newMemText.trim()) return;
    await api.createMemory(newMemUser, "preference", newMemText.trim());
    setNewMemText("");
    await loadAll();
    notify("已新增长期记忆");
  };

  const handleSavePrompt = async () => {
    const res = await api.updatePrompt(editingPromptKey, promptDraft);
    setPrompts(res.prompts);
    notify(`已保存 [${editingPromptKey}] 系统指令`);
  };

  return (
    <div className="right-pane">
      <header className="pane-header">
        <div style={{ display: "flex", gap: 12 }}>
          <button className={`btn-ghost ${subTab === "docs" ? "active" : ""}`} onClick={() => setSubTab("docs")}>
            RAG 文档与阈值 ({docs.length})
          </button>
          <button className={`btn-ghost ${subTab === "ltm" ? "active" : ""}`} onClick={() => setSubTab("ltm")}>
            长期记忆库（增删改）({memories.length})
          </button>
          <button className={`btn-ghost ${subTab === "prompts" ? "active" : ""}`} onClick={() => setSubTab("prompts")}>
            分意图系统指令
          </button>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {toast && <span style={{ fontSize: 12, color: "var(--primary)" }}>{toast}</span>}
          <button className="btn" onClick={onBack}>
            返回工作队列
          </button>
        </div>
      </header>

      <div style={{ flex: 1, overflowY: "auto", padding: 22 }}>
        {subTab === "docs" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div
              style={{
                paddingBottom: 14,
                borderBottom: "1px solid var(--card-border)",
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: 12.5 }}>
                <strong>有效检索分数阈值（低于此值不上传大模型，防幻觉截断）：</strong>
                <input
                  type="range"
                  min="0.20"
                  max="0.85"
                  step="0.05"
                  value={threshold}
                  onChange={(e) => handleThresholdCommit(Number(e.target.value))}
                />
                <span className="mono" style={{ fontWeight: 600 }}>{threshold.toFixed(2)}</span>
              </div>
              <button className="btn btn-solid" onClick={() => setShowUpload(!showUpload)}>
                {showUpload ? "取消上传" : "上传并切分新文档"}
              </button>
            </div>

            {showUpload && (
              <div className="hairline-card" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <input className="input-field" value={newFilename} onChange={(e) => setNewFilename(e.target.value)} placeholder="文档文件名，如 policy.md" />
                  <input className="input-field" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder="文档标题" />
                </div>
                <textarea
                  className="input-field"
                  rows={4}
                  value={newContent}
                  onChange={(e) => setNewContent(e.target.value)}
                  placeholder="粘贴业务规则正文（保存后自动滑窗分块并调用 BAAI/bge-m3 生成 1024 维向量索引）..."
                />
                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button className="btn btn-solid" onClick={handleUploadDoc}>
                    确认切分入库
                  </button>
                </div>
              </div>
            )}

            <div className="hairline-card">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>文档名称</th>
                    <th>标题</th>
                    <th>分块数</th>
                    <th>双路索引 (bge-m3 + BM25)</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {docs.map((d) => (
                    <tr key={d.id}>
                      <td className="mono">{d.filename}</td>
                      <td>{d.title}</td>
                      <td className="mono">{d.chunk_count}</td>
                      <td>已就绪</td>
                      <td>
                        <span
                          style={{ color: "var(--error)", cursor: "pointer" }}
                          onClick={async () => {
                            await api.deleteKnowledgeDoc(d.id);
                            await loadAll();
                            notify("文档已删除");
                          }}
                        >
                          删除
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {subTab === "ltm" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ display: "flex", gap: 8 }}>
              <select className="input-field" style={{ width: 140 }} value={newMemUser} onChange={(e) => setNewMemUser(e.target.value)}>
                <option value="user_001">user_001</option>
                <option value="user_002">user_002</option>
              </select>
              <input
                className="input-field"
                value={newMemText}
                onChange={(e) => setNewMemText(e.target.value)}
                placeholder="手动补充客户长期记忆（对话过程中也会由大模型在回复后异步提取）..."
              />
              <button className="btn btn-solid" onClick={handleAddMemory}>
                新增记忆
              </button>
            </div>

            <div className="hairline-card">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>客户 ID</th>
                    <th>分类</th>
                    <th>长期记忆事实内容</th>
                    <th>来源</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {memories.map((m) => (
                    <tr key={m.id}>
                      <td className="mono">{m.user_id}</td>
                      <td>{m.category}</td>
                      <td>
                        {editingMemId === m.id ? (
                          <input className="input-field" value={memDraft} onChange={(e) => setMemDraft(e.target.value)} />
                        ) : (
                          m.fact_text
                        )}
                      </td>
                      <td className="mono" style={{ color: "var(--muted)" }}>{m.source_session_id || "async"}</td>
                      <td style={{ whiteSpace: "nowrap" }}>
                        {editingMemId === m.id ? (
                          <span style={{ color: "var(--primary)", cursor: "pointer", marginRight: 10 }} onClick={() => handleSaveMemory(m)}>
                            保存
                          </span>
                        ) : (
                          <span
                            style={{ color: "var(--primary)", cursor: "pointer", marginRight: 10 }}
                            onClick={() => {
                              setEditingMemId(m.id);
                              setMemDraft(m.fact_text);
                            }}
                          >
                            编辑
                          </span>
                        )}
                        <span
                          style={{ color: "var(--error)", cursor: "pointer" }}
                          onClick={async () => {
                            await api.deleteMemory(m.id);
                            await loadAll();
                            notify("记忆已删除");
                          }}
                        >
                          删除
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {subTab === "prompts" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ color: "var(--muted)", fontSize: 12 }}>
              Stage 2 后置上下文阶段按意图动态加载对应 System Prompt，避免全量提示词混杂串台：
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {Object.keys(prompts).map((k) => (
                <button
                  key={k}
                  className={`btn ${editingPromptKey === k ? "btn-solid" : ""}`}
                  onClick={() => {
                    setEditingPromptKey(k);
                    setPromptDraft(prompts[k] || "");
                  }}
                >
                  {k}
                </button>
              ))}
            </div>
            <textarea
              className="input-field mono"
              rows={7}
              value={promptDraft}
              onChange={(e) => setPromptDraft(e.target.value)}
            />
            <div>
              <button className="btn btn-solid" onClick={handleSavePrompt}>
                保存该意图系统指令
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
