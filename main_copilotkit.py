"""
nn真正的 CopilotKit Agent 实现
使用 LangGraph 和 CopilotKit Python SDK
"""
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Annotated
import os
import json
import urllib.request
import urllib.error
import urllib.parse
import urllib3
import re
import uuid
import base64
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


class OcrRecognizeRequest(BaseModel):
    """OCR 识别请求"""
    imageBase64: Optional[str] = Field(default=None, description="图片 base64（可带 data:image/...;base64, 前缀）")
    imageUrl: Optional[str] = Field(default=None, description="图片 URL")


class LanguageDetectRequest(BaseModel):
    """语言识别请求"""
    text: str = Field(description="需要识别语言的文本")


class SpeechRecognizeRequest(BaseModel):
    """语音识别请求"""
    audioBase64: str = Field(description="音频 base64（可带 data:audio/...;base64, 前缀）")
    audioFormat: Optional[str] = Field(default="pcm", description="音频格式，如 pcm/wav/amr/m4a")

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


def _normalize_base64_image(image_base64: str) -> str:
    text = (image_base64 or "").strip()
    if "," in text and text.startswith("data:"):
        text = text.split(",", 1)[1]
    return text.strip()


def _detect_text_language(text: str) -> str:
    if not text.strip():
        return "unknown"
    zh_count = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin_count = len(re.findall(r"[A-Za-z]", text))
    digit_count = len(re.findall(r"\d", text))
    total = max(len(text), 1)
    if zh_count / total > 0.18:
        return "zh"
    if latin_count / total > 0.25:
        return "en"
    if digit_count / total > 0.4:
        return "numeric"
    return "unknown"


def aliyun_ocr_recognize(image_base64: Optional[str] = None, image_url: Optional[str] = None) -> Dict[str, Any]:
    appcode = (os.getenv("ALIYUN_OCR_APPCODE") or "").strip()
    endpoint = (os.getenv("ALIYUN_OCR_ENDPOINT") or "https://gjbsb.market.alicloudapi.com/ocrservice/advanced").strip()
    if not appcode:
        raise HTTPException(status_code=500, detail="未配置 ALIYUN_OCR_APPCODE")
    if not image_base64 and not image_url:
        raise HTTPException(status_code=400, detail="imageBase64 或 imageUrl 至少提供一个")

    request_format = (os.getenv("ALIYUN_OCR_REQUEST_FORMAT") or "json").strip().lower()
    service_mode = (os.getenv("ALIYUN_OCR_SERVICE_MODE") or "auto").strip().lower()
    if service_mode == "auto":
        if "advanced" in endpoint:
            service_mode = "advanced"
        elif "/api/predict/" in endpoint or "market.alicloudapi.com" in endpoint:
            service_mode = "market_predict"
        else:
            service_mode = "advanced"

    payload: Dict[str, Any] = {}
    if service_mode == "market_predict":
        # 市场 OCR 新接口通常要求 key 为 image
        if image_base64:
            payload["image"] = _normalize_base64_image(image_base64)
        elif image_url:
            payload["image"] = image_url
    else:
        if image_base64:
            payload["img"] = _normalize_base64_image(image_base64)
        if image_url:
            payload["url"] = image_url
        # advanced 接口通常要求 configure 字段为字符串 JSON
        payload["configure"] = {
        # 是否需要识别结果中每一行的置信度，默认不需要。 true：需要 false：不需要
        "prob": False,
        # 是否需要单字识别功能，默认不需要。 true：需要 false：不需要
        "charInfo": True,
        # 是否需要自动旋转功能，默认不需要。 true：需要 false：不需要
        "rotate": False,
        # 是否需要表格识别功能，默认不需要。 true：需要 false：不需要
        "table": False,
        # 字块返回顺序，false表示从左往右，从上到下的顺序，true表示从上到下，从左往右的顺序，默认false
        "sortPage": False,
        # 是否需要去除印章功能，默认不需要。true：需要 false：不需要
        "noStamp": False,
        # 是否需要图案检测功能，默认不需要。true：需要 false：不需要
        "figure": False,
        # 是否需要成行返回功能，默认不需要。true：需要 false：不需要
        "row": False,
        # 是否需要分段功能，默认不需要。true：需要 false：不需要
        "paragraph": False,
        # 图片旋转后，是否需要返回原始坐标，默认不需要。true：需要  false：不需要
        "oricoord": True
    }

    request_body: bytes
    content_type: str
    if request_format == "form":
        form_payload: Dict[str, str] = {}
        for key, value in payload.items():
            form_payload[key] = str(value)
        request_body = urllib.parse.urlencode(form_payload).encode("utf-8")
        content_type = "application/x-www-form-urlencoded; charset=UTF-8"
    else:
        request_body = json.dumps(payload).encode("utf-8")
        content_type = "application/json; charset=UTF-8"

    request = urllib.request.Request(
        url=endpoint,
        data=request_body,
        headers={
            "Authorization": f"APPCODE {appcode}",
            "Content-Type": content_type,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")
        status_code = e.code if isinstance(e.code, int) and 400 <= e.code <= 599 else 502
        raise HTTPException(status_code=status_code, detail=f"阿里云 OCR 请求失败({endpoint}): {detail}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"阿里云 OCR 调用异常: {str(e)}")

    try:
        data = json.loads(body)
    except Exception:
        raise HTTPException(status_code=502, detail="阿里云 OCR 返回非 JSON")

    lines: list[str] = []
    if isinstance(data.get("prism_wordsInfo"), list):
        lines = [str(item.get("word", "")).strip() for item in data["prism_wordsInfo"] if str(item.get("word", "")).strip()]
    elif isinstance(data.get("words_result"), list):
        lines = [str(item.get("words", "")).strip() for item in data["words_result"] if str(item.get("words", "")).strip()]
    elif isinstance(data.get("content"), str):
        lines = [line.strip() for line in data["content"].splitlines() if line.strip()]

    text = "\n".join(lines).strip()
    language = _detect_text_language(text)
    return {
        "raw": data,
        "lines": lines,
        "text": text,
        "language": language,
    }


def _extract_language_from_result(data: Any) -> str:
    if isinstance(data, dict):
        for key in ["language", "lang", "detected_language", "source_language", "sourceLanguage"]:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for key in ["data", "result", "output"]:
            nested = data.get(key)
            lang = _extract_language_from_result(nested)
            if lang:
                return lang
    if isinstance(data, list):
        for item in data:
            lang = _extract_language_from_result(item)
            if lang:
                return lang
    return ""


def _extract_transcript_from_result(data: Any) -> str:
    if isinstance(data, dict):
        for key in ["text", "transcript", "result", "sentence", "content", "asr_result"]:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for key in ["data", "output"]:
            nested = data.get(key)
            text = _extract_transcript_from_result(nested)
            if text:
                return text
    if isinstance(data, list):
        texts: list[str] = []
        for item in data:
            text = _extract_transcript_from_result(item)
            if text:
                texts.append(text)
        if texts:
            return "\n".join(texts)
    return ""


def aliyun_language_detect(text: str) -> Dict[str, Any]:
    content = (text or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="text 不能为空")

    appcode = (os.getenv("ALIYUN_OCR_APPCODE") or "").strip()
    endpoint = (os.getenv("ALIYUN_LANG_ENDPOINT") or "").strip()
    if not appcode:
        raise HTTPException(status_code=500, detail="未配置 ALIYUN_OCR_APPCODE")
    if not endpoint:
        raise HTTPException(status_code=500, detail="未配置 ALIYUN_LANG_ENDPOINT")

    request_format = (os.getenv("ALIYUN_LANG_REQUEST_FORMAT") or "json").strip().lower()
    payload = {"text": content}

    if request_format == "form":
        request_body = urllib.parse.urlencode(payload).encode("utf-8")
        content_type = "application/x-www-form-urlencoded; charset=UTF-8"
    else:
        request_body = json.dumps(payload).encode("utf-8")
        content_type = "application/json; charset=UTF-8"

    request = urllib.request.Request(
        url=endpoint,
        data=request_body,
        headers={
            "Authorization": f"APPCODE {appcode}",
            "Content-Type": content_type,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")
        status_code = e.code if isinstance(e.code, int) and 400 <= e.code <= 599 else 502
        raise HTTPException(status_code=status_code, detail=f"阿里云语言识别失败({endpoint}): {detail}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"阿里云语言识别调用异常: {str(e)}")

    try:
        data = json.loads(body)
    except Exception:
        raise HTTPException(status_code=502, detail="阿里云语言识别返回非 JSON")

    language = _extract_language_from_result(data) or _detect_text_language(content)
    return {"raw": data, "language": language, "text": content}


def aliyun_speech_recognize(audio_base64: str, audio_format: str = "pcm") -> Dict[str, Any]:
    content = _normalize_base64_image(audio_base64)
    if not content:
        raise HTTPException(status_code=400, detail="audioBase64 不能为空")
    try:
        decoded = base64.b64decode(content, validate=False)
    except Exception:
        raise HTTPException(status_code=400, detail="audioBase64 base64 解码失败")
    appcode = (os.getenv("ALIYUN_OCR_APPCODE") or "").strip()
    endpoint = (os.getenv("ALIYUN_SPEECH_ENDPOINT") or "").strip()
    if not appcode:
        raise HTTPException(status_code=500, detail="未配置 ALIYUN_OCR_APPCODE")
    if not endpoint:
        raise HTTPException(status_code=500, detail="未配置 ALIYUN_SPEECH_ENDPOINT")
    http = urllib3.PoolManager()
    headers = {
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Authorization': 'APPCODE ' + appcode
    }
    payload: Dict[str, Any] = {
        "format": "pcm",
        "speech": content,
        "len": len(decoded),
    }

    post_data = urllib.parse.urlencode(payload).encode("utf-8")
    try:
        response = http.request("POST", endpoint, body=post_data, headers=headers)
        body = response.data.decode("utf-8")
        if response.status >= 400:
            raise HTTPException(status_code=int(response.status), detail=f"阿里云语音识别失败({endpoint}): {body}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"阿里云语音识别调用异常: {str(e)}")

    try:
        data = json.loads(body)
    except Exception:
        raise HTTPException(status_code=502, detail="阿里云语音识别返回非 JSON")

    text = _extract_transcript_from_result(data)
    return {"raw": data, "text": text}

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


@app.post("/api/ocr/recognize")
async def api_ocr_recognize(payload: OcrRecognizeRequest):
    result = aliyun_ocr_recognize(image_base64=payload.imageBase64, image_url=payload.imageUrl)
    return {"success": True, "ocr": result}


@app.post("/api/lang/detect")
async def api_lang_detect(payload: LanguageDetectRequest):
    result = aliyun_language_detect(payload.text)
    return {"success": True, "language": result["language"], "raw": result["raw"]}


@app.post("/api/speech/recognize")
async def api_speech_recognize(payload: SpeechRecognizeRequest):
    result = aliyun_speech_recognize(payload.audioBase64, payload.audioFormat or "pcm")
    return {"success": True, "text": result["text"], "raw": result["raw"]}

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
    @tool
    def recognizeImageOcr(imageBase64: str = "", imageUrl: str = "") -> str:
        """使用阿里云 OCR 识别图片文字，并返回识别文本与语言判断"""
        result = aliyun_ocr_recognize(image_base64=imageBase64 or None, image_url=imageUrl or None)
        return json.dumps({
            "type": "ocrResult",
            "text": result["text"],
            "lines": result["lines"],
            "language": result["language"],
        }, ensure_ascii=False)
    tools = [insertCode, replaceCode, deleteLines, replaceAllCode, setLanguage, proposeCode, recognizeImageOcr]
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
6. recognizeImageOcr - 图片 OCR 与语言识别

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
