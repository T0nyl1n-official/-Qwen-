import subprocess
import threading
import socket
import time
import sys
from pathlib import Path
from threading import Timer
from typing import Optional

# ========== 全部使用相对路径，脚本位于项目根目录 zhice‑shenyuan/ ==========
BASE = Path(__file__).parent          # 脚本所在目录 = 项目根目录
BACKEND_CWD = BASE / "backend"
FRONTEND_CWD = BASE / "frontend"
PYTHON_VENV = BACKEND_CWD / ".venv" / "Scripts" / "python.exe"

BACKEND_PORT = 8000
FRONTEND_PORT = 5173
# =====================================================================

proc_backend: Optional[subprocess.Popen] = None
proc_frontend: Optional[subprocess.Popen] = None
first_interrupt = True  # 标记是否第一次Ctrl+C


def hard_kill_process(proc: Optional[subprocess.Popen]):
    """强制杀死进程，Windows额外taskkill销毁整个进程树，根除node/uvicorn残留"""
    if proc is None:
        return
    try:
        if proc.poll() is None:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    capture_output=True
                )
            else:
                proc.kill()
            proc.wait(timeout=2)
    except Exception:
        pass


def is_port_listening(host="127.0.0.1", port=8000, timeout=0.4):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def start_fastapi_backend():
    global proc_backend
    cmd = [
        str(PYTHON_VENV),
        "-m", "uvicorn",
        "app.main:app",
        "--host", "127.0.0.1",
        "--port", str(BACKEND_PORT),
        "--reload"
    ]
    if sys.platform == "win32":
        proc_backend = subprocess.Popen(
            cmd,
            cwd=str(BACKEND_CWD),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
    else:
        cmd_str = " ".join(cmd)
        proc_backend = subprocess.Popen([
            "gnome-terminal", "--", "bash", "-c", f"cd {BACKEND_CWD}; {cmd_str}; exec bash"
        ])
    print(f"[INFO] FastAPI后端已发起启动，端口{BACKEND_PORT}，新开终端查看日志")


def start_vue3_frontend():
    global proc_frontend
    if sys.platform == "win32":
        cmd = ["cmd.exe", "/c", "npm run dev"]
        proc_frontend = subprocess.Popen(
            cmd,
            cwd=str(FRONTEND_CWD),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
    else:
        cmd_str = "npm run dev"
        proc_frontend = subprocess.Popen([
            "gnome-terminal", "--", "bash", "-c", f"cd {FRONTEND_CWD}; {cmd_str}; exec bash"
        ])
    print(f"[INFO] Vue3前端已发起启动，端口{FRONTEND_PORT}，新开终端查看日志")


def reset_interrupt_flag():
    global first_interrupt
    first_interrupt = True


def monitor_shutdown():
    global first_interrupt
    while True:
        try:
            time.sleep(1)
        except KeyboardInterrupt:
            if first_interrupt:
                print("\n⚠️ 收到退出信号：服务继续运行。再次按下 Ctrl+C 将强制关闭全部进程！(5秒后重置退出信号状态)")
                first_interrupt = False
                # 5秒后重置标志位，允许再次Ctrl+C
                Timer(5, reset_interrupt_flag).start()
            else:
                print("\n[INFO] 第二次确认退出，正在强制终止全部服务进程...")
                hard_kill_process(proc_backend)
                hard_kill_process(proc_frontend)
                print("[INFO] ✅所有前后端进程已强制关闭，弹出终端窗口将自动关闭")
                time.sleep(1)
                break


def main():
    print("===== 智策深源 Real‑Mode 一键启动器（双重Ctrl‑C确认退出版） =====")
    print(f"项目根目录: {BASE.resolve()}")
    print(f"后端目录: {BACKEND_CWD.resolve()}")
    print(f"前端目录: {FRONTEND_CWD.resolve()}")
    venv_ok = PYTHON_VENV.exists()
    print(f"venv python: {PYTHON_VENV.resolve() if venv_ok else '⚠️未找到'}")

    if not venv_ok:
        print("❌错误：找不到 backend/.venv/Scripts/python.exe，请确认虚拟环境已创建！")
        sys.exit(1)

    print("\n1.优先启动FastAPI后端...")
    t_backend = threading.Thread(target=start_fastapi_backend, daemon=True)
    t_backend.start()

    print(f"[WAIT] 等待后端 {BACKEND_PORT} 端口就绪...")
    ready = False
    for _ in range(120):
        if is_port_listening(port=BACKEND_PORT):
            print(f"[OK] 后端端口 {BACKEND_PORT} 已就绪，可以访问 /api/health")
            ready = True
            break
        time.sleep(0.5)
    if not ready:
        print("[WARN] 后端端口超时，继续拉起前端，请手动检查后端终端日志！")

    print("2.启动Vue3前端...")
    t_frontend = threading.Thread(target=start_vue3_frontend, daemon=True)
    t_frontend.start()

    print("\n✅全部服务已提交！")
    print(f"后端地址：http://127.0.0.1:{BACKEND_PORT}/api/health")
    print(f"前端地址：http://localhost:{FRONTEND_PORT}")
    print("提示：第一次 Ctrl+C 仅提示；第二次 Ctrl+C 强制关闭全部服务")

    monitor_shutdown()


if __name__ == "__main__":
    main()