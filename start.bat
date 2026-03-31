@echo off
echo ================================================
echo Canvas 协作编辑器 - 启动脚本
echo ================================================
echo.

echo [1/3] 检查环境...
if not exist .env (
    echo 错误: .env 文件不存在！
    echo 请复制 .env.example 为 .env 并配置 API Key
    pause
    exit /b 1
)

echo [2/3] 启动后端服务器 (端口 8090)...
start "Canvas Backend" cmd /k "python main.py"
timeout /t 3 /nobreak >nul

echo [3/3] 启动前端开发服务器 (端口 3000)...
cd frontend-react
start "Canvas Frontend" cmd /k "npm run dev"

echo.
echo ================================================
echo 启动完成！
echo ================================================
echo 后端: http://localhost:8090
echo 前端: http://localhost:3000
echo ================================================
echo.
echo 提示: 关闭这两个新窗口即可停止服务
pause
