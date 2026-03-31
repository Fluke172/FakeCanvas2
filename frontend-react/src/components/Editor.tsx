import { useMemo, useState, useRef } from "react";
import { useCopilotAction, useCopilotReadable } from "@copilotkit/react-core";
import MonacoEditor from "@monaco-editor/react";
import type { editor } from "monaco-editor";

type Language = "javascript" | "typescript" | "python" | "html" | "css" | "markdown" | "json";
type Proposal = { id: string; title: string; code: string; createdAt: number };
type SnapshotSummary = { id: number; title: string; created_at: string; display_name?: string };
type OcrResult = { text: string; language: string; lines: string[]; updatedAt: number };
type OcrPage = { id: "editor-ocr"; title: string; type: "ocr"; closable: true };
type ComparePage = {
  id: string;
  title: string;
  type: "compare";
  closable: boolean;
  leftSource: string; // current | proposal:<id> | snapshot:<id>
  rightSource: string; // current | proposal:<id> | snapshot:<id>
  originalCode: string;
  modifiedCode: string;
};
type WorkspacePage = { id: "editor-main"; title: string; type: "editor"; closable: false } | OcrPage | ComparePage;
type PendingApproval = { proposalId: string; title: string };

export default function Editor() {
  const [code, setCode] = useState(`// 欢迎使用 Canvas 协作编辑器！
// 试试对 AI 说：
// - "先生成候选代码，用对照页比较后再应用"
// - "写一个快速排序函数"

function hello() {
  console.log("Hello, World!");
}
`);
  const [language, setLanguage] = useState<Language>("javascript");
  const [title, setTitle] = useState("未命名文档");
  const editorRef = useRef<editor.IStandaloneCodeEditor | null>(null);

  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [snapshots, setSnapshots] = useState<SnapshotSummary[]>([]);
  const [pages, setPages] = useState<WorkspacePage[]>([
    { id: "editor-main", title: "主编辑器", type: "editor", closable: false },
  ]);
  const [activePageId, setActivePageId] = useState<string>("editor-main");
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);
  const [latestImageBase64, setLatestImageBase64] = useState<string>("");
  const [latestImageName, setLatestImageName] = useState<string>("");
  const [ocrResult, setOcrResult] = useState<OcrResult | null>(null);
  const [ocrTextCode, setOcrTextCode] = useState<string>("");

  const backendBase = (import.meta as any)?.env?.VITE_BACKEND_URL || "http://127.0.0.1:8090";
  const activePage = pages.find((p) => p.id === activePageId) || pages[0];

  useCopilotReadable({ description: "当前编辑器的完整代码内容", value: code });
  useCopilotReadable({ description: "当前编辑器使用的编程语言", value: language });
  useCopilotReadable({ description: "代码总行数", value: code.split("\n").length });
  useCopilotReadable({ description: "最近一次 OCR 识别文本", value: ocrResult?.text || "" });
  useCopilotReadable({ description: "最近一次 OCR 识别语言", value: ocrResult?.language || "unknown" });
  useCopilotReadable({ description: "最近一次上传图片文件名", value: latestImageName || "" });

  async function loadSnapshots() {
    try {
      const res = await fetch(`${backendBase}/api/snapshots`);
      const data = await res.json();
      if (data?.success) {
        setSnapshots(data.snapshots || []);
      }
    } catch (e) {
      console.error("加载快照失败:", e);
    }
  }

  async function saveSnapshot(snapshotTitle?: string, codeOverride?: string) {
    try {
      const res = await fetch(`${backendBase}/api/snapshots`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: snapshotTitle || title, code: codeOverride ?? code }),
      });
      const data = await res.json();
      await loadSnapshots();
      return data?.snapshot;
    } catch (e) {
      console.error("保存快照失败:", e);
      return null;
    }
  }

  async function getSnapshotCode(id: number): Promise<string | null> {
    try {
      const res = await fetch(`${backendBase}/api/snapshots/${id}`);
      const data = await res.json();
      if (data?.success) return data?.snapshot?.code || "";
      return null;
    } catch (e) {
      console.error("读取快照失败:", e);
      return null;
    }
  }

  async function fileToBase64(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  async function runOcrRecognition(input?: { imageBase64?: string; imageUrl?: string }) {
    const imageBase64 = input?.imageBase64 ?? latestImageBase64;
    const imageUrl = input?.imageUrl;
    if (!imageBase64 && !imageUrl) return "请先上传图片，或提供 imageUrl。";
    try {
      const res = await fetch(`${backendBase}/api/ocr/recognize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ imageBase64, imageUrl }),
      });
      const data = await res.json();
      if (!res.ok || !data?.success) return `OCR 失败：${data?.detail || "未知错误"}`;
      const result = data?.ocr || {};
      const recognizedText = String(result.text || "");
      setOcrResult({
        text: recognizedText,
        language: result.language || "unknown",
        lines: Array.isArray(result.lines) ? result.lines : [],
        updatedAt: Date.now(),
      });
      openOrFocusOcrPage(recognizedText);
      return `OCR 完成，识别语言：${result.language || "unknown"}，共 ${(result.lines || []).length} 行文字。`;
    } catch (e) {
      console.error("OCR 请求失败:", e);
      return "OCR 请求失败，请检查后端或阿里云配置。";
    }
  }

  function snapshotIdFromSource(source: string): number | null {
    if (!source.startsWith("snapshot:")) return null;
    const sid = Number(source.replace("snapshot:", ""));
    return Number.isFinite(sid) ? sid : null;
  }

  async function deleteSnapshot(id: number) {
    try {
      const res = await fetch(`${backendBase}/api/snapshots/${id}`, { method: "DELETE" });
      const data = await res.json();
      if (!res.ok || !data?.success) {
        console.error("删除快照失败:", data);
        return false;
      }
      setSnapshots((prev) => prev.filter((s) => s.id !== id));
      setPages((prev) =>
        prev.map((p) => {
          if (p.type !== "compare") return p;
          const leftReset = p.leftSource === `snapshot:${id}` ? "current" : p.leftSource;
          const rightReset = p.rightSource === `snapshot:${id}` ? "current" : p.rightSource;
          return { ...p, leftSource: leftReset, rightSource: rightReset };
        })
      );
      return true;
    } catch (e) {
      console.error("删除快照失败:", e);
      return false;
    }
  }

  function buildSmartProposalTitle(fallbackTitle: string, generatedCode: string): string {
    const trimmed = (fallbackTitle || "").trim();
    if (trimmed && !/^AI\s*(全量重写方案|生成候选|插入代码|替换|删除)/.test(trimmed)) return trimmed;

    const functionMatch = generatedCode.match(/function\s+([A-Za-z0-9_]+)/);
    if (functionMatch?.[1]) return `实现函数 ${functionMatch[1]}`;
    const classMatch = generatedCode.match(/class\s+([A-Za-z0-9_]+)/);
    if (classMatch?.[1]) return `新增类 ${classMatch[1]}`;
    const arrowMatch = generatedCode.match(/const\s+([A-Za-z0-9_]+)\s*=\s*\(/);
    if (arrowMatch?.[1]) return `实现逻辑 ${arrowMatch[1]}`;
    return trimmed || "LLM 代码方案";
  }

  function getSourceFullLabel(source: string): string {
    if (source === "current") return "当前编辑器代码";
    if (source.startsWith("proposal:")) {
      const pid = source.replace("proposal:", "");
      const proposal = proposals.find((p) => p.id === pid);
      return proposal ? `候选 - ${proposal.title}` : "候选";
    }
    if (source.startsWith("snapshot:")) {
      const sid = Number(source.replace("snapshot:", ""));
      const snap = snapshots.find((s) => s.id === sid);
      return snap ? `快照 #${snap.id} - ${snap.title}` : `快照 #${sid}`;
    }
    return source;
  }

  async function getCodeBySource(source: string): Promise<string> {
    if (source === "current") return code;
    if (source.startsWith("proposal:")) {
      const pid = source.replace("proposal:", "");
      const proposal = proposals.find((p) => p.id === pid);
      return proposal?.code || "";
    }
    if (source.startsWith("snapshot:")) {
      const sid = Number(source.replace("snapshot:", ""));
      const snapCode = await getSnapshotCode(sid);
      return snapCode ?? "";
    }
    return "";
  }

  function focusComparePageWithProposal(proposal: Proposal, baselineCode: string) {
    let targetPageId = "";
    setPages((prev) => {
      const existing = prev.find((p) => p.type === "compare") as ComparePage | undefined;
      if (existing) {
        targetPageId = existing.id;
        return prev.map((p) =>
          p.id === existing.id
            ? {
                ...p,
                leftSource: "current",
                rightSource: `proposal:${proposal.id}`,
                originalCode: baselineCode,
                modifiedCode: proposal.code,
              }
            : p
        );
      }

      const pageId = `compare-${Date.now()}`;
      targetPageId = pageId;
      const page: ComparePage = {
        id: pageId,
        title: `对照组 ${prev.filter((p) => p.type === "compare").length + 1}`,
        type: "compare",
        closable: true,
        leftSource: "current",
        rightSource: `proposal:${proposal.id}`,
        originalCode: baselineCode,
        modifiedCode: proposal.code,
      };
      return [...prev, page];
    });
    if (targetPageId) setActivePageId(targetPageId);
  }

  async function createProposalFromGeneratedCode(nextCode: string, proposalTitle: string) {
    const baselineCode = code;
    const smartTitle = buildSmartProposalTitle(proposalTitle, nextCode);
    await saveSnapshot(`LLM 输出 - ${smartTitle} - ${new Date().toLocaleString()}`, nextCode);

    const item: Proposal = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      title: smartTitle,
      code: nextCode,
      createdAt: Date.now(),
    };
    setProposals((prev) => [item, ...prev]);
    focusComparePageWithProposal(item, baselineCode);
    setPendingApproval({ proposalId: item.id, title: item.title });
    return item;
  }

  function openComparePage() {
    const pageId = `compare-${Date.now()}`;
    const page: ComparePage = {
      id: pageId,
      title: `对照组 ${pages.filter((p) => p.type === "compare").length + 1}`,
      type: "compare",
      closable: true,
      leftSource: "current",
      rightSource: proposals[0] ? `proposal:${proposals[0].id}` : "current",
      originalCode: code,
      modifiedCode: proposals[0]?.code || "",
    };
    setPages((prev) => [...prev, page]);
    setActivePageId(pageId);
  }

  function closePage(pageId: string) {
    if (pageId === "editor-main") return;
    setPages((prev) => prev.filter((p) => p.id !== pageId));
    if (activePageId === pageId) setActivePageId("editor-main");
  }

  function openOrFocusOcrPage(text: string) {
    setOcrTextCode(text);
    setPages((prev) => {
      if (prev.some((p) => p.id === "editor-ocr")) return prev;
      return [...prev, { id: "editor-ocr", title: "图片识别", type: "ocr", closable: true }];
    });
    setActivePageId("editor-ocr");
  }

  function updateComparePage(pageId: string, patch: Partial<ComparePage>) {
    setPages((prev) =>
      prev.map((p) => {
        if (p.id !== pageId || p.type !== "compare") return p;
        return { ...p, ...patch };
      })
    );
  }

  async function runCompare(pageId: string) {
    const page = pages.find((p) => p.id === pageId);
    if (!page || page.type !== "compare") return;
    const leftCode = await getCodeBySource(page.leftSource);
    const rightCode = await getCodeBySource(page.rightSource);
    updateComparePage(pageId, {
      originalCode: leftCode,
      modifiedCode: rightCode,
    });
  }

  async function applyCompareRightToEditor(pageId: string) {
    const page = pages.find((p) => p.id === pageId);
    if (!page || page.type !== "compare") return;
    setCode(page.modifiedCode);
  }

  const activeProposal = useMemo(() => proposals[0] || null, [proposals]);

  async function applyProposalById(proposalId: string) {
    const proposal = proposals.find((p) => p.id === proposalId);
    if (!proposal) return;
    setCode(proposal.code);
  }

  useCopilotAction({
    name: "proposeCode",
    description: "提出一份新的代码候选，不直接应用，用户会在对照页中确认。",
    parameters: [
      { name: "newCode", type: "string", description: "候选代码的完整文本", required: true },
      { name: "title", type: "string", description: "可选候选标题", required: false },
    ],
    handler: async ({ newCode, title: propTitle }) => {
      await createProposalFromGeneratedCode(newCode, propTitle || "AI 生成候选");
      return "已加入对照组并保存快照，等待你确认是否替换主编辑器。";
    },
  });

  useCopilotAction({
    name: "insertCode",
    description: "在编辑器的指定行号位置插入新代码。如果不指定行号，则在末尾添加。可传入 title 作为候选标题，建议基于用户需求给出简洁摘要。",
    parameters: [
      { name: "code", type: "string", description: "要插入的代码内容", required: true },
      { name: "lineNumber", type: "number", description: "要插入的行号（从 1 开始）", required: false },
      { name: "title", type: "string", description: "候选标题（建议根据用户问题摘要）", required: false },
    ],
    handler: async ({ code: newCode, lineNumber, title: proposalTitle }) => {
      const lines = code.split("\n");
      if (lineNumber !== undefined && lineNumber > 0 && lineNumber <= lines.length + 1) lines.splice(lineNumber - 1, 0, newCode);
      else lines.push("", newCode);
      await createProposalFromGeneratedCode(lines.join("\n"), proposalTitle || `AI 插入代码（第 ${lineNumber || lines.length} 行）`);
      return "插入方案已加入对照组并保存快照，请确认是否替换。";
    },
  });

  useCopilotAction({
    name: "replaceCode",
    description: "替换编辑器中指定行范围的代码。可传入 title 作为候选标题，建议基于用户需求给出简洁摘要。",
    parameters: [
      { name: "startLine", type: "number", description: "起始行号（从 1 开始）", required: true },
      { name: "endLine", type: "number", description: "结束行号（从 1 开始）", required: true },
      { name: "newCode", type: "string", description: "新的代码内容", required: true },
      { name: "title", type: "string", description: "候选标题（建议根据用户问题摘要）", required: false },
    ],
    handler: async ({ startLine, endLine, newCode, title: proposalTitle }) => {
      const lines = code.split("\n");
      if (startLine < 1 || endLine > lines.length || startLine > endLine) return `错误：行号范围无效（总共 ${lines.length} 行）`;
      lines.splice(startLine - 1, endLine - startLine + 1, newCode);
      await createProposalFromGeneratedCode(lines.join("\n"), proposalTitle || `AI 替换第 ${startLine}-${endLine} 行`);
      return "替换方案已加入对照组并保存快照，请确认是否替换。";
    },
  });

  useCopilotAction({
    name: "deleteLines",
    description: "删除编辑器中指定行范围的代码。可传入 title 作为候选标题，建议基于用户需求给出简洁摘要。",
    parameters: [
      { name: "startLine", type: "number", description: "起始行号（从 1 开始）", required: true },
      { name: "endLine", type: "number", description: "结束行号（从 1 开始）", required: true },
      { name: "title", type: "string", description: "候选标题（建议根据用户问题摘要）", required: false },
    ],
    handler: async ({ startLine, endLine, title: proposalTitle }) => {
      const lines = code.split("\n");
      if (startLine < 1 || endLine > lines.length || startLine > endLine) return `错误：行号范围无效（总共 ${lines.length} 行）`;
      lines.splice(startLine - 1, endLine - startLine + 1);
      await createProposalFromGeneratedCode(lines.join("\n"), proposalTitle || `AI 删除第 ${startLine}-${endLine} 行`);
      return "删除方案已加入对照组并保存快照，请确认是否替换。";
    },
  });

  useCopilotAction({
    name: "replaceAllCode",
    description: "完全替换编辑器中的所有代码。可传入 title 作为候选标题，建议基于用户需求给出简洁摘要。",
    parameters: [
      { name: "newCode", type: "string", description: "新的完整代码", required: true },
      { name: "title", type: "string", description: "候选标题（建议根据用户问题摘要）", required: false },
    ],
    handler: async ({ newCode, title: proposalTitle }) => {
      await createProposalFromGeneratedCode(newCode, proposalTitle || "AI 全量重写方案");
      return "全量方案已加入对照组并保存快照，请确认是否替换。";
    },
  });

  useCopilotAction({
    name: "setLanguage",
    description: "设置编辑器的编程语言",
    parameters: [{ name: "language", type: "string", description: "语言名称", required: true }],
    handler: async ({ language: lang }) => {
      const validLanguages = ["javascript", "typescript", "python", "html", "css", "markdown", "json"];
      if (validLanguages.includes(lang)) {
        setLanguage(lang as Language);
        return `已切换到 ${lang}`;
      }
      return `不支持的语言：${lang}`;
    },
  });

  useCopilotAction({
    name: "recognizeLatestImage",
    description: "对最近上传的图片执行阿里云 OCR，并返回识别文本和语言。",
    parameters: [],
    handler: async () => runOcrRecognition(),
  });

  async function applyLatestProposal() {
    if (!activeProposal) return;
    await applyProposalById(activeProposal.id);
  }

  const handleEditorDidMount = (instance: editor.IStandaloneCodeEditor) => {
    editorRef.current = instance;
    loadSnapshots();
  };

  return (
    <div className="editor-container">
      <div className="editor-header">
        <div className="title-section">
          <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} className="title-input" placeholder="文档标题" />
          <div className="tab-strip">
            {pages.map((page) => (
              <button
                key={page.id}
                className={`tab-item ${activePageId === page.id ? "active" : ""}`}
                onClick={() => setActivePageId(page.id)}
              >
                <span>{page.title}</span>
                {page.closable && (
                  <span
                    className="tab-close"
                    onClick={(e) => {
                      e.stopPropagation();
                      closePage(page.id);
                    }}
                  >
                    ×
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>

        <div className="editor-controls">
          <label className="upload-btn" title="上传图片用于 OCR">
            上传图片
            <input
              type="file"
              accept="image/*"
              style={{ display: "none" }}
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                const b64 = await fileToBase64(file);
                setLatestImageBase64(b64);
                setLatestImageName(file.name);
              }}
            />
          </label>
          <button onClick={() => runOcrRecognition()} disabled={!latestImageBase64}>图片 OCR</button>
          <select value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
            <option value="javascript">JavaScript</option>
            <option value="typescript">TypeScript</option>
            <option value="python">Python</option>
            <option value="html">HTML</option>
            <option value="css">CSS</option>
            <option value="markdown">Markdown</option>
            <option value="json">JSON</option>
          </select>
          <button onClick={openComparePage}>打开对照页</button>
          <button onClick={() => saveSnapshot(`手动保存 - ${new Date().toLocaleString()}`)}>保存快照</button>
          <button onClick={applyLatestProposal} disabled={!activeProposal}>应用最新候选</button>
          <button onClick={() => setCode("")}>清空</button>
        </div>
      </div>

      <div className="editor-content">
        {activePage.type === "editor" ? (
          <MonacoEditor
            height="100%"
            language={language}
            value={code}
            onChange={(value) => setCode(value || "")}
            onMount={handleEditorDidMount}
            theme="vs-dark"
            options={{
              minimap: { enabled: false },
              fontSize: 14,
              lineNumbers: "on",
              scrollBeyondLastLine: false,
              automaticLayout: true,
              tabSize: 2,
              wordWrap: "on",
            }}
          />
        ) : activePage.type === "ocr" ? (
          <MonacoEditor
            height="100%"
            language="markdown"
            value={ocrTextCode}
            onChange={(value) => setOcrTextCode(value || "")}
            theme="vs-dark"
            options={{
              minimap: { enabled: false },
              fontSize: 14,
              lineNumbers: "on",
              scrollBeyondLastLine: false,
              automaticLayout: true,
              wordWrap: "on",
            }}
          />
        ) : (
          <div className="compare-page">
            <div className="compare-toolbar">
              <div className="compare-item">
                <label>左侧代码来源</label>
                <div className="source-select-row" data-full-name={getSourceFullLabel(activePage.leftSource)}>
                  <select
                    value={activePage.leftSource}
                    onChange={(e) => updateComparePage(activePage.id, { leftSource: e.target.value })}
                  >
                    <option value="current">当前编辑器代码</option>
                    {proposals.map((p) => (
                      <option key={`left-proposal-${p.id}`} value={`proposal:${p.id}`}>
                        候选 - {p.title}
                      </option>
                    ))}
                    {snapshots.map((s) => (
                      <option key={`left-snapshot-${s.id}`} value={`snapshot:${s.id}`}>
                        {s.display_name || `快照 #${s.id} - ${s.title}`}
                      </option>
                    ))}
                  </select>
                  <button
                    className="snapshot-delete-btn"
                    disabled={!activePage.leftSource.startsWith("snapshot:")}
                    title="删除当前选中快照"
                    onClick={async () => {
                      const sid = snapshotIdFromSource(activePage.leftSource);
                      if (!sid) return;
                      const ok = window.confirm("确认删除该快照吗？该操作会同步从数据库删除，且不可恢复。");
                      if (!ok) return;
                      await deleteSnapshot(sid);
                    }}
                  >
                    ×
                  </button>
                </div>
              </div>
              <div className="compare-item">
                <label>右侧代码来源</label>
                <div className="source-select-row" data-full-name={getSourceFullLabel(activePage.rightSource)}>
                  <select
                    value={activePage.rightSource}
                    onChange={(e) => updateComparePage(activePage.id, { rightSource: e.target.value })}
                  >
                    <option value="current">当前编辑器代码</option>
                    {proposals.map((p) => (
                      <option key={`right-proposal-${p.id}`} value={`proposal:${p.id}`}>
                        候选 - {p.title}
                      </option>
                    ))}
                    {snapshots.map((s) => (
                      <option key={`right-snapshot-${s.id}`} value={`snapshot:${s.id}`}>
                        {s.display_name || `快照 #${s.id} - ${s.title}`}
                      </option>
                    ))}
                  </select>
                  <button
                    className="snapshot-delete-btn"
                    disabled={!activePage.rightSource.startsWith("snapshot:")}
                    title="删除当前选中快照"
                    onClick={async () => {
                      const sid = snapshotIdFromSource(activePage.rightSource);
                      if (!sid) return;
                      const ok = window.confirm("确认删除该快照吗？该操作会同步从数据库删除，且不可恢复。");
                      if (!ok) return;
                      await deleteSnapshot(sid);
                    }}
                  >
                    ×
                  </button>
                </div>
              </div>
              <button className="action-btn" onClick={() => runCompare(activePage.id)}>
                开始对比
              </button>
              <button className="action-btn" onClick={() => applyCompareRightToEditor(activePage.id)}>
                应用右侧到主编辑器
              </button>
            </div>

            <div className="compare-body">
              <div className="compare-split">
                <div className="compare-pane">
                  <div className="compare-pane-title">左侧</div>
                  <MonacoEditor
                    height="100%"
                    language={language}
                    value={activePage.originalCode}
                    onChange={(value) => updateComparePage(activePage.id, { originalCode: value || "" })}
                    theme="vs-dark"
                    options={{
                      minimap: { enabled: false },
                      fontSize: 14,
                      lineNumbers: "on",
                      scrollBeyondLastLine: false,
                      automaticLayout: true,
                      tabSize: 2,
                      wordWrap: "on",
                    }}
                  />
                </div>
                <div className="compare-pane">
                  <div className="compare-pane-title">右侧</div>
                  <MonacoEditor
                    height="100%"
                    language={language}
                    value={activePage.modifiedCode}
                    onChange={(value) => updateComparePage(activePage.id, { modifiedCode: value || "" })}
                    theme="vs-dark"
                    options={{
                      minimap: { enabled: false },
                      fontSize: 14,
                      lineNumbers: "on",
                      scrollBeyondLastLine: false,
                      automaticLayout: true,
                      tabSize: 2,
                      wordWrap: "on",
                    }}
                  />
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="status-bar">
        <div className="status-item">
          <span>行数: {code.split("\n").length}</span>
          <span className="badge">{language}</span>
          <span className="badge">候选组: {proposals.length}</span>
          <span className="badge">快照: {snapshots.length}</span>
          <span className="badge">OCR: {ocrResult ? ocrResult.language : "none"}</span>
        </div>
        <div className="status-item">
          <span>⚡ 赛博协作模式</span>
        </div>
      </div>

      {pendingApproval && (
        <div className="approval-overlay">
          <div className="approval-card">
            <div className="approval-title">Human in the Loop</div>
            <div className="approval-desc">
              已生成并保存快照：<strong>{pendingApproval.title}</strong>
              <br />
              是否同意替换主编辑器代码？
            </div>
            <div className="approval-actions">
              <button
                className="action-btn"
                onClick={async () => {
                  await applyProposalById(pendingApproval.proposalId);
                  setPendingApproval(null);
                }}
              >
                同意替换
              </button>
              <button
                className="action-btn secondary"
                onClick={() => {
                  setPendingApproval(null);
                }}
              >
                先不替换（仅保留对照组）
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
