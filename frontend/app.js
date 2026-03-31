let editor;
let currentMode = 'code';
let currentLanguage = 'javascript';
let currentProvider = 'deepseek'; // 默认使用 DeepSeek
let chatHistory = [];

// 初始化 Monaco Editor
require.config({ paths: { vs: 'https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.45.0/min/vs' } });

require(['vs/editor/editor.main'], function () {
    editor = monaco.editor.create(document.getElementById('editor-container'), {
        value: '// 开始编写代码或让 AI 帮你写...\n',
        language: 'javascript',
        theme: 'vs-dark',
        minimap: { enabled: false },
        fontSize: 14,
        lineNumbers: 'on',
        scrollBeyondLastLine: false,
        automaticLayout: true,
    });
    
    // 加载可用的模型提供商
    loadProviders();
});

// 加载可用的模型提供商
async function loadProviders() {
    try {
        const response = await fetch('/api/providers');
        const data = await response.json();
        
        const providerSelect = document.getElementById('provider-select');
        providerSelect.innerHTML = '';
        
        data.providers.forEach(provider => {
            if (provider.available) {
                const option = document.createElement('option');
                option.value = provider.id;
                option.textContent = `${provider.name} (${provider.model})`;
                if (provider.id === data.default) {
                    option.selected = true;
                    currentProvider = provider.id;
                }
                providerSelect.appendChild(option);
            }
        });
        
        // 如果没有可用的提供商，显示警告
        if (data.providers.filter(p => p.available).length === 0) {
            addMessage('⚠️ 未配置 AI 模型，请在 .env 文件中配置 API Key', false, 'warning');
        }
    } catch (error) {
        console.error('加载模型提供商失败:', error);
    }
}

// 事件监听
document.getElementById('mode-select').addEventListener('change', (e) => {
    currentMode = e.target.value;
    if (currentMode === 'text') {
        monaco.editor.setModelLanguage(editor.getModel(), 'plaintext');
    } else {
        monaco.editor.setModelLanguage(editor.getModel(), currentLanguage);
    }
});

document.getElementById('language-select').addEventListener('change', (e) => {
    currentLanguage = e.target.value;
    if (currentMode === 'code') {
        monaco.editor.setModelLanguage(editor.getModel(), currentLanguage);
    }
});

document.getElementById('provider-select').addEventListener('change', (e) => {
    currentProvider = e.target.value;
    addMessage(`已切换到 ${e.target.options[e.target.selectedIndex].text}`, false, 'info');
});

document.getElementById('clear-btn').addEventListener('click', () => {
    editor.setValue('');
});

// 聊天功能
const chatMessages = document.getElementById('chat-messages');
const chatInput = document.getElementById('chat-input');
const sendBtn = document.getElementById('send-btn');

function addMessage(content, isUser = false, type = 'normal') {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${isUser ? 'user' : 'assistant'}`;
    
    if (type === 'warning') {
        messageDiv.style.background = '#856404';
    } else if (type === 'info') {
        messageDiv.style.background = '#004085';
    }
    
    // 支持 Markdown 样式的代码块
    const formattedContent = content.replace(/```(\w+)?\n([\s\S]*?)```/g, (match, lang, code) => {
        return `<pre><code class="language-${lang || 'text'}">${escapeHtml(code.trim())}</code></pre>`;
    });
    
    messageDiv.innerHTML = `<p>${formattedContent}</p>`;
    chatMessages.appendChild(messageDiv);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

async function sendMessage(message) {
    if (!message.trim()) return;

    addMessage(message, true);
    chatInput.value = '';
    
    // 添加到聊天历史
    chatHistory.push({ role: 'user', content: message });

    // 显示加载状态
    const loadingDiv = document.createElement('div');
    loadingDiv.className = 'message assistant';
    loadingDiv.innerHTML = '<p>思考中...</p>';
    loadingDiv.id = 'loading-message';
    chatMessages.appendChild(loadingDiv);

    try {
        const currentContent = editor.getValue();
        
        // 调用后端 AI API
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                messages: chatHistory,
                current_content: currentContent,
                language: currentLanguage,
                provider: currentProvider
            })
        });

        // 移除加载状态
        document.getElementById('loading-message')?.remove();

        const data = await response.json();
        
        if (data.success) {
            chatHistory.push({ role: 'assistant', content: data.message });
            addMessage(data.message);
            
            // 检查是否需要更新编辑器内容
            // 如果 AI 返回的消息包含代码块，可以选择性地更新编辑器
            const codeBlockMatch = data.message.match(/```[\w]*\n([\s\S]*?)```/);
            if (codeBlockMatch && codeBlockMatch[1]) {
                const shouldUpdate = confirm('AI 生成了新代码，是否替换编辑器内容？');
                if (shouldUpdate) {
                    editor.setValue(codeBlockMatch[1].trim());
                }
            }
        } else {
            addMessage('抱歉，处理请求时出错了：' + (data.detail || '未知错误'), false, 'warning');
        }
    } catch (error) {
        document.getElementById('loading-message')?.remove();
        console.error('Error:', error);
        addMessage('网络错误，请检查后端服务是否运行。', false, 'warning');
    }
}

sendBtn.addEventListener('click', () => {
    sendMessage(chatInput.value);
});

chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage(chatInput.value);
    }
});

// 快捷操作
document.querySelectorAll('.quick-action').forEach(btn => {
    btn.addEventListener('click', () => {
        const action = btn.getAttribute('data-action');
        sendMessage(action);
    });
});
