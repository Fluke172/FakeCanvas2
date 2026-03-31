import { useRef, useState } from "react";
import { CopilotKit } from "@copilotkit/react-core";
import { CopilotSidebar } from "@copilotkit/react-ui";
import type { InputProps } from "@copilotkit/react-ui";
//import { HttpAgent } from "@ag-ui/client";
import "@copilotkit/react-ui/styles.css";
import Editor from "./components/Editor";
import "./App.css";

function VoiceInput({ inProgress, onSend }: InputProps) {
  const [value, setValue] = useState("");
  const [loading, setLoading] = useState(false);
  const [recording, setRecording] = useState(false);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const pcmChunksRef = useRef<Float32Array[]>([]);
  const backendBase = (import.meta as any)?.env?.VITE_BACKEND_URL || "http://127.0.0.1:8090";

  function downsampleBuffer(buffer: Float32Array, sourceRate: number, targetRate: number) {
    if (sourceRate === targetRate) return buffer;
    const ratio = sourceRate / targetRate;
    const newLength = Math.round(buffer.length / ratio);
    const result = new Float32Array(newLength);
    let offsetResult = 0;
    let offsetBuffer = 0;
    while (offsetResult < result.length) {
      const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
      let accum = 0;
      let count = 0;
      for (let i = offsetBuffer; i < nextOffsetBuffer && i < buffer.length; i += 1) {
        accum += buffer[i];
        count += 1;
      }
      result[offsetResult] = count > 0 ? accum / count : 0;
      offsetResult += 1;
      offsetBuffer = nextOffsetBuffer;
    }
    return result;
  }

  function floatTo16BitPCM(float32: Float32Array) {
    const buffer = new ArrayBuffer(float32.length * 2);
    const view = new DataView(buffer);
    for (let i = 0; i < float32.length; i += 1) {
      const s = Math.max(-1, Math.min(1, float32[i]));
      view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Uint8Array(buffer);
  }

  function bytesToBase64(bytes: Uint8Array) {
    let binary = "";
    for (let i = 0; i < bytes.length; i += 1) {
      binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary);
  }

  async function recognizeSpeechFromPCM(pcmBytes: Uint8Array) {
    setLoading(true);
    try {
      const audioBase64 = `data:audio/pcm;base64,${bytesToBase64(pcmBytes)}`;
      const res = await fetch(`${backendBase}/api/speech/recognize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ audioBase64, audioFormat: "pcm" }),
      });
      const data = await res.json();
      if (!res.ok || !data?.success) {
        setValue((prev) => `${prev}\n[语音识别失败] ${data?.detail || "未知错误"}`.trim());
        return;
      }
      const text = String(data?.text || "").trim();
      if (!text) {
        setValue((prev) => `${prev}\n[语音识别] 未识别到文本`.trim());
        return;
      }
      setValue((prev) => `${prev} ${text}`.trim());
    } catch {
      setValue((prev) => `${prev}\n[语音识别失败] 请求异常`.trim());
    } finally {
      setLoading(false);
    }
  }

  async function toggleRecording() {
    if (recording) {
      const sourceRate = audioContextRef.current?.sampleRate || 48000;
      const mergedLength = pcmChunksRef.current.reduce((sum, arr) => sum + arr.length, 0);
      const merged = new Float32Array(mergedLength);
      let offset = 0;
      for (const chunk of pcmChunksRef.current) {
        merged.set(chunk, offset);
        offset += chunk.length;
      }
      pcmChunksRef.current = [];
      processorRef.current?.disconnect();
      processorRef.current = null;
      audioContextRef.current?.close();
      audioContextRef.current = null;
      mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
      setRecording(false);
      if (merged.length > 0) {
        const downsampled = downsampleBuffer(merged, sourceRate, 16000);
        await recognizeSpeechFromPCM(floatTo16BitPCM(downsampled));
      }
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setValue((prev) => `${prev}\n[语音识别失败] 浏览器不支持录音`.trim());
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      const audioContext = new AudioContext();
      audioContextRef.current = audioContext;
      const source = audioContext.createMediaStreamSource(stream);
      const processor = audioContext.createScriptProcessor(4096, 1, 1);
      processorRef.current = processor;
      pcmChunksRef.current = [];
      processor.onaudioprocess = (event) => {
        const channelData = event.inputBuffer.getChannelData(0);
        pcmChunksRef.current.push(new Float32Array(channelData));
      };
      source.connect(processor);
      processor.connect(audioContext.destination);
      setRecording(true);
    } catch {
      setValue((prev) => `${prev}\n[语音识别失败] 无法打开麦克风`.trim());
    }
  }

  async function sendMessage() {
    const text = value.trim();
    if (!text || inProgress) return;
    await onSend(text);
    setValue("");
  }

  return (
    <div className="custom-chat-input">
      <textarea
        className="custom-chat-textarea"
        placeholder="Type a message..."
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            void sendMessage();
          }
        }}
      />
      <div className="custom-chat-actions">
        <button className="custom-chat-btn" onClick={() => void toggleRecording()} disabled={loading}>
          {recording ? "停止录音" : loading ? "识别中..." : "语音识别"}
        </button>
        <button className="custom-chat-btn primary" onClick={() => void sendMessage()} disabled={inProgress || !value.trim()}>
          发送
        </button>
      </div>
    </div>
  );
}


function App() {
  return (
    <CopilotKit
      runtimeUrl="http://localhost:3001/api/copilotkit"
      agent="default"
    >
      <CopilotSidebar
        defaultOpen={true}
        clickOutsideToClose={false}
        instructions={`你是一个专业的代码协作助手。

你可以使用以下操作生成代码方案：
- insertCode / replaceCode / deleteLines / replaceAllCode：这些动作在前端会统一转成“候选对照组”，不会直接替换主编辑器
- proposeCode: 显式创建候选代码
- setLanguage: 切换编程语言
- recognizeLatestImage: 对最近上传的图片做 OCR 并识别语言

重要规则：
1. 当用户说"在第 X 行"时，使用 insertCode 并指定 lineNumber
2. 当用户说"优化第 X-Y 行"时，使用 replaceCode 指定范围
3. 当用户说"删除第 X 行"时，使用 deleteLines
4. 任何代码生成或修改，都应该走“候选对照组 + 人工确认”流程
5. 用户同意前，不要默认替换主编辑器
6. 不要返回完整代码让用户复制，而是直接调用 action
7. 若用户说“识别我刚上传的图”，优先调用 recognizeLatestImage

请用中文回复，并在需要生成较大改动时优先走 proposeCode + 对照确认流程。`}
        labels={{
          title: "AI 代码助手",
          initial: "你好！我可以帮你编写和编辑代码。\n\n试试说：\n• '写一个快速排序函数'\n• '在第 5 行添加错误处理'\n• '优化第 10-15 行的代码'\n\n我会直接在编辑器中操作！",
        }}
        Input={VoiceInput}
      >
        <Editor />
      </CopilotSidebar>
    </CopilotKit>
  );
}

export default App;
