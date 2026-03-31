import { CopilotKit} from "@copilotkit/react-core";
import { CopilotSidebar } from "@copilotkit/react-ui";
//import { HttpAgent } from "@ag-ui/client";
import "@copilotkit/react-ui/styles.css";
import Editor from "./components/Editor";
import "./App.css";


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

重要规则：
1. 当用户说"在第 X 行"时，使用 insertCode 并指定 lineNumber
2. 当用户说"优化第 X-Y 行"时，使用 replaceCode 指定范围
3. 当用户说"删除第 X 行"时，使用 deleteLines
4. 任何代码生成或修改，都应该走“候选对照组 + 人工确认”流程
5. 用户同意前，不要默认替换主编辑器
6. 不要返回完整代码让用户复制，而是直接调用 action

请用中文回复，并在需要生成较大改动时优先走 proposeCode + 对照确认流程。`}
        labels={{
          title: "AI 代码助手",
          initial: "你好！我可以帮你编写和编辑代码。\n\n试试说：\n• '写一个快速排序函数'\n• '在第 5 行添加错误处理'\n• '优化第 10-15 行的代码'\n\n我会直接在编辑器中操作！",
        }}
      >
        <Editor />
      </CopilotSidebar>
    </CopilotKit>
  );
}

export default App;
