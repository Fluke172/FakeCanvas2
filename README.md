# Canvas 协作编辑器
conda activate fakecanvas2
基于 FastAPI + Monaco Editor 的协作编辑器，类似 ChatGPT Canvas。支持 OpenAI 和 DeepSeek 模型切换。

## 技术栈

- 后端：FastAPI + Python 3.10+（推荐 3.10-3.12）
- 前端：原生 JavaScript + Monaco Editor
- AI 集成：OpenAI API / DeepSeek API

## 功能特性

- 📝 代码/文本双模式编辑
- 🎨 Monaco Editor 代码高亮
- 🤖 AI 协作编辑（支持 OpenAI 和 DeepSeek）
- 🔄 实时切换 AI 模型
- 💬 侧边栏聊天界面
- 🚀 支持多种编程语言

## 环境要求

- Python 3.10+ （推荐 3.10-3.12，当前支持 3.13）
- pip

## 安装运行

1. 克隆项目并进入目录

2. 安装 Python 依赖：
```bash
pip install -r requirements.txt
```

3. 配置环境变量：
```bash
# 复制示例配置文件
copy .env.example .env

# 编辑 .env 文件，填入你的 API Key
```

配置说明：
```env
# OpenAI API 配置（可选）
OPENAI_API_KEY=sk-your-openai-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini

# DeepSeek API 配置（可选）
DEEPSEEK_API_KEY=sk-your-deepseek-key
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-chat

# 默认使用的模型（openai 或 deepseek）
DEFAULT_PROVIDER=deepseek
```

4. 启动服务器：
```bash
python main.py
```

5. 访问：http://localhost:8000

## AI 模型配置

### OpenAI
- 注册：https://platform.openai.com/
- 获取 API Key 并配置到 `.env` 文件
- 推荐模型：`gpt-4o-mini`（性价比高）或 `gpt-4o`

### DeepSeek
- 注册：https://platform.deepseek.com/
- 获取 API Key 并配置到 `.env` 文件
- 推荐模型：`deepseek-chat`（性价比极高）

### 模型切换
- 在编辑器顶部的下拉菜单中实时切换
- 可以配置多个模型同时使用
- 至少配置一个模型才能使用 AI 功能

## 使用说明

1. 在编辑器中编写代码或文档
2. 在右侧聊天框中与 AI 对话
3. 使用顶部下拉菜单切换 AI 模型
4. AI 可以直接生成代码并询问是否替换编辑器内容
5. 支持快捷操作按钮快速执行常见任务

## API 端点

- `GET /` - 前端页面
- `GET /api/health` - 健康检查
- `GET /api/providers` - 获取可用的 AI 模型
- `POST /api/chat` - 聊天接口
- `POST /api/ai/action` - AI 操作接口

## 开发

- `main.py` - FastAPI 后端服务
- `frontend/index.html` - 前端界面
- `frontend/app.js` - 前端逻辑
- `.env` - 环境变量配置（需自行创建）

## 注意事项

- 使用 AI 功能需要配置至少一个 API Key
- API 调用会产生费用，请注意使用量
- DeepSeek 价格更便宜，适合日常使用
- OpenAI 模型能力更强，适合复杂任务
