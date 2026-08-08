"""停止占用 8000 端口的进程并重启后端（真实模式）。"""

import os
import signal
import socket
import subprocess
import sys
import time


def find_pid_on_port(port: int) -> int | None:
    """找到占用指定端口的进程 PID。"""
    try:
        import psutil
    except ImportError:
        # 回退到 netstat
        r = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True
        )
        for line in r.stdout.splitlines():
            if f":{port}" in line and "LISTENING" in line:
                parts = line.split()
                return int(parts[-1])
        return None

    for conn in psutil.net_connections():
        if conn.laddr.port == port and conn.status == "LISTEN":
            return conn.pid
    return None


def kill_pid(pid: int) -> None:
    """停止指定 PID 的进程。"""
    # Windows 上优先用 taskkill /F 强制停止
    if sys.platform == "win32":
        r = subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, text=True)
        if r.returncode == 0:
            print(f"[OK] 已停止 PID {pid}")
        else:
            print(f"[WARN] taskkill 返回: {r.stderr.strip()}")
        return
    # Unix 用 SIGTERM 再 SIGKILL
    try:
        os.kill(pid, signal.SIGTERM)
        time.sleep(1)
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        print(f"[OK] 已停止 PID {pid}")
    except ProcessLookupError:
        print(f"[INFO] PID {pid} 已不存在")


def main() -> int:
    port = 8000
    pid = find_pid_on_port(port)
    if pid:
        print(f"[INFO] 端口 {port} 被 PID {pid} 占用，停止中...")
        kill_pid(pid)
        time.sleep(2)
    else:
        print(f"[INFO] 端口 {port} 未被占用")

    # 验证端口已释放
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = s.connect_ex(("127.0.0.1", port))
    s.close()
    if result == 0:
        print("[ERROR] 端口仍被占用")
        return 1
    print("[OK] 端口已释放")
    return 0


if __name__ == "__main__":
    sys.exit(main())
