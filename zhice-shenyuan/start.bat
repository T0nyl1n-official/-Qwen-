@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

REM ============================================================
REM  智策深源 一键启动脚本（Windows）
REM  - 启动 FastAPI 后端（端口 8000）
REM  - 启动 Vue3 前端（端口 5173）
REM  - 自动清理占用端口的旧进程
REM  双击运行即可；关闭时直接关闭弹出的两个子窗口
REM ============================================================

cd /d "%~dp0"

set "BACKEND_DIR=%~dp0backend"
set "FRONTEND_DIR=%~dp0frontend"
set "PYTHON=%BACKEND_DIR%\.venv\Scripts\python.exe"
set "BACKEND_PORT=8000"
set "FRONTEND_PORT=5173"

echo ============================================================
echo   智策深源 一键启动器
echo ============================================================
echo 项目根目录: %~dp0
echo 后端目录:   %BACKEND_DIR%
echo 前端目录:   %FRONTEND_DIR%
echo.

REM ===== 1. 环境检查 =====
echo [1/5] 环境检查...

if not exist "%PYTHON%" (
    echo [FAIL] 未找到后端 Python: %PYTHON%
    echo        请先创建虚拟环境: cd backend ^&^& python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)
echo   [OK] 后端 Python: %PYTHON%

if not exist "%BACKEND_DIR%\.deps" (
    echo [WARN] 未找到 backend\.deps 目录，后端可能因缺少依赖启动失败
) else (
    echo   [OK] backend\.deps 依赖目录存在
)

if not exist "%BACKEND_DIR%\.env" (
    echo [WARN] 未找到 backend\.env，将使用默认配置（Mock 模式）
) else (
    echo   [OK] backend\.env 配置文件存在
)

if not exist "%FRONTEND_DIR%\node_modules" (
    echo [FAIL] 未找到前端依赖: %FRONTEND_DIR%\node_modules
    echo        请先安装: cd frontend ^&^& npm install
    pause
    exit /b 1
)
echo   [OK] 前端 node_modules 存在
echo.

REM ===== 2. 清理占用端口的旧进程 =====
echo [2/5] 清理占用 %BACKEND_PORT% / %FRONTEND_PORT% 端口的旧进程...
call :kill_port %BACKEND_PORT%
call :kill_port %FRONTEND_PORT%
echo.

REM ===== 3. 启动后端 =====
echo [3/5] 启动 FastAPI 后端（端口 %BACKEND_PORT%）...
start "智策深源-后端 [FastAPI :%BACKEND_PORT%]" cmd /k "cd /d "%BACKEND_DIR%" && set PYTHONPATH=.deps && "%PYTHON%" -m uvicorn app.main:app --host 127.0.0.1 --port %BACKEND_PORT% --reload"

REM ===== 4. 等待后端端口就绪 =====
echo [4/5] 等待后端端口 %BACKEND_PORT% 就绪...
set "READY=0"
for /l %%i in (1,1,60) do (
    if "!READY!"=="0" (
        powershell -NoProfile -Command "try{$c=New-Object Net.Sockets.TcpClient;$c.Connect('127.0.0.1',%BACKEND_PORT%);$c.Close();exit 0}catch{exit 1}" >nul 2>&1
        if !errorlevel! equ 0 (
            echo   [OK] 后端端口 %BACKEND_PORT% 已就绪
            set "READY=1"
        ) else (
            ping -n 2 127.0.0.1 >nul
        )
    )
)
if "!READY!"=="0" (
    echo [WARN] 后端端口 %BACKEND_PORT% 超时未就绪，仍尝试启动前端，请查看后端窗口日志
)
echo.

REM ===== 5. 启动前端 =====
echo [5/5] 启动 Vue3 前端（端口 %FRONTEND_PORT%）...
start "智策深源-前端 [Vite :%FRONTEND_PORT%]" cmd /k "cd /d "%FRONTEND_DIR%" && npm run dev"
echo.

echo ============================================================
echo   全部服务已提交启动
echo ============================================================
echo   后端 API:    http://127.0.0.1:%BACKEND_PORT%/api/health
echo   前端页面:    http://localhost:%FRONTEND_PORT%
echo   API 文档:    http://127.0.0.1:%BACKEND_PORT%/docs
echo.
echo   关闭服务: 直接关闭弹出的「后端」「前端」两个窗口
echo   本窗口可安全关闭
echo ============================================================
echo.
pause
exit /b 0


REM ============================================================
REM  子过程: 杀掉占用指定端口的进程
REM ============================================================
:kill_port
set "PORT=%~1"
for /f "tokens=5" %%p in ('netstat -ano -p tcp ^| findstr "LISTENING" ^| findstr ":%PORT% "') do (
    if not "%%p"=="0" (
        echo   杀掉占用 %PORT% 端口的进程 PID=%%p
        taskkill /F /PID %%p >nul 2>&1
    )
)
exit /b 0
