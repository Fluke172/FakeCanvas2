# Canvas 协作编辑器 - React + CopilotKit Demo

这是一个使用 React + CopilotKit 实现的协作编辑器 demo。

## 🎯 核心功能

### AI 可以直接操作编辑器

不再是简单的"生成代码 → 复制粘贴"，而是：

1. **insertCode** - 在指定行插入代码
2. **replaceCode** - 替换指定范围的代码
3. **deleteLines** - 删除指定行
4. **replaceAllCode** - 替换全部代码
5. **setLanguage** - 切换编程语言

### 使用示例

对 AI 说：
- "写一个快速排序函数" → AI 直接生成并插入代码
- "在第 5 行添加错误处理" → AI 在第 5 行插入代码
- "优化第 10-15 行的代码" → AI 替换这几行
- "删除第 20-25 行" → AI 删除这些行

## 🚀 快速开始

### 1. 安装依赖

```bash
cd frontend-react
npm install
```

### 2. 启动后端（在项目根目录）

```bash
# 确保已配置 .env 文件
python main.py
```

后端会运行在 http://localhost:8080

### 3. 启动前端

```bash
npm run dev
```

前端会运行在 http://localhost:3000

### 4. 测试

打开浏览器访问 http://localhost:3000，你会看到：
- 左侧：Monaco 代码编辑器
- 右侧：AI 聊天面板

试试对 AI 说：
- "写一个 Python 快速排序"
- "在第 5 行添加注释"
- "优化这段代码"

## 📁 项目结构

```
frontend-react/
├── src/
│   ├── components/
│   │   └── Editor.tsx        # 核心编辑器组件
│   ├── App.tsx               # CopilotKit 配置
│   ├── App.css               # 样式
│   ├── main.tsx              # 入口
│   └── index.css             # 全局样式
├── package.json
├── tsconfig.json
└── vite.config.ts
```

## 🔧 核心代码解析

### CopilotKit Actions

```typescript
// 在 Editor.tsx 中定义的 actions
useCopilotAction({
  name: "insertCode",
  description: "在指定行插入代码",
  parameters: [...],
  handler: ({ code, lineNumber }) => {
    // 直接操作编辑器
  }
});
```

### AI 如何工作

1. 用户发送消息："在第 5 行添加错误处理"
2. CopilotKit 将可用的 actions 发送给 AI
3. AI 理解意图，决定调用 `insertCode` action
4. AI 生成参数：`{ code: "try { ... }", lineNumber: 5 }`
5. CopilotKit 执行 handler
6. 编辑器自动更新

## 🆚 与原版本对比

### 原版本（frontend/）
```
用户: "优化这段代码"
AI: 返回完整新代码
用户: 点击确认
结果: 整个文件被替换
```

### React 版本（frontend-react/）
```
用户: "优化第 10-15 行"
AI: 调用 replaceCode(10, 15, "优化后的代码")
结果: 只有第 10-15 行被修改
```

## 💡 下一步

这个 demo 展示了核心功能，你可以继续添加：

1. **代码差异对比** - 显示修改前后的 diff
2. **撤销/重做** - 版本历史管理
3. **多文件支持** - 文件树和标签页
4. **实时高亮** - 显示 AI 正在编辑的位置
5. **流式输出** - AI 回复逐字显示

## 🐛 常见问题

### Q: AI 不能操作编辑器？
A: 检查后端是否正确配置了 `/api/copilotkit` 端点

### Q: 提示 CORS 错误？
A: 确保后端的 CORS 配置允许 localhost:3000

### Q: AI 总是返回完整代码而不是调用 action？
A: 在 App.tsx 的 instructions 中强调使用 actions

## 📚 相关文档

- [CopilotKit 官方文档](https://docs.copilotkit.ai/)
- [Monaco Editor 文档](https://microsoft.github.io/monaco-editor/)
- [项目完整路线图](../ROADMAP.md)
