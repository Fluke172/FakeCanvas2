"""
真正的 CopilotKit Agent 实现
使用 LangGraph 和 CopilotKit Python SDK
"""
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Annotated
import os
import json
from dotenv import load_dotenv
import sqlite3
from datetime import datetime

# LangChain 和 LangGraph
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_stream_writer
from langgraph.prebuilt import ToolNode, tools_condition
# CopilotKit

from copilotkit import LangGraphAGUIAgent
from ag_ui_langgraph import add_langgraph_fastapi_endpoint
COPILOTKIT_AVAILABLE = True


load_dotenv()

app = FastAPI(title="CopilotKit Agent 后端")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================
# Agent State 定义
# ============================================

class SteamState(TypedDict):
    messages: Annotated[list, add_messages]
    streaming_text: str
    current_code: str
    language: str

class AgentState(TypedDict):
    """Agent 状态"""
    messages: Annotated[list, add_messages]
    current_code: str
    language: str

# ============================================
# Agent 工具定义
# ============================================

class InsertCodeInput(BaseModel):
    """插入代码的输入"""
    code: str = Field(description="要插入的代码内容")
    lineNumber: int = Field(description="要插入的行号（从 1 开始）")

class ReplaceCodeInput(BaseModel):
    """替换代码的输入"""
    startLine: int = Field(description="起始行号（从 1 开始）")
    endLine: int = Field(description="结束行号（从 1 开始）")
    newCode: str = Field(description="新的代码内容")

class DeleteLinesInput(BaseModel):
    """删除代码的输入"""
    startLine: int = Field(description="起始行号（从 1 开始）")
    endLine: int = Field(description="结束行号（从 1 开始）")

class ReplaceAllCodeInput(BaseModel):
    """替换全部代码的输入"""
    newCode: str = Field(description="新的完整代码")

class SetLanguageInput(BaseModel):
    """设置语言的输入"""
    language: str = Field(description="编程语言：javascript, typescript, python, html, css, markdown")

# ============================================
# Agent 工具函数
# ============================================

def insert_code_tool(code: str, lineNumber: int) -> str:
    """在指定行插入代码"""
    return json.dumps({
        "type": "insertCode",
        "code": code,
        "lineNumber": lineNumber
    })

def replace_code_tool(startLine: int, endLine: int, newCode: str) -> str:
    """替换指定范围的代码"""
    return json.dumps({
        "type": "replaceCode",
        "startLine": startLine,
        "endLine": endLine,
        "code": newCode
    })

def delete_lines_tool(startLine: int, endLine: int) -> str:
    """删除指定行"""
    return json.dumps({
        "type": "deleteLines",
        "startLine": startLine,
        "endLine": endLine
    })

def replace_all_code_tool(newCode: str) -> str:
    """替换全部代码"""
    return json.dumps({
        "type": "replaceAllCode",
        "code": newCode
    })

def set_language_tool(language: str) -> str:
    """设置编程语言"""
    return json.dumps({
        "type": "setLanguage",
        "language": language
    })

# 仅提议，不直接应用的代码候选
def propose_code_tool(newCode: str, title: str | None = None) -> str:
    return json.dumps({
        "type": "proposeCode",
        "title": title or "AI 生成候选",
        "code": newCode
    })

# ============================================
# Backend 持久化（SQLite）
# ============================================
DB_PATH = os.getenv("SNAPSHOT_DB_PATH", "snapshots.db")

def _snapshot_display_name(snap_id: int, title: str, created_at: str) -> str:
    """返回简化快照名，便于前端下拉展示"""
    short_title = (title or "snapshot").strip().replace("\n", " ")
    if len(short_title) > 16:
        short_title = short_title[:16] + "..."
    # ISO 时间截取时分
    hhmm = ""
    if "T" in created_at and len(created_at) >= 16:
        hhmm = created_at[11:16]
    return f"S{snap_id:03d} {hhmm} {short_title}".strip()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    try:
        c = conn.cursor()
        c.execute("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            code TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """)
        conn.commit()
    finally:
        conn.close()

def db_save_snapshot(title: str, code: str) -> Dict[str, Any]:
    conn = sqlite3.connect(DB_PATH)
    try:
        c = conn.cursor()
        ts = datetime.utcnow().isoformat()
        c.execute("INSERT INTO snapshots (title, code, created_at) VALUES (?, ?, ?)", (title, code, ts))
        conn.commit()
        snap_id = c.lastrowid
        return {
            "id": snap_id,
            "title": title,
            "created_at": ts,
            "display_name": _snapshot_display_name(snap_id, title, ts),
        }
    finally:
        conn.close()

def db_list_snapshots(limit: int = 50) -> list[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    try:
        c = conn.cursor()
        c.execute("SELECT id, title, created_at FROM snapshots ORDER BY id DESC LIMIT ?", (limit,))
        rows = c.fetchall()
        return [
            {
                "id": r[0],
                "title": r[1],
                "created_at": r[2],
                "display_name": _snapshot_display_name(r[0], r[1], r[2]),
            }
            for r in rows
        ]
    finally:
        conn.close()

def db_get_snapshot(snap_id: int) -> Dict[str, Any] | None:
    conn = sqlite3.connect(DB_PATH)
    try:
        c = conn.cursor()
        c.execute("SELECT id, title, code, created_at FROM snapshots WHERE id = ?", (snap_id,))
        row = c.fetchone()
        if row:
            return {
                "id": row[0],
                "title": row[1],
                "code": row[2],
                "created_at": row[3],
                "display_name": _snapshot_display_name(row[0], row[1], row[3]),
            }
        return None
    finally:
        conn.close()


def db_delete_snapshot(snap_id: int) -> bool:
    conn = sqlite3.connect(DB_PATH)
    try:
        c = conn.cursor()
        c.execute("DELETE FROM snapshots WHERE id = ?", (snap_id,))
        conn.commit()
        return c.rowcount > 0
    finally:
        conn.close()


class SaveSnapshotRequest(BaseModel):
    title: Optional[str] = None
    code: str


@app.get("/api/snapshots")
async def api_list_snapshots(limit: int = 50):
    rows = db_list_snapshots(limit=max(1, min(limit, 200)))
    return {"success": True, "snapshots": rows}


@app.post("/api/snapshots")
async def api_save_snapshot(payload: SaveSnapshotRequest):
    title = (payload.title or "").strip() or "Untitled Snapshot"
    result = db_save_snapshot(title=title, code=payload.code)
    return {"success": True, "snapshot": result}


@app.get("/api/snapshots/{snap_id}")
async def api_get_snapshot(snap_id: int):
    row = db_get_snapshot(snap_id)
    if not row:
        raise HTTPException(status_code=404, detail="snapshot not found")
    return {"success": True, "snapshot": row}


@app.delete("/api/snapshots/{snap_id}")
async def api_delete_snapshot(snap_id: int):
    deleted = db_delete_snapshot(snap_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="snapshot not found")
    return {"success": True, "deleted_id": snap_id}

# ============================================
# LangGraph Agents 构建（UI Graph 与 Backend Graph 分离）
# ============================================

def create_ui_graph():
    """创建仅与前端 CopilotKit 对接、返回 schema 的 UI 图，不做真实副作用"""

    # 初始化 LLM
    llm = ChatOpenAI(
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        temperature=0.7,
    )

    # 绑定工具
    from langchain_core.tools import tool
    @tool
    def insertCode(code: str, lineNumber: int) -> str:
        """在编辑器的指定行号位置插入新代码"""
        return insert_code_tool(code, lineNumber)
    @tool
    def replaceCode(startLine: int, endLine: int, newCode: str) -> str:
        """替换编辑器中指定行范围的代码"""
        return replace_code_tool(startLine, endLine, newCode)
    @tool
    def deleteLines(startLine: int, endLine: int) -> str:
        """删除编辑器中指定行范围的代码"""
        return delete_lines_tool(startLine, endLine)
    @tool
    def replaceAllCode(newCode: str) -> str:
        """完全替换编辑器中的所有代码"""
        return replace_all_code_tool(newCode)
    @tool
    def setLanguage(language: str) -> str:
        """设置编辑器的编程语言"""
        return set_language_tool(language)
    @tool
    def proposeCode(newCode: str, title: str = "AI 生成候选") -> str:
        """提出一个候选代码，不直接应用，交由前端对照与确认"""
        return propose_code_tool(newCode, title)
    tools = [insertCode, replaceCode, deleteLines, replaceAllCode, setLanguage, proposeCode]
    llm_with_tools = llm.bind_tools(tools)
    # 定义 Agent 节点
    async def ui_chatbot_stream(state: SteamState):
        current_code = state.get("current_code", "")
        language = state.get("language", "javascript")
        messages = state["messages"]
        system_message = SystemMessage(content=f"""你是一个专业的代码助手。

当前编辑器状态：
- 编程语言: {language}
- 代码内容:
```{language}
{current_code}
```

你可以使用以下工具来操作编辑器：
1. insertCode - 在指定行插入代码
2. replaceCode - 替换指定范围的代码
3. deleteLines - 删除指定行
4. replaceAllCode - 替换全部代码
5. setLanguage - 切换编程语言

重要规则：
- 当用户要求修改代码时，使用工具而不是返回代码让用户复制
- 行号从 1 开始
- 可以在一次回复中使用多个工具
- 也可以只是对话，不一定要修改代码

请用中文回复。""")
        writer = get_stream_writer()
        full_text = ""
        full_message = None
        async for chunk in llm_with_tools.astream([system_message] + messages):
            full_message = chunk if full_message is None else full_message + chunk

            # 2) 提取文本增量
            piece = ""
            if isinstance(chunk.content, str):
                piece = chunk.content
            elif isinstance(chunk.content, list):
                piece = "".join(
                    part.get("text", "")
                    for part in chunk.content
                    if isinstance(part, dict) and part.get("type") == "text"
                )

            if piece:
                full_text += piece
                writer({
                    "type": "token",
                    "delta": piece,
                    "full_text": full_text,
                })

            # 3) 把工具调用片段也打出去，方便前端看
            if getattr(chunk, "tool_call_chunks", None):
                writer({
                    "type": "tool_call_chunk",
                    "tool_call_chunks": chunk.tool_call_chunks,
                })

        if full_message is None:
            full_message = AIMessage(content=full_text)


            # if full_text is None:
            #     full_text = chunk
            # else:
            #     full_text = full_text + chunk

            # piece = chunk.content if isinstance(chunk.content, str) else ""

            # if piece:
            #     #full_text += piece

            #     writer({
            #     "type": "token",
            #     "delta": piece,
            #     })

            # if getattr(chunk, "tool_call_chunks", None):
            #     writer({
            #         "type": "tool_call_chunk",
            #         "tool_call_chunks": chunk.tool_call_chunks,
            #     })
        return {
            "messages": [full_message],
            "streaming_text": full_text,
        }

    # 构建图
    workflow = StateGraph(SteamState)
    workflow.add_node("agent", ui_chatbot_stream)
    workflow.set_entry_point("agent")
    workflow.add_edge("agent", END)
    checkpointer = InMemorySaver()
    return workflow.compile(checkpointer=checkpointer)

def create_backend_graph():
    """创建真正与后端资源（如数据库）交互的 Backend 图"""
    llm = ChatOpenAI(
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        temperature=0.3,
    )

    from langchain_core.tools import tool

    @tool
    def saveSnapshot(title: str, code: str) -> str:
        """保存当前代码为一个快照"""
        result = db_save_snapshot(title=title, code=code)
        return json.dumps({"type": "saveSnapshot", "snapshot": result})

    @tool
    def listSnapshots(limit: int = 50) -> str:
        """列出最近的代码快照"""
        rows = db_list_snapshots(limit=limit)
        return json.dumps({"type": "listSnapshots", "snapshots": rows})

    @tool
    def getSnapshot(id: int) -> str:
        """根据 id 获取代码快照"""
        row = db_get_snapshot(int(id))
        return json.dumps({"type": "getSnapshot", "snapshot": row})

    tools = [saveSnapshot, listSnapshots, getSnapshot]
    llm_with_tools = llm.bind_tools(tools)

    async def backend_stream(state: SteamState):
        current_code = state.get("current_code", "")
        language = state.get("language", "javascript")
        messages = state["messages"]
        system_message = SystemMessage(content=f"""你是后端操作代理。仅在需要时调用以下工具：
1. saveSnapshot(title, code) 保存代码快照
2. listSnapshots(limit) 列出快照
3. getSnapshot(id) 获取指定快照

当前上下文：
- language: {language}
- code length: {len(current_code)}

输出请简洁。""")
        writer = get_stream_writer()
        full_text = ""
        full_message = None
        async for chunk in llm_with_tools.astream([system_message] + messages):
            full_message = chunk if full_message is None else full_message + chunk
            piece = ""
            if isinstance(chunk.content, str):
                piece = chunk.content
            elif isinstance(chunk.content, list):
                piece = "".join(
                    part.get("text", "")
                    for part in chunk.content
                    if isinstance(part, dict) and part.get("type") == "text"
                )
            if piece:
                full_text += piece
                writer({"type": "token", "delta": piece, "full_text": full_text})
            if getattr(chunk, "tool_call_chunks", None):
                writer({"type": "tool_call_chunk", "tool_call_chunks": chunk.tool_call_chunks})
        if full_message is None:
            full_message = AIMessage(content=full_text)
        return {"messages": [full_message], "streaming_text": full_text}

    workflow = StateGraph(SteamState)
    workflow.add_node("agent", backend_stream)
    workflow.set_entry_point("agent")
    workflow.add_edge("agent", END)
    checkpointer = InMemorySaver()
    return workflow.compile(checkpointer=checkpointer)



# 初始化数据库并创建两个图并挂载
init_db()
ui_graph = create_ui_graph()
backend_graph = create_backend_graph()

add_langgraph_fastapi_endpoint(
    app = app,
    agent = LangGraphAGUIAgent(
        name="ui",
        description="UI schema agent (no side effects)",
        graph=ui_graph
    ),
    path="/ui",
)

add_langgraph_fastapi_endpoint(
    app = app,
    agent = LangGraphAGUIAgent(
        name="backend",
        description="Backend ops agent (DB, snapshots)",
        graph=backend_graph
    ),
    path="/backend",
)



if __name__ == "__main__":
    import uvicorn
    print("=" * 50)
    print("🚀 CopilotKit Agent 后端启动")
    print("📍 http://localhost:8090")
    print("🤖 UI Agent 路径: /ui")
    print("🗄️ Backend Agent 路径: /backend")
    print("=" * 50)
    uvicorn.run(app, host="0.0.0.0", port=8090)
