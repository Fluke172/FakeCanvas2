# 🚀 快速开始

## 一键启动（Windows）

在项目根目录双击运行：
```
start.bat
```

会自动启动后端和前端。

## 手动启动

### 1. 启动后端

```bash
# 在项目根目录
python main.py
```

后端运行在: http://localhost:8090

### 2. 启动前端

```bash
# 打开新终端
cd frontend-react
npm run dev
```

前端运行在: http://localhost:3000

## 访问应用

打开浏览器访问: http://localhost:3000

## 测试 AI 功能

### 基础测试

在右侧聊天框输入：
```
写一个 JavaScript 快速排序函数
```

AI 应该会直接在编辑器中生成代码。

### 精确编辑测试

1. 先让 AI 生成一些代码
2. 然后说：
```
在第 5 行添加注释
```

AI 应该会在第 5 行插入注释，而不是替换整个文件。

### 代码优化测试

```
优化第 10-15 行的代码
```

AI 应该只修改第 10-15 行。

## 常见问题

### Q: 页面空白？
A: 检查浏览器 Console (F12) 是否有错误

### Q: AI 不响应？
A: 
1. 检查 .env 文件是否配置了 API Key
2. 查看后端终端的日志
3. 检查网络连接

### Q: AI 返回完整代码而不是调用 action？
A: 使用更明确的指令，如"在第 X 行插入..."

### Q: 端口被占用？
A: 
- 后端已改为 8090 端口
- 如果还是被占用，修改 main.py 中的端口号
- 同时修改 frontend-react/vite.config.ts 中的代理配置

## 调试技巧

### 查看后端日志

后端终端会显示：
- 收到的请求
- 使用的模型
- AI 的响应

### 查看前端请求

浏览器 F12 → Network 标签 → 查看 /api/copilotkit 请求

### 测试后端连接

```bash
python test_backend.py
```

应该看到三个 ✅

## 下一步

- 阅读 [README.md](README.md) 了解功能详情
- 查看 [../ROADMAP.md](../ROADMAP.md) 了解后续规划
- 参考 [../TROUBLESHOOTING.md](../TROUBLESHOOTING.md) 解决问题

祝你使用愉快！🎉
