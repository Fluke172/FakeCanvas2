import {
  CopilotRuntime,
  ExperimentalEmptyAdapter,
  copilotRuntimeNextJSAppRouterEndpoint,
} from "@copilotkit/runtime";
import { LangGraphHttpAgent } from "@copilotkit/runtime/langgraph";
import { NextRequest } from "next/server";

const serviceAdapter = new ExperimentalEmptyAdapter();

const baseUrl = process.env.BACKEND_AGENT_URL || "http://127.0.0.1:8090";

const runtime = new CopilotRuntime({
  agents: {
    // 前端默认与 UI 图交互（仅 schema，无副作用）
    default: new LangGraphHttpAgent({
      url: `${baseUrl}/ui`,
    }),
    // 需要真实后端操作时，可显式指定 backend agent
    backend: new LangGraphHttpAgent({
      url: `${baseUrl}/backend`,
    }),
  },
});

const allowedOrigin = "http://localhost:3000";

function applyCorsHeaders(headers: Headers) {
  headers.set("Access-Control-Allow-Origin", allowedOrigin);
  headers.set("Access-Control-Allow-Methods", "POST, OPTIONS");
  headers.set("Access-Control-Allow-Headers", "Content-Type, Authorization");
  headers.set("Access-Control-Allow-Credentials", "true");
}

export async function OPTIONS() {
  const headers = new Headers();
  headers.delete("Access-Control-Allow-Origin");
  headers.delete("Access-Control-Allow-Methods");
  headers.delete("Access-Control-Allow-Headers");
  headers.delete("Access-Control-Allow-Credentials");

  applyCorsHeaders(headers);
  
  return new Response(null, {
    status: 204,
    headers,
  });
}



export async function POST(req: NextRequest) {
  const { handleRequest } = copilotRuntimeNextJSAppRouterEndpoint({
    runtime,
    serviceAdapter,
    endpoint: "/api/copilotkit",
  });

  const res = await handleRequest(req);
  
  const headers = new Headers(res.headers);

  // 先确保不会保留旧的冲突值
  headers.delete("Access-Control-Allow-Origin");
  headers.delete("Access-Control-Allow-Methods");
  headers.delete("Access-Control-Allow-Headers");
  headers.delete("Access-Control-Allow-Credentials");

  applyCorsHeaders(headers);

  return new Response(res.body, {
    status: res.status,
    statusText: res.statusText,
    headers,
  });
  
}