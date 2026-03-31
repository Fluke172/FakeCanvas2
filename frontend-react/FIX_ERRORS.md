# 修复 "Cannot convert undefined or null to object" 错误

## 已修复的问题

### 1. Handler 函数改为 async
所有 `useCopilotAction` 的 handler 现在都是 async 函数，这样可以更好地处理异步操作。

### 2. 添加错误处理
每个 handler 都包裹在 try-catch 中，防止未捕获的错误。

### 3. 添加开发控制台
在 App.tsx 中添加了 `showDevConsole={true}`，可以在浏览器中看到 CopilotKit 的调试信息。

### 4. 更新 CopilotKit 版本
package.json 中将版本从 1.0.0 更新到 1.3.0。

## 重新安装依赖

```bash
cd frontend-react

# 删除旧的依赖
rm -rf node_modules package-lock.json

# 重新安装
npm install
```

## 重启开发服务器

```bash
npm run dev
```

## 检查浏览器控制台

打开浏览器 F12，查看：

1. **Console 标签**
   - 查看是否还有错误
   - CopilotKit 的调试信息会显示在这里

2. **Network 标签**
   - 查看 /api/copilotkit 请求
   - 检查请求和响应是否正常

## 如果还有错误

### 清除浏览器缓存
1. 按 Ctrl+Shift+Delete
2. 清除缓存
3. 刷新页面（Ctrl+F5）

### 检查后端日志
后端终端会显示详细的请求信息：
```
收到 CopilotKit 请求: {...}
使用模型: deepseek - deepseek-chat
发送消息数量: X
AI 响应: ...
```

### 降级到更简单的版本

如果 CopilotKit 还是有问题，可以暂时不使用它，改用简单的 HTTP 请求：

```typescript
// 不使用 CopilotKit，直接调用 API
const response = await fetch('/api/chat', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    messages: [...],
    current_content: code,
    language: language,
  })
});
```

## 常见原因

这个错误通常由以下原因引起：

1. **CopilotKit 版本不兼容**
   - 解决：更新到最新版本

2. **Handler 返回值问题**
   - 解决：确保 handler 总是返回字符串

3. **参数解构失败**
   - 解决：添加默认值和类型检查

4. **React 状态更新问题**
   - 解决：使用 async handler

## 测试步骤

1. 重新安装依赖
2. 重启开发服务器
3. 打开浏览器控制台
4. 发送一条简单的消息："你好"
5. 查看是否有错误

如果"你好"能正常工作，再尝试：
- "写一个函数"
- "在第 5 行添加注释"

## 备用方案

如果 CopilotKit 持续有问题，我们可以：

1. 使用原版本（frontend/ 目录）
2. 自己实现类似的功能，不依赖 CopilotKit
3. 等待 CopilotKit 更新

当前的修复应该能解决大部分问题。如果还有错误，请提供：
- 完整的错误信息
- 浏览器控制台的截图
- 后端日志
